import re
"""
============================================================
MRS Speech Analytics Professional
Servicio: Procesamiento por lotes
============================================================
"""

from pathlib import Path
from time import perf_counter
import shutil
import json
from datetime import datetime
from typing import Any, Dict, List

from app.services.whisper_service import whisper_service
from app.services.relation_service import RelationService
from app.services.analytics_service import AnalyticsService
from app.services.transcription_services import TranscriptionService
from app.services.batch_report_service import BatchReportService
from app.services import batch_runtime_state as runtime_state
from app.config.approval_rules import (
    MIN_APPROVAL_DURATION_SECONDS,
    MAX_APPROVAL_DURATION_SECONDS,
    MAX_DURATION_ACTION,
)


class BatchService:
    """
    Procesa una lista de audios secuencialmente.

    Estados:
    - pendiente
    - procesando
    - completado
    - error
    """

    def __init__(self):
        self.items: List[Dict[str, Any]] = []
        self.batch_elapsed_seconds = 0.0
        self.batch_telemetry = {}
        self.model_was_loaded_at_start = False
        self.relation_service = RelationService()
        self.relation_excel = None
        self.relation_enabled = False
        self.relation_validation = None
        self.last_report_path = None
        self.last_nonpayment_report_path = None
        self.nonpayment_report_error = None
        self.last_partial_report_path = None
        self.checkpoint_path = None
        self.partial_report_every = 10
        self.relation_origin = None
        self.manual_context = {}
        self.manual_context_by_audio = {}

    def _runtime_context(self):
        from app.services.local_learned_runtime import configuration_identity
        from app.services.bradescard_policy import policy_identity
        return {
            'local_learned': configuration_identity(),
            'bradescard_policy_history_sha256':policy_identity(),
            'engine_fingerprint': runtime_state.engine_fingerprint(),
            'runtime': whisper_service.get_runtime_configuration(),
            'mode': self.audit_mode(),
            'manual_context': dict(self.manual_context),
            'manual_context_by_audio': {k: dict(v) for k, v in self.manual_context_by_audio.items()},
            'minimum_score': self.relation_service.get_minimum_score(),
            'duration_policy': runtime_state.duration_policy(),
            'authorized_statuses': sorted(self.relation_service.authorized_statuses),
        }

    @staticmethod
    def _saved_authorized_statuses(payload):
        values = payload.get('authorized_statuses')
        if isinstance(values, list):
            return [value for value in values if isinstance(value, str)]
        # Un checkpoint antiguo no guardaba el catálogo. Recuperar únicamente
        # las autorizaciones que su dictamen registró explícitamente.
        return sorted({str((item.get('relation') or {}).get('estatus_grabacion'))
                       for item in payload.get('items', [])
                       if (item.get('classification') or {}).get('estatus_autorizado') is True
                       and (item.get('relation') or {}).get('estatus_grabacion')})

    def _archive_checkpoint(self, output_directory):
        """Conservar el dictamen anterior completo antes de actualizarlo."""
        if not output_directory:
            return None
        import hashlib
        path = self._get_checkpoint_path(output_directory)
        if not path.exists():
            return None
        raw = path.read_bytes()
        json.loads(raw.decode('utf-8-sig'))
        directory = path.parent / 'historial_evaluaciones'
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / ('checkpoint_' + hashlib.sha256(raw).hexdigest() + '.json')
        if not target.exists():
            target.write_bytes(raw)
        return str(target)

    def _prepare_runtime_refresh(self, output_directory, context):
        outdated = [item for item in self.items if item.get('status') == 'completado'
                    and not runtime_state.is_current(item, context, output_directory)]
        if not outdated:
            return
        history = self._archive_checkpoint(output_directory)
        for item in outdated:
            item['previous_evaluation'] = {
                'checkpoint': history, 'classification': item.get('classification'),
                'compliance_score': item.get('compliance_score'),
                'evaluation_stamp': item.get('evaluation_stamp'),
            }
            item['status'] = 'pendiente'
            item['message'] = 'Dictamen anterior pendiente de actualizar con las reglas actuales'
            item['classification'] = None
            item['compliance_score'] = None

    def _retire_classified_copy(self, item, output_directory):
        """Retirar solo la copia gestionada; nunca mover el audio original."""
        if not output_directory or not item.get('classified_audio_path'):
            return
        previous = Path(item['classified_audio_path']).resolve()
        root = Path(output_directory).resolve().parent / 'Audios Clasificados'
        original = Path(item['path']).resolve()
        if previous == original or not previous.is_relative_to(root) or not previous.is_file():
            return
        archive = self._get_checkpoint_path(output_directory).parent / 'historial_clasificacion'
        target = self._safe_copy_path(archive / previous.parent.name, previous.name)
        shutil.move(str(previous), str(target))
        item['previous_classified_audio_path'] = str(target)
        item['classified_audio_path'] = None

    # =========================================================
    # CHECKPOINT / REANUDACION
    # =========================================================

    def _get_checkpoint_path(self, output_directory):
        output_dir = Path(output_directory).expanduser().resolve()
        project_path = output_dir.parent.parent
        state_dir = project_path / "05_Datos" / "batch_state"
        state_dir.mkdir(parents=True, exist_ok=True)
        return state_dir / "batch_checkpoint.json"

    @staticmethod
    def _json_safe(value):
        if value is None or isinstance(value, (str, int, float, bool)):
            return value
        if isinstance(value, Path):
            return str(value)
        if isinstance(value, dict):
            return {str(k): BatchService._json_safe(v) for k, v in value.items()}
        if isinstance(value, (list, tuple, set)):
            return [BatchService._json_safe(v) for v in value]
        if hasattr(value, "isoformat"):
            try:
                return value.isoformat()
            except Exception:
                pass
        return str(value)

    def _save_checkpoint(self, output_directory, completed=False):
        if not output_directory:
            return None
        path = self._get_checkpoint_path(output_directory)
        self.checkpoint_path = str(path)
        context = self._runtime_context()
        current = sum(i.get('status') == 'completado' and
                      all((i.get('evaluation_stamp') or {}).get(k) == v
                          for k, v in context.items()) for i in self.items)
        outdated = sum(i.get('status') == 'completado' for i in self.items) - current
        from app.services.checkpoint_storage import storage_items
        payload = {
            "version": 1,
            "engine_revision": AnalyticsService.ENGINE_REVISION,
            "evaluation_status": {"current": current, "outdated": outdated},
            "updated_at": datetime.now().isoformat(timespec="seconds"),
            "completed": bool(completed),
            "output_directory": str(Path(output_directory).resolve()),
            "mode": "A" if self.has_relation_excel() else "B",
            "relation_excel": self.relation_excel if self.has_relation_excel() else None,
            "relation_origin": self.relation_origin,
            "authorized_statuses": list(self.relation_service.authorized_statuses),
            "last_report_path": self.last_report_path,
            "last_nonpayment_report_path": self.last_nonpayment_report_path,
            "nonpayment_report_error": self.nonpayment_report_error,
            "batch_elapsed_seconds": self.batch_elapsed_seconds,
            "items": self._json_safe(storage_items(self.items)),
        }
        temp = path.with_suffix(".tmp")
        backup = path.with_name("batch_checkpoint_backup.json")

        # Escribe primero un archivo temporal completo.
        # Stream JSON chunks instead of keeping a second full serialized
        # checkpoint in RAM; validate before the existing atomic replacement.
        with temp.open("w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.flush()

        # Valida el temporal antes de tocar el checkpoint principal.
        json.loads(temp.read_text(encoding="utf-8"))

        # Conserva la última copia válida del checkpoint principal.
        if path.exists():
            try:
                json.loads(path.read_text(encoding="utf-8"))
                shutil.copy2(path, backup)
            except Exception:
                pass

        temp.replace(path)

        # Si todavía no existe respaldo, crea uno desde el checkpoint recién validado.
        if not backup.exists():
            try:
                shutil.copy2(path, backup)
            except Exception:
                pass

        return str(path)

    def find_checkpoint(self, output_directory):
        path = self._get_checkpoint_path(output_directory)
        backup = path.with_name("batch_checkpoint_backup.json")
        if not path.exists() and not backup.exists():
            return None

        payload = None
        used_path = path
        for candidate in (path, backup):
            if not candidate.exists():
                continue
            try:
                payload = json.loads(candidate.read_text(encoding="utf-8-sig"))
                used_path = candidate
                break
            except Exception:
                continue

        if payload is None:
            return None
        from app.services.checkpoint_storage import coalesce_metadata
        coalesce_metadata(payload)
        if not payload.get("items"):
            return None
        items = payload["items"]
        context = self._runtime_context()
        context['mode'] = {'A': 'CON_EXCEL', 'B': 'SIN_EXCEL', 'C': 'SIN_EXCEL_MANUAL'}.get(payload.get('mode', 'B'), context['mode'])
        context['authorized_statuses'] = sorted(self._saved_authorized_statuses(payload))
        outdated = sum(i.get('status') == 'completado' and
                       not runtime_state.is_current(i, context, output_directory) for i in items)
        if payload.get('completed') and not outdated:
            return None
        completed = sum(i.get("status") == "completado" for i in items)
        errors = sum(i.get("status") == "error" for i in items)
        processing = sum(i.get("status") == "procesando" for i in items)
        pending = sum(i.get("status") == "pendiente" for i in items) + processing
        return {"path":str(used_path),"mode":payload.get("mode","B"),
                "relation_excel":payload.get("relation_excel"),"total":len(items),
                "completed":completed,"errors":errors,"pending":pending,"outdated":outdated,
                "updated_at":payload.get("updated_at")}

    def resume_from_checkpoint(self, output_directory):
        path = self._get_checkpoint_path(output_directory)
        backup = path.with_name("batch_checkpoint_backup.json")

        payload = None
        used_path = path
        for candidate in (path, backup):
            if not candidate.exists():
                continue
            try:
                payload = json.loads(candidate.read_text(encoding="utf-8-sig"))
                used_path = candidate
                break
            except Exception:
                continue

        if payload is None:
            raise RuntimeError("El checkpoint principal y su respaldo no son válidos.")

        from app.services.checkpoint_storage import coalesce_metadata
        coalesce_metadata(payload)
        if not payload.get("items"):
            raise RuntimeError("No existe un lote pendiente válido.")
        self.items = payload["items"]
        for item in self.items:
            if item.get("status") == "procesando":
                item["status"] = "pendiente"
                item["message"] = "Pendiente por reanudación"
            elif item.get('status') == 'error':
                item['status'] = 'pendiente'
                item['message'] = 'Reintento de procesamiento solicitado al reanudar'
        self.batch_elapsed_seconds = float(payload.get("batch_elapsed_seconds",0) or 0)
        self.last_report_path = payload.get("last_report_path")
        self.checkpoint_path = str(used_path)
        excel = payload.get("relation_excel")
        if payload.get("mode") == "A" and excel and Path(excel).exists():
            self.set_relation_excel(excel)
        elif payload.get('mode') == 'A':
            # El Excel puede estar en otro equipo. Conservar los datos que ya
            # estaban relacionados; las llamadas sin relación siguen sin ella.
            from dataclasses import fields
            from app.services.relation_service import RelationRecord
            names = {field.name for field in fields(RelationRecord)}
            self.relation_service = RelationService()
            self.relation_service.authorized_statuses = self._saved_authorized_statuses(payload)
            for item in self.items:
                relation = item.get('relation')
                if not isinstance(relation, dict) or not relation:
                    continue
                data = {key: value for key, value in relation.items() if key in names}
                if not data.get('archivo_original'):
                    data['archivo_original'] = item.get('file_name') or Path(item['path']).name
                if self.relation_service.find_record(item['path']) is not None:
                    raise ValueError('Hay relaciones duplicadas en el checkpoint; seleccione el Excel original.')
                self.relation_service.records.append(RelationRecord(**data))
            self.relation_excel = excel or 'EXCEL_GUARDADO_EN_CHECKPOINT'
            self.relation_enabled = True
            self.relation_origin = 'CHECKPOINT'
            # No redondear las filas guardadas a un dataclass: añadir columnas
            # vacías también cambiaría la vinculación de las confirmaciones.
            self.relation_validation = self.relation_service.validate_audio_files(
                [item['path'] for item in self.items])
        else:
            self.clear_relation_excel()
        return self.get_summary()

    def discard_checkpoint(self, output_directory):
        path = self._get_checkpoint_path(output_directory)
        if path.exists():
            path.unlink()
        self.checkpoint_path = None

    # =========================================================
    # CARGAR AUDIOS
    # =========================================================

    def set_files(
        self,
        audio_files,
    ):
        """
        Agrega uno o varios audios a la cola.

        - Conserva los archivos ya cargados.
        - Permite agregar audios en varias selecciones.
        - Evita duplicados por ruta.
        - Si hay Excel de relación cargado, revalida toda la cola.
        """
        if self.items is None:
            self.items = []

        existing_paths = {
            str(Path(item.get("path", "")).expanduser().resolve()).lower()
            for item in self.items
            if item.get("path")
        }

        # v3.6.18 · evita copias automáticas tipo archivo_2.ogg cuando el
        # original archivo.ogg está en la misma selección. No afecta nombres cuyo
        # sufijo _2 sea el único archivo disponible.
        selected = {str(Path(a).expanduser().resolve()).lower() for a in audio_files}

        for audio in audio_files:
            path = Path(audio).expanduser().resolve()
            normalized_path = str(path).lower()

            if normalized_path in existing_paths:
                continue

            m_dup = re.match(r"^(.*)_(\d+)$", path.stem)
            if m_dup and int(m_dup.group(2)) >= 2:
                original = path.with_name(m_dup.group(1) + path.suffix)
                if str(original).lower() in selected or str(original).lower() in existing_paths:
                    continue

            self.items.append(
                {
                    "path": str(path),
                    "file_name": path.name,
                    "status": "pendiente",
                    "message": "",
                    "result": None,
                    "elapsed_seconds": 0.0,
                    "whisper_seconds": 0.0,
                    "analytics_seconds": 0.0,
                    "copy_seconds": 0.0,
                    "checkpoint_seconds": 0.0,
                    "relation": None,
                    "relation_status": "sin_validar",
                    "analytics": None,
                    "analytics_metadata": None,
                    "compliance_score": None,
                    "classification": None,
                    "classified_audio_path": None,
                    "copy_status": None,
                }
            )

            existing_paths.add(normalized_path)

        if self.has_relation_excel():
            self.validate_relation()


    # =========================================================
    # RELACION EXCEL (MODO OPCIONAL)
    # =========================================================

    def set_relation_excel(self, excel_path):
        path = Path(excel_path).expanduser().resolve()

        if not path.exists():
            raise FileNotFoundError(
                f"No se encontro el Excel: {path}"
            )

        if path.suffix.lower() not in (".xlsx", ".xlsm"):
            raise ValueError(
                "El archivo de relacion debe ser .xlsx o .xlsm"
            )

        excel_summary = self.relation_service.load_excel(path)

        self.relation_excel = str(path)
        self.relation_enabled = True
        self.relation_origin = 'EXCEL'
        self.relation_validation = None

        if self.items:
            validation = self.validate_relation()
        else:
            validation = {
                "coincidencias": [],
                "total_coincidencias": 0,
                "audios_sin_relacion": [],
                "registros_sin_audio": [],
                "puntaje_minimo": self.relation_service.get_minimum_score(),
            }
            self.relation_validation = validation

        return {
            "excel": excel_summary,
            "validacion": validation,
        }

    def clear_relation_excel(self):
        self.relation_excel = None
        self.relation_enabled = False
        self.relation_origin = None
        self.relation_validation = None

        for item in self.items:
            item["relation"] = None
            item["relation_status"] = "sin_validar"

    def get_relation_excel(self):
        return self.relation_excel

    def has_relation_excel(self):
        return bool(
            self.relation_enabled
            and self.relation_excel
        )

    def audit_mode(self):
        from app.services.audit_context import audit_mode
        manual = dict(self.manual_context)
        for value in self.manual_context_by_audio.values():
            manual.update(value)
        return audit_mode(self.has_relation_excel(), manual)

    def set_manual_context(self, context=None, per_audio=None):
        """Modalidad C: datos manuales de lote y/o por audio (nombre o ruta)."""
        from app.services.audit_context import normalize_manual_context
        self.manual_context = normalize_manual_context(context)
        self.manual_context_by_audio = {
            str(k): normalize_manual_context(v)
            for k, v in (per_audio or {}).items() if normalize_manual_context(v)}
        return self.audit_mode()

    def manual_context_for(self, item):
        merged = dict(self.manual_context)
        for key in (str(item.get("path") or ""), Path(str(item.get("path") or "")).name):
            merged.update(self.manual_context_by_audio.get(key) or {})
        return merged

    def add_audio_sources(self, sources, extract_dir):
        """Carga audios individuales, carpetas o ZIP (extracción segura)."""
        from app.services.audit_context import expand_audio_sources
        files = expand_audio_sources(sources, extract_dir)
        self.set_files(files)
        return files

    def get_relation_service(self):
        return self.relation_service

    def get_relation_service_methods(self):
        return [
            name
            for name in dir(self.relation_service)
            if not name.startswith("_")
            and callable(getattr(self.relation_service, name, None))
        ]

    def validate_relation(self):
        if not self.has_relation_excel():
            raise RuntimeError(
                "No hay un Excel de relacion cargado."
            )

        audio_files = [
            item["path"]
            for item in self.items
        ]

        validation = self.relation_service.validate_audio_files(
            audio_files
        )

        for item in self.items:
            record = self.relation_service.find_record(
                item["path"]
            )

            if record is None:
                item["relation"] = None
                item["relation_status"] = "sin_relacion"
                item["message"] = "Audio sin relacion en Excel"
            else:
                item["relation"] = record.to_dict()
                item["relation_status"] = "relacionado"

                if item.get("status") == "pendiente":
                    item["message"] = "Relacion Excel validada"

        self.relation_validation = validation
        return validation

    def get_relation_validation(self):
        return self.relation_validation

    def get_relation_summary(self):
        validation = self.relation_validation or {}

        return {
            "modo_excel": self.has_relation_excel(),
            "archivo_excel": self.relation_excel,
            "puntaje_minimo": validation.get(
                "puntaje_minimo",
                self.relation_service.get_minimum_score(),
            ),
            "total_coincidencias": validation.get(
                "total_coincidencias",
                0,
            ),
            "audios_sin_relacion": len(
                validation.get(
                    "audios_sin_relacion",
                    [],
                )
            ),
            "registros_sin_audio": len(
                validation.get(
                    "registros_sin_audio",
                    [],
                )
            ),
        }

    # =========================================================
    # COPIA SEGURA DE AUDIOS CLASIFICADOS
    # =========================================================

    @staticmethod
    def _safe_copy_path(output_directory, filename):
        output_dir = Path(output_directory)
        output_dir.mkdir(parents=True, exist_ok=True)

        source_name = Path(filename).name
        candidate = output_dir / source_name

        if not candidate.exists():
            return candidate

        stem = candidate.stem
        suffix = candidate.suffix
        counter = 2

        while True:
            alternate = output_dir / f"{stem}_{counter}{suffix}"
            if not alternate.exists():
                return alternate
            counter += 1

    def _copy_classified_audio(self, item, record, classification, output_directory):
        if not output_directory:
            return None

        source = Path(item["path"])
        if not source.exists():
            raise FileNotFoundError(
                f"No existe el audio original para copiar: {source}"
            )

        # output_directory es la carpeta usada para las transcripciones.
        # La clasificación se crea junto a ella, dentro de su carpeta padre.
        base_directory = Path(output_directory).resolve().parent
        classified_root = base_directory / "Audios Clasificados"

        approved = bool(classification.get("aprobado"))
        category = str(classification.get("clasificacion") or "REVISAR").strip().upper()
        from app.services.classification_policy import OPERATIONAL_FOLDERS, operational_folder_name
        folder_map = OPERATIONAL_FOLDERS
        from app.services.grave_date_policy import grave_date_folder
        date_folder = grave_date_folder(classification)
        destination_dir = classified_root / operational_folder_name(classification)
        # Separa lugar no autorizado o referencia distinta sin alterar calidad
        # ni afirmar fraude por la sola mención/transcripción de una referencia.
        metadata=item.get('analytics_metadata') or {}
        venues=(metadata.get('convenio_payment_validation') or {}).get('prior_unauthorized_venue') or {}
        card=metadata.get('card_validation') or {}
        reference_mismatch=str(card.get('result') or '').startswith('REVISAR - REFERENCIA DISTINTA')
        if venues.get('confirmed') or reference_mismatch:
            subfolder=('REFERENCIA_POR_CONFIRMAR' if reference_mismatch and not venues.get('confirmed')
                       else folder_map.get(category,'REVISAR'))
            destination_dir=(classified_root/date_folder/'LUGARES_NO_AUTORIZADOS'/subfolder
                             if date_folder else classified_root/'LUGARES_NO_AUTORIZADOS'/subfolder)

        correction = classification.get('output_label_correction') or {}
        from app.services.classification_policy import corrected_label_exportable
        corrected=corrected_label_exportable(classification)
        if category == 'APROBADO_ETIQUETA_CORREGIDA' or corrected:
            if not corrected or not correction.get('valid') or not correction.get('corrected_name'):
                raise ValueError('No existe evidencia suficiente para corregir el estatus de la copia.')
            from app.services.status_output_label import audio_output_filename
            filename = audio_output_filename(correction['corrected_name'],source.suffix)
        elif approved:
            if self.has_relation_excel():
                if record is None:
                    raise RuntimeError(
                        "No se puede copiar como APROBADO un audio sin relacion Excel."
                    )
                filename = self.relation_service.build_output_filename(source, record)
            else:
                filename = source.name
        else:
            # Los no aprobados sin una corrección sustentada conservan el nombre original.
            filename = source.name

        if corrected and (destination_dir/filename).exists():
            import hashlib
            destination_dir = destination_dir/('duplicado_'+hashlib.sha256(source.name.encode()).hexdigest()[:12])
            if (destination_dir/filename).exists():
                raise ValueError('Ya existe una copia de esta llamada con la etiqueta corregida.')

        destination = self._safe_copy_path(
            destination_dir,
            filename,
        )

        # Publicar únicamente una copia completa. Si el disco falla o cambia
        # el original durante la copia no debe quedar un audio truncado en
        # APROBADOS (ni en otra clasificación).
        from app.utils.file_utils import copy_verified_audio
        copy_verified_audio(source, destination)

        item["classified_audio_path"] = str(destination)
        item["copy_status"] = "copiado"
        item.pop('copy_error', None)

        return str(destination)

    @staticmethod
    def _record_copy_error(item, error):
        # El fallo de entrega es técnico. Conservar el dictamen completo,
        # incluyendo FALLA_GRAVE y sus alertas; permitir reintento del lote.
        item['copy_status'] = 'error'
        item['copy_error'] = str(error)
        item['classified_audio_path'] = None
        item['status'] = 'error'

    # =========================================================
    # OBTENER ESTADO
    # =========================================================

    def get_items(self):
        return self.items

    # =========================================================
    # PROCESAR TODO
    # =========================================================

    def process_all(
        self,
        output_directory=None,
        progress_callback=None,
    ):
        total = len(self.items)

        results = []
        batch_started = perf_counter()
        previous_elapsed = float(self.batch_elapsed_seconds or 0.0)
        runtime_context = self._runtime_context()
        self._prepare_runtime_refresh(output_directory, runtime_context)
        self._save_checkpoint(output_directory, completed=False)
        self.model_was_loaded_at_start = bool(
            getattr(whisper_service, "is_model_loaded", False)
        )
        context_model_unavailable=False

        for index, item in enumerate(
            self.items,
            start=1,
        ):
            if item.get("status") == "completado" or (item.get("status") == "error" and not item.get('copy_error')):
                continue
            item.pop('copy_error', None)
            item["status"] = "procesando"
            item["message"] = ""
            item["elapsed_seconds"] = 0.0
            item["whisper_seconds"] = 0.0
            item["analytics_seconds"] = 0.0
            item["copy_seconds"] = 0.0
            item["checkpoint_seconds"] = 0.0
            item_started = perf_counter()
            from app.services.pipeline_telemetry import begin as telemetry_begin, finish as telemetry_finish
            telemetry_start=telemetry_begin()
            asr_counts_before=dict(getattr(whisper_service,"inference_counters",{}))

            if progress_callback:
                progress_callback(
                    index,
                    total,
                    item,
                )

            try:
                self._retire_classified_copy(item, output_directory)
                whisper_started = perf_counter()

                # RECUPERACIÓN:
                # Si ya existe un JSON válido de esta llamada, reutiliza la
                # transcripción y evita volver a ejecutar Whisper.
                recovered_json = None
                recovered_payload = None
                candidate_json = None
                if output_directory:
                    candidate_json = (
                        Path(output_directory).expanduser().resolve()
                        / f"{Path(item['path']).stem}.json"
                    )
                    if candidate_json.exists():
                        try:
                            data = json.loads(candidate_json.read_text(encoding="utf-8-sig"))
                            if runtime_state.compatible_transcription(data, item, runtime_context['runtime']):
                                recovered_json = candidate_json
                                recovered_payload = data
                        except Exception:
                            recovered_json = None

                # El checkpoint puede contener lecturas y confirmaciones que no
                # están en el JSON inicial. Solo preferir el JSON si cambió desde
                # la última evaluación de esta llamada.
                saved_source = (item.get('evaluation_stamp') or {}).get('source', {})
                source_now = runtime_state.source_state(item, output_directory)
                sidecar_changed = bool(saved_source.get('sidecar_sha256') and
                    saved_source.get('sidecar_sha256') !=
                    source_now.get('sidecar_sha256'))
                if not sidecar_changed and runtime_state.compatible_transcription(
                        item.get('result'), item, runtime_context['runtime']):
                    recovered_payload = item['result']
                    recovered_json = None

                saved_runtime = (item.get('evaluation_stamp') or {}).get('runtime')
                if ((saved_source.get('audio') is not None and
                     saved_source['audio'] != source_now.get('audio')) or
                    (saved_runtime is not None and saved_runtime != runtime_context['runtime'])):
                    recovered_payload = None
                    recovered_json = None

                if recovered_payload is not None:
                    result = {
                        "ruta_json": str(recovered_json) if recovered_json else '',
                        "json_path": str(recovered_json) if recovered_json else '',
                        "archivo": Path(item["path"]).name,
                        "recuperado": True,
                    }
                    item["message"] = "Transcripción recuperada · sin reprocesar Whisper"
                else:
                    if candidate_json is not None and candidate_json.exists():
                        import hashlib
                        raw = candidate_json.read_bytes()
                        archive = self._get_checkpoint_path(output_directory).parent / 'historial_transcripciones'
                        archive.mkdir(parents=True, exist_ok=True)
                        target = archive / (candidate_json.stem + '_' + hashlib.sha256(raw).hexdigest() + '.json')
                        if not target.exists():
                            target.write_bytes(raw)
                    result = whisper_service.transcribe_audio(
                        audio_path=item["path"],
                        output_directory=output_directory,
                    )

                item["whisper_seconds"] = max(
                    0.0, perf_counter() - whisper_started
                )
                item["transcription_recovered"] = recovered_payload is not None
                item["processing_origin"] = {
                    "flow": "PROCESAMIENTO_POR_LOTES",
                    "engine_revision": AnalyticsService.ENGINE_REVISION,
                    "transcription_source": (
                        "TRANSCRIPCION_EXISTENTE" if recovered_payload is not None else "WHISPER_NUEVO"
                    ),
                }

                json_path = (
                    result.get("ruta_json")
                    or result.get("json_path")
                    or ""
                )

                if recovered_payload is None and not json_path:
                    raise RuntimeError(
                        "Whisper no devolvio la ruta JSON de la transcripcion."
                    )

                from app.services.checkpoint_reanalysis import transcription_with_saved_reviews
                if recovered_payload is None:
                    recovered_payload = json.loads(Path(json_path).read_text(encoding='utf-8-sig'))
                    if not runtime_state.compatible_transcription(recovered_payload, item, runtime_context['runtime']):
                        raise ValueError('Whisper devolvió una transcripción de otro audio o configuración.')
                transcription = transcription_with_saved_reviews(item, recovered_payload)
                if json_path:
                    # Conservar también las revisiones locales asociadas al JSON.
                    loaded = TranscriptionService.load_from_json(json_path)
                    loaded.metadata.update({key: value for key, value in transcription.metadata.items()
                                            if value is not None})
                    transcription = loaded
                # Conservar la evidencia antes del análisis: un error de reglas
                # no debe borrar una transcripción ya completada.
                item["result"] = recovered_payload

                record = (
                    self.relation_service.find_record(item["path"])
                    if self.has_relation_excel()
                    else None
                )

                if record is not None:
                    from dataclasses import replace
                    from app.services.account_source_validation import apply_output_name_authority
                    name_copy = {'relation':record.to_dict()}
                    if apply_output_name_authority(name_copy):
                        record = replace(record,nombre_final=name_copy['relation']['nombre_final'])
                        item['output_name_normalization'] = name_copy['output_name_normalization']

                # Un audio relacionado con un estatus NO autorizado puede ser,
                # por su propia naturaleza, un buzón/silencio/cuelgue y no
                # contener texto útil. Eso no es un fallo técnico de Whisper.
                #
                # En ese caso el lote lo conserva como procesado y lo envía a
                # REVISAR. Nunca se aprueba ni se renombra por esta vía.
                transcription_text = str(
                    getattr(transcription, "text", "") or ""
                ).strip()

                if (
                    record is not None
                    and not transcription_text
                    and not self.relation_service.is_status_authorized(
                        record.estatus_grabacion
                    )
                ):
                    minimum_score = self.relation_service.get_minimum_score()
                    classification = {
                        "clasificacion": "REVISAR",
                        "aprobado": False,
                        "score": 0.0,
                        "puntaje_minimo": minimum_score,
                        "cumple_puntaje": False,
                        "estatus_autorizado": False,
                        "tiene_nombre_final": bool(
                            str(record.nombre_final or "").strip()
                        ),
                        "motivo": (
                            f"estatus no autorizado: {record.estatus_grabacion}; "
                            "transcripción sin texto útil"
                        ),
                    }

                    item["relation"] = record.to_dict()
                    item["relation_status"] = "relacionado"
                    item["analytics"] = {}
                    item["analytics_metadata"] = {
                        "final_result": "REVISAR",
                        "empty_transcription": True,
                        "status_from_excel": record.estatus_grabacion,
                    }
                    item["compliance_score"] = 0.0
                    item["classification"] = classification
                    item["status"] = "completado"

                    try:
                        copy_started = perf_counter()
                        self._copy_classified_audio(
                            item=item,
                            record=record,
                            classification=classification,
                            output_directory=output_directory,
                        )
                        item["copy_seconds"] = max(0.0, perf_counter() - copy_started)
                    except Exception as copy_error:
                        self._record_copy_error(item, copy_error)

                    item["message"] = (
                        f"Sin texto útil · REVISAR · "
                        f"{record.estatus_grabacion}"
                    )
                    if item.get('copy_error'):
                        item['message'] += ' · Error de copia: ' + item['copy_error']

                    results.append(
                        {
                            "transcription": result,
                            "analytics": item["analytics"],
                            "classification": classification,
                            "classified_audio_path": item.get(
                                "classified_audio_path"
                            ),
                            "copy_status": item.get("copy_status"),
                        }
                    )

                    continue

                operational_context = {}
                manual_context = self.manual_context_for(item)
                if manual_context:
                    # Trazable en checkpoint/reporte: modalidad C muestra
                    # los datos capturados, no columnas Excel en blanco.
                    item["manual_context"] = dict(manual_context)
                if record is None and manual_context:
                    operational_context = dict(manual_context)
                    operational_context.setdefault("archivo_original", Path(item["path"]).name)

                if record is not None:
                    # El mismo contexto completo que usa el reanálisis. Recortar
                    # columnas invalidaba hechos humanos correctamente vinculados.
                    operational_context = (dict(item['relation'])
                        if self.relation_origin == 'CHECKPOINT' and item.get('relation')
                        else record.to_dict())

                analytics_started = perf_counter()
                analysis = AnalyticsService.analyze_transcription(
                    transcription,
                    operational_context=operational_context,
                )
                item["analytics_seconds"] = max(0.0, perf_counter() - analytics_started)
                # Resolver contexto tanto de ASR nuevo como guardado. No se
                # retranscribe la llamada completa: solo los fragmentos dudosos,
                # una vez por evidencia vinculada al audio y cuenta actuales.
                from app.services.context_audio_recovery import needs_recovery
                pending_context=needs_recovery(analysis.metadata)
                from app.services.context_evidence_policy import pending_third_recovery
                completing_third=pending_third_recovery(analysis.metadata)
                already_checked=bool((analysis.metadata.get('context_audio_validation')or{}).get('valid')and not completing_third)
                recovery_applicable=bool(pending_context and not already_checked
                    and (record is not None or not self.has_relation_excel()))
                if recovery_applicable and not whisper_service.has_local_medium_review and not whisper_service.is_model_loaded and not context_model_unavailable:
                    try:
                        # load_model y local_model_source solo admiten archivos
                        # locales completos (local_files_only=True).
                        whisper_service.load_model()
                    except Exception as context_load_error:
                        context_model_unavailable=True
                        item['context_asr_recovery_error']=str(context_load_error)
                        item['context_recovery_status']='MODELO_LOCAL_NO_DISPONIBLE'
                if recovery_applicable and (whisper_service.has_local_medium_review or whisper_service.is_model_loaded):
                    recovery_started=perf_counter()
                    try:
                        recovered_context=whisper_service.recover_review_context(item['path'],item['result'],
                            operational_context,analysis.metadata,**({'existing_record':item.get('context_asr_recovery')}if completing_third else{}))
                        if recovered_context is not None:
                            item['context_asr_recovery']=recovered_context
                            item.pop('context_asr_recovery_error',None)
                            item['context_recovery_status']='FRAGMENTOS_RELEIDOS_LOCALMENTE'
                            from app.services.context_audio_recovery import execution_status
                            executed=execution_status(recovered_context,new_only=bool(recovered_context.get('resumed_from_record_sha256')))
                            if executed['failed']:
                                item['context_recovery_status']='RELECTURA_PARCIAL_CON_ERRORES' if executed['completed'] else 'ERROR_RELECTURA'
                                item['context_asr_recovery_error']='Error en '+str(executed['failed'])+' fragmento(s) de segunda escucha.'
                            transcription.audio_path=item['path']
                            transcription.metadata['context_asr_recovery']=recovered_context
                            recovery_analysis_started=perf_counter()
                            analysis=AnalyticsService.analyze_transcription(transcription,
                                operational_context=operational_context)
                            item['analytics_seconds']+=max(0.,perf_counter()-recovery_analysis_started)
                    except Exception as recovery_error:
                        item['context_asr_recovery_error']=str(recovery_error)
                    item['context_recovery_seconds']=max(0.,perf_counter()-recovery_started)

                score = float(
                    getattr(
                        analysis,
                        "compliance_score",
                        0.0,
                    )
                    or 0.0
                )

                minimum_score = self.relation_service.get_minimum_score()

                if self.has_relation_excel() and record is None:
                    classification = {
                        "clasificacion": "REVISAR",
                        "aprobado": False,
                        "score": round(score, 2),
                        "puntaje_minimo": minimum_score,
                        "cumple_puntaje": score >= minimum_score,
                        "estatus_autorizado": False,
                        "tiene_nombre_final": False,
                        "motivo": "audio sin relacion en Excel",
                    }
                elif self.has_relation_excel():
                    # MODO A · AUDIOS + EXCEL
                    classification = self.relation_service.classify(
                        compliance_score=score,
                        record=record,
                    )
                else:
                    # MODO B · SOLO AUDIOS
                    # La aprobación depende del umbral y posteriormente de las
                    # reglas críticas/manuales de Analytics. No requiere Excel.
                    cumple_puntaje = score >= minimum_score
                    classification = {
                        "clasificacion": "APROBADO" if cumple_puntaje else "REVISAR",
                        "aprobado": bool(cumple_puntaje),
                        "score": round(score, 2),
                        "puntaje_minimo": minimum_score,
                        "cumple_puntaje": bool(cumple_puntaje),
                        "estatus_autorizado": None,
                        "tiene_nombre_final": None,
                        "modo": self.audit_mode(),
                        "motivo": (
                            f"score {score:.1f} >= mínimo {minimum_score:.1f}"
                            if cumple_puntaje
                            else f"score {score:.1f} < mínimo {minimum_score:.1f}"
                        ),
                    }

                analytics_data = analysis.to_dict()
                analytics_metadata = getattr(analysis, "metadata", {}) or {}
                # Duration metadata supplies the shared quality policy. There is
                # no parallel batch-only decision or accumulated rejection reason.
                # v3.5.5 · Regla general de duración para aprobación.
                # El mínimo es obligatorio; el máximo queda configurable y
                # desactivado por defecto (None).
                duration_seconds = float(
                    getattr(transcription, "duration_seconds", 0.0) or 0.0
                )
                duration_validation = {
                    "duration_seconds": round(duration_seconds, 2),
                    "minimum_seconds": float(MIN_APPROVAL_DURATION_SECONDS),
                    "maximum_seconds": (
                        float(MAX_APPROVAL_DURATION_SECONDS)
                        if MAX_APPROVAL_DURATION_SECONDS is not None
                        else None
                    ),
                    "minimum_met": duration_seconds >= float(MIN_APPROVAL_DURATION_SECONDS),
                    "maximum_met": (
                        True
                        if MAX_APPROVAL_DURATION_SECONDS is None
                        else duration_seconds <= float(MAX_APPROVAL_DURATION_SECONDS)
                    ),
                    "valid": True,
                    "result": "CUMPLE",
                    "reason": "",
                }

                if duration_seconds < float(MIN_APPROVAL_DURATION_SECONDS):
                    duration_validation["valid"] = False
                    duration_validation["result"] = "NO APROBADO - DURACION INSUFICIENTE"
                    duration_validation["reason"] = (
                        f"duración {duration_seconds:.1f}s < mínimo "
                        f"{float(MIN_APPROVAL_DURATION_SECONDS):.0f}s"
                    )

                elif (
                    MAX_APPROVAL_DURATION_SECONDS is not None
                    and duration_seconds > float(MAX_APPROVAL_DURATION_SECONDS)
                ):
                    duration_validation["valid"] = False
                    duration_validation["result"] = "REVISAR - DURACION EXCEDIDA"
                    duration_validation["reason"] = (
                        f"duración {duration_seconds:.1f}s > máximo "
                        f"{float(MAX_APPROVAL_DURATION_SECONDS):.0f}s"
                    )

                analytics_metadata["duration_validation"] = duration_validation
                if isinstance(analytics_data, dict):
                    analytics_data.setdefault("metadata", analytics_metadata)

                # Una sola puerta de decisión para individual, lote con Excel y solo audios.
                classification['missing_excel_relation'] = bool(self.has_relation_excel() and record is None)
                decision = AnalyticsService.shared_quality_decision(
                    analytics_metadata, score, minimum_score, duration_seconds, classification)
                classification.update(decision)
                operational_class = decision["clasificacion"]
                if decision.get('short_duration_approval'):
                    duration_validation.update(valid=True,result='APROBADO_DURACION_MENOR',reason=decision['motivo'])
                # Un mismo dictamen en checkpoint, reporte y metadatos.
                from app.services.audit_context import coverage_evaluation
                coverage_context = dict(operational_context)
                if record is not None:
                    coverage_context.update(record.to_dict())
                coverage = coverage_evaluation(
                    self.audit_mode(), coverage_context, analytics_metadata, decision)
                analytics_metadata["audit_coverage"] = coverage
                classification["audit_mode"] = coverage["mode"]
                classification["coverage_pct"] = coverage["coverage_pct"]
                classification["not_verifiable"] = coverage["not_verifiable"]
                classification["review_causes"] = coverage["review_causes"]
                classification["hangup_origin"] = coverage["hangup"]["origin"]
                if coverage["mode"] != "CON_EXCEL":
                    classification["dictaminacion_autonoma"] = (
                        (analytics_metadata.get("status_validation") or {}).get("detected_status"))
                    # Sin dictaminación original no hay MAL DICTAMINADO; en
                    # modalidad C con estatus manual capturado sí procede
                    # la comparación contra ese original.
                    if not str(coverage_context.get("estatus_grabacion") or "").strip():
                        classification["mal_dictaminado"] = None
                if record is None and not str(
                        coverage_context.get("estatus_grabacion") or "").strip():
                    # Sin relación Excel no hay dictaminación original:
                    # no MAL DICTAMINADO ni REVISAR por dato externo.
                    classification["mal_dictaminado"] = None
                analytics_metadata["final_result"] = operational_class
                analytics_metadata["shared_classification"] = decision
                from app.services.quality_decision import compliance_status_for
                analytics_data['compliance_status'] = compliance_status_for(decision)
                analytics_metadata['compliance_status_after_decision'] = analytics_data['compliance_status']
                if isinstance(analytics_data, dict):
                    analytics_data["metadata"] = analytics_metadata

                item["analytics"] = analytics_data
                item["analytics_metadata"] = analytics_metadata
                item["compliance_score"] = score
                item["classification"] = classification
                item["status"] = "completado"

                try:
                    copy_started = perf_counter()
                    self._copy_classified_audio(
                        item=item,
                        record=record,
                        classification=classification,
                        output_directory=output_directory,
                    )
                    item["copy_seconds"] = max(0.0, perf_counter() - copy_started)
                except Exception as copy_error:
                    self._record_copy_error(item, copy_error)

                if self.has_relation_excel() and record is None:
                    item["message"] = (
                        f"Analytics {score:.1f}% · {classification['clasificacion']} · "
                        "audio sin relacion en Excel"
                    )
                else:
                    item["message"] = (
                        f"Analytics {score:.1f}% · "
                        f"{classification['clasificacion']} · "
                        f"{classification['motivo']}"
                    )

                if item.get('copy_error'):
                    item['message'] += ' · Error de copia: ' + item['copy_error']

                results.append(
                    {
                        "transcription": result,
                        "analytics": item["analytics"],
                        "classification": classification,
                        "classified_audio_path": item.get("classified_audio_path"),
                        "copy_status": item.get("copy_status"),
                    }
                )

            except Exception as error:
                item["status"] = "error"
                item["message"] = str(error)
                item["analytics"] = {}
                item["analytics_metadata"] = {"final_result": "ERROR"}
                item["classification"] = {"clasificacion": "ERROR", "aprobado": False,
                                          "motivo": str(error)}
                item["compliance_score"] = None
                item["classified_audio_path"] = None
                item["copy_status"] = "ERROR_ANALISIS_O_PROCESAMIENTO"
            finally:
                if item.get('status') == 'completado':
                    item['evaluation_stamp'] = runtime_state.make_stamp(item, runtime_context, output_directory)
                # Guarda primero los tiempos de trabajo y mide por separado el checkpoint.
                item["elapsed_seconds"] = max(0.0, perf_counter() - item_started)
                self.batch_elapsed_seconds = previous_elapsed + max(0.0, perf_counter() - batch_started)
                checkpoint_started = perf_counter()
                self._save_checkpoint(output_directory, completed=False)
                item["checkpoint_seconds"] = max(0.0, perf_counter() - checkpoint_started)
                item["pipeline_telemetry"]=telemetry_finish(telemetry_start,item)
                item["pipeline_telemetry"]["primary_service_counters"]={k:v-asr_counts_before.get(k,0) for k,v in getattr(whisper_service,"inference_counters",{}).items()}

                # Reporte incremental de seguridad.
                # Se actualiza cada 10 audios finalizados para no penalizar el rendimiento.
                finished_count = sum(
                    1 for batch_item in self.items
                    if batch_item.get("status") in ("completado", "error")
                )
                if (
                    output_directory
                    and finished_count > 0
                    and finished_count % self.partial_report_every == 0
                ):
                    try:
                        self.generate_partial_report(output_directory)
                    except Exception as partial_error:
                        item["partial_report_error"] = str(partial_error)

                # El total visible incluye también el costo real de guardar el checkpoint.
                item["elapsed_seconds"] = max(0.0, perf_counter() - item_started)
                self.batch_elapsed_seconds = previous_elapsed + max(0.0, perf_counter() - batch_started)

            if progress_callback:
                progress_callback(
                    index,
                    total,
                    item,
                )

        self.batch_elapsed_seconds = previous_elapsed + max(0.0, perf_counter() - batch_started)

        export_started=perf_counter()
        # Actualiza una última vez el reporte parcial antes del reporte final.
        if self.items and output_directory:
            try:
                self.generate_partial_report(output_directory)
            except Exception:
                pass

        # Genera un único Excel al finalizar todo el lote.
        # Un fallo del reporte no invalida transcripciones ni clasificaciones.
        self.last_report_path = None
        if self.items:
            try:
                self.last_report_path = BatchReportService.generate_report(
                    items=self.items,
                    output_directory=output_directory,
                    minimum_score=self.relation_service.get_minimum_score(),
                )
            except Exception as report_error:
                # Conserva el lote terminado y deja disponible el error para UI/log.
                self.last_report_path = None
                for item in self.items:
                    if item.get("status") == "completado":
                        item["report_error"] = str(report_error)

        from app.services.nonpayment_report_service import NonpaymentReportService
        companion_status = NonpaymentReportService.report_status(self.last_report_path)
        self.last_nonpayment_report_path = companion_status['path']
        self.nonpayment_report_error = companion_status['error']

        # v3.6.18: "completed" significa lote terminado sin errores. Si hubo
        # errores, el checkpoint queda recuperable y no aparenta éxito total.
        batch_errors = sum(1 for batch_item in self.items if batch_item.get("status") == "error")
        self._save_checkpoint(output_directory, completed=(batch_errors == 0))
        self.batch_telemetry={'wall_seconds':perf_counter()-batch_started,
            'export_and_final_checkpoint_seconds':perf_counter()-export_started,
            'items':len(self.items),'completed':sum(i.get('status')=='completado' for i in self.items),
            'errors':batch_errors,'workers':1,'scope':'CURRENT_INVOCATION_INCLUDING_EXPORTS'}
        if output_directory:
            target=self._get_checkpoint_path(output_directory).parent/'rendimiento_lote.json'
            try:target.write_text(json.dumps(self.batch_telemetry,ensure_ascii=False,indent=2),encoding='utf-8')
            except OSError as error:self.batch_telemetry['telemetry_export_error']=type(error).__name__
        return results

    def generate_partial_report(self, output_directory):
        """Genera/actualiza el Excel de seguridad con resultados ya procesados."""
        self.last_partial_report_path = BatchReportService.generate_partial_report(
            items=self.items,
            output_directory=output_directory,
            minimum_score=self.relation_service.get_minimum_score(),
        )
        return self.last_partial_report_path

    def generate_partial_report_from_checkpoint(self, output_directory):
        """Reconstruye el Excel parcial directamente desde el checkpoint interrumpido."""
        path = self._get_checkpoint_path(output_directory)
        if not path.exists():
            raise FileNotFoundError("No existe checkpoint para generar el reporte parcial.")
        payload = json.loads(path.read_text(encoding="utf-8"))
        items = payload.get("items") or []
        processed = [
            item for item in items
            if item.get("status") in ("completado", "error")
        ]
        if not processed:
            raise ValueError("El checkpoint todavía no contiene audios procesados.")
        self.last_partial_report_path = BatchReportService.generate_partial_report(
            items=processed,
            output_directory=output_directory,
            minimum_score=self.relation_service.get_minimum_score(),
        )
        return self.last_partial_report_path

    def get_last_partial_report_path(self):
        return self.last_partial_report_path

    def get_last_report_path(self):
        """Devuelve la ruta del último Excel generado por el Batch."""
        return self.last_report_path

    def get_metrics(self):
        finished_items = [
            item for item in self.items
            if item.get("status") in ("completado", "error")
            and float(item.get("elapsed_seconds", 0.0) or 0.0) > 0
        ]
        finished_times = [float(item.get("elapsed_seconds", 0.0) or 0.0) for item in finished_items]
        average = sum(finished_times) / len(finished_times) if finished_times else 0.0

        # Promedio reciente: últimos 10 audios finalizados. Es más representativo
        # después de cambiar la configuración durante un lote reanudado.
        recent_items = finished_items[-10:]
        recent_times = [float(item.get("elapsed_seconds", 0.0) or 0.0) for item in recent_items]
        recent_average = sum(recent_times) / len(recent_times) if recent_times else 0.0

        def _avg(field):
            values = [float(item.get(field, 0.0) or 0.0) for item in recent_items]
            values = [value for value in values if value >= 0.0]
            return sum(values) / len(values) if values else 0.0

        whisper_average = _avg("whisper_seconds")
        analytics_average = _avg("analytics_seconds")
        copy_average = _avg("copy_seconds")
        checkpoint_average = _avg("checkpoint_seconds")
        measured = whisper_average + analytics_average + copy_average + checkpoint_average
        other_average = max(0.0, recent_average - measured)

        remaining = sum(
            1 for item in self.items
            if item.get("status") in ("pendiente", "procesando")
        )

        try:
            runtime = whisper_service.get_runtime_configuration()
        except Exception:
            runtime = {}

        return {
            "elapsed_seconds": self.batch_elapsed_seconds,
            "average_seconds": average,
            "recent_average_seconds": recent_average,
            "recent_sample_size": len(recent_items),
            "estimated_remaining_seconds": average * remaining,
            "recent_estimated_remaining_seconds": recent_average * remaining,
            "whisper_average_seconds": whisper_average,
            "analytics_average_seconds": analytics_average,
            "copy_average_seconds": copy_average,
            "checkpoint_average_seconds": checkpoint_average,
            "other_average_seconds": other_average,
            "runtime_configuration": runtime,
            "model_was_loaded_at_start": self.model_was_loaded_at_start,
            "model_is_loaded": bool(getattr(whisper_service, "is_model_loaded", False)),
        }

    # =========================================================
    # RESUMEN DE CLASIFICACION
    # =========================================================

    def get_classification_summary(self):
        from collections import Counter
        records=[i['classification'] for i in self.items if i.get('classification')]
        counts=Counter(str(c.get('clasificacion') or 'REVISAR').upper() for c in records)
        return {'analizados':len(records),'aprobados':sum(bool(c.get('aprobado')) for c in records),
            'revisar':counts['REVISAR'],'no_aprobados':sum(n for c,n in counts.items() if c.startswith('NO_APROBADO')),
            'fallas_graves':counts['FALLA_GRAVE'],'fallas_minimas':counts['FALLA_MINIMA'],'errores':counts['ERROR'],
            'errores_copia':sum(i.get('copy_status')=='error' for i in self.items),
            'aprobadas_duracion_menor':counts['APROBADO_DURACION_MENOR'],
            'llamadas_con_alertas_pendientes':sum(bool(c.get('requires_alert_review'))for c in records),
            'total_alertas_pendientes':sum(int(c.get('pending_alert_count')or 0)for c in records),
            'puntaje_minimo':self.relation_service.get_minimum_score()}

    # =========================================================
    # RESUMEN
    # =========================================================

    def get_summary(self):
        total = len(self.items)

        completed = sum(
            1
            for item in self.items
            if item["status"] == "completado"
        )

        errors = sum(
            1
            for item in self.items
            if item["status"] == "error"
        )

        pending = sum(
            1
            for item in self.items
            if item["status"] == "pendiente"
        )

        processing = sum(
            1
            for item in self.items
            if item["status"] == "procesando"
        )

        return {
            "total": total,
            "completed": completed,
            "errors": errors,
            "pending": pending,
            "processing": processing,
        }
