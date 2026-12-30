"""
============================================================
MRS Speech Analytics Professional
Servicio de transcripción con Faster-Whisper
============================================================
"""

from __future__ import annotations

import json
import logging
import threading
import importlib.metadata
from time import perf_counter

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.config.settings import TRANSCRIPTIONS_DIR
from app.services.settings_service import SettingsService
from app.services.asr_amount_recovery import missing_proposals, recover_amounts


LOGGER = logging.getLogger(__name__)


class WhisperServiceError(Exception):
    """Error controlado del servicio de transcripción."""


class WhisperService:
    """
    Servicio de transcripción con Faster-Whisper.

    Características:
    - Lee la configuración editable desde SettingsService.
    - Carga el modelo una sola vez.
    - Recarga automáticamente el modelo si cambia:
        * modelo
        * dispositivo
        * compute type
    - Respeta configuración de:
        * idioma
        * beam size
        * VAD
        * word timestamps
    - Permite sobrescribir parámetros por llamada.
    """

    def __init__(self) -> None:
        self._model = None

        # Configuración utilizada por el modelo actualmente cargado.
        self._loaded_model_config: Optional[
            Tuple[str, str, str]
        ] = None

        self._model_lock = threading.RLock()
        self._transcription_lock = threading.RLock()

    # =========================================================
    # ESTADO DEL MODELO
    # =========================================================

    @property
    def is_model_loaded(self) -> bool:
        return self._model is not None

    # =========================================================
    # CONFIGURACIÓN DE EJECUCIÓN
    # =========================================================

    @staticmethod
    def get_runtime_configuration() -> Dict[str, Any]:
        """
        Devuelve la configuración que Whisper utilizará
        en este momento.
        """

        configuration = SettingsService.load()

        return {
            "model": str(
                configuration.get(
                    "whisper_model",
                    "small",
                )
            ),

            "language": str(
                configuration.get(
                    "whisper_language",
                    "es",
                )
            ),

            "device": str(
                configuration.get(
                    "whisper_device",
                    "cpu",
                )
            ),

            "compute_type": str(
                configuration.get(
                    "whisper_compute_type",
                    "int8",
                )
            ),

            "beam_size": WhisperService._safe_int(
                configuration.get(
                    "whisper_beam_size",
                    5,
                ),
                default=5,
                minimum=1,
                maximum=20,
            ),

            "vad_filter": WhisperService._safe_bool(
                configuration.get(
                    "whisper_vad_filter",
                    True,
                )
            ),

            "word_timestamps": WhisperService._safe_bool(
                configuration.get(
                    "whisper_word_timestamps",
                    False,
                )
            ),
        }

    # =========================================================
    # CARGAR MODELO
    # =========================================================

    def _count_inference(self,name):
        if not hasattr(self,"inference_counters"):self.inference_counters={}
        self.inference_counters[name]=self.inference_counters.get(name,0)+1

    def load_model(
        self,
        model_name: Optional[str] = None,
        device: Optional[str] = None,
        compute_type: Optional[str] = None,
    ) -> None:
        """
        Carga Faster-Whisper.

        Si el modelo ya está cargado con la misma configuración,
        se reutiliza.

        Si cambió modelo, dispositivo o compute type,
        se vuelve a cargar automáticamente.
        """

        runtime = self.get_runtime_configuration()

        selected_model = str(
            model_name
            or runtime["model"]
        )

        selected_device = str(
            device
            or runtime["device"]
        )

        selected_compute_type = str(
            compute_type
            or runtime["compute_type"]
        )

        from app.services.offline_model_service import local_model_identity
        model_identity=local_model_identity(selected_model)
        requested_config = (
            selected_model,
            selected_device,
            selected_compute_type,
        )

        # -----------------------------------------------------
        # YA CARGADO CON LA MISMA CONFIGURACIÓN
        # -----------------------------------------------------

        if (
            self._model is not None
            and self._loaded_model_config
            == requested_config
            and getattr(self,"_loaded_model_identity",None)==model_identity
        ):
            self._count_inference("model_reuses")
            return

        # -----------------------------------------------------
        # CARGA / RECARGA
        # -----------------------------------------------------

        with self._model_lock:

            if (
                self._model is not None
                and self._loaded_model_config
                == requested_config
                and getattr(self,"_loaded_model_identity",None)==model_identity
            ):
                self._count_inference("model_reuses")
                return

            try:
                from faster_whisper import WhisperModel

                LOGGER.info(
                    (
                        "Cargando Faster-Whisper: "
                        "modelo=%s device=%s compute_type=%s"
                    ),
                    selected_model,
                    selected_device,
                    selected_compute_type,
                )

                from app.services.offline_model_service import local_model_source
                local_source = local_model_source(selected_model)
                new_model = WhisperModel(
                    local_source,
                    device=selected_device,
                    compute_type=selected_compute_type,
                    local_files_only=True,
                )

                from app.services.local_model_catalog import imported_model_info
                provenance=imported_model_info(local_source)
                self._count_inference("model_loads")
                self._model = new_model
                self._loaded_model_identity=model_identity
                self._model_provenance=provenance

                self._loaded_model_config = (
                    requested_config
                )

            except Exception as error:

                raise WhisperServiceError(
                    "No fue posible cargar Whisper.\n\n"
                    f"Modelo: {selected_model}\n"
                    f"Dispositivo: {selected_device}\n"
                    f"Tipo de cálculo: "
                    f"{selected_compute_type}\n\n"
                    f"Detalle: {error}"
                ) from error

    # =========================================================
    # DESCARGAR MODELO
    # =========================================================

    def unload_model(self) -> None:
        """
        Libera la referencia al modelo cargado.

        En la siguiente transcripción se volverá a cargar
        utilizando la configuración vigente.
        """

        with self._model_lock:
            self._model = None
            self._loaded_model_config = None

    @property
    def has_local_medium_review(self):
        """Medium importado localmente; consultar no carga pesos ni usa red."""
        from app.services.offline_model_service import local_model_identity
        return bool(local_model_identity('medium'))

    def recover_medium_context(self, audio_path, data, relation, metadata, *, model_source='medium',existing_record=None):
        """Segunda escucha Medium separada del modelo primario del lote."""
        from app.services.offline_model_service import local_model_source, local_model_identity
        from app.services.local_model_catalog import inspect_model
        import time
        began=time.perf_counter()
        with self._model_lock:
            reviewer=getattr(self,'_medium_reviewer',None)
            if reviewer is None:
                reviewer=WhisperService()
                self._medium_reviewer=reviewer
            identity=local_model_identity(str(model_source))
            key=(str(model_source),identity)
            # Reuse already verified, loaded weights. Any file/manifest/path
            # change (including same-size replacement) requires full integrity
            # and architecture verification before a new model is used.
            cached=identity is not None and getattr(self,'_verified_medium_key',None)==key
            source=getattr(self,'_verified_medium_source',None) if cached else None
            if not source:
                source=local_model_source(str(model_source))
                inspect_model(source,'medium')  # Never label Small as Medium.
            previous_model=reviewer._model
            reviewer.load_model(model_name=source,device='cpu',compute_type='int8')
            if identity != local_model_identity(str(model_source)):
                raise ValueError('El modelo Medium cambió durante su carga; no se usa esa lectura.')
            self._verified_medium_key=key
            self._verified_medium_source=source
            review_model=reviewer._model
        load_seconds=time.perf_counter()-began
        model_reused=bool(cached and previous_model is review_model)
        record=reviewer._collect_context(audio_path,data,relation,metadata,review_model,
            'Faster-Whisper:medium',focused=True,**({'existing_record':existing_record}if existing_record is not None else{}))
        if record:
            from app.services.context_audio_recovery import record_digest
            record.setdefault('stage_seconds',{})['model_load_or_reuse']=load_seconds
            record['model_reused']=model_reused
            record['model_configuration']={'model':str(model_source),'device':'cpu','compute_type':'int8'}
            record['record_sha256']=record_digest(record)
        return record

    def recover_review_context(self, audio_path, data, relation, metadata, *, existing_record=None):
        """Usar Medium local cuando esté importado; registrar siempre el modelo real."""
        if self.has_local_medium_review:
            return self.recover_medium_context(audio_path,data,relation,metadata,**({'existing_record':existing_record}if existing_record is not None else{}))
        return self.recover_context(audio_path,data,relation,metadata,**({'existing_record':existing_record}if existing_record is not None else{}))

    def recover_context(self, audio_path, data, relation, metadata, *, existing_record=None):
        """Dos lecturas locales con el modelo actual; no descarga ni sustituye ASR."""
        with self._model_lock:
            model=self._model
            if model is None:return None
            loaded=self._loaded_model_config
            selected=str(data.get('modelo')or'')
            if selected and loaded and loaded[0]!=selected:
                self.load_model(model_name=selected,device=data.get('dispositivo')or loaded[1],
                                compute_type=data.get('tipo_calculo')or loaded[2])
                model=self._model
        return self._collect_context(audio_path,data,relation,metadata,model,
            'Faster-Whisper:'+str(data.get('modelo')or'local'),**({'existing_record':existing_record}if existing_record is not None else{}))

    def _collect_context(self, audio_path, data, relation, metadata, model, model_label, *, focused=False,existing_record=None):
        from app.services.recovery_requests import requests
        routed = requests(metadata)
        if existing_record is None and routed and not any(r['action'] == 'ASR_CANDIDATE' for r in routed):
            return None
        from faster_whisper.audio import decode_audio
        from app.services.context_audio_recovery import collect
        if existing_record is not None:
            from app.services.context_audio_recovery import validate
            checked=validate(existing_record,data,relation,audio_path)
            if not checked.get('valid')or not checked.get('third_listening_pending'):return None
        import time
        from copy import deepcopy
        began=time.perf_counter()
        samples = decode_audio(str(audio_path), sampling_rate=16000)
        decode_seconds=time.perf_counter()-began
        cache={}  # Scoped to this audio and model; never reuse a different call's PCM.
        stage={'audio_decode':decode_seconds,'lock_wait':0.,'inference':0.,'cache_hits':0,'decoder_calls':0}
        language = str(data.get('idioma_solicitado') or 'es')
        if language.lower() == 'auto':
            language = None

        def read_window(start, end, beam):
            key=(start,end,beam,language)
            if key in cache:
                stage['cache_hits']+=1
                return dict(deepcopy(cache[key]),cache_hit=True,stage_seconds={'lock_wait':0.,'inference':0.})
            audio = samples[int(start*16000):int(end*16000)]
            queued=time.perf_counter()
            with self._transcription_lock:
                acquired=time.perf_counter()
                stream, _ = model.transcribe(audio, language=language,
                    task='transcribe', beam_size=beam, vad_filter=False,
                    word_timestamps=False, condition_on_previous_text=False)
                rows = []
                for segment in stream:
                    row = {'text':str(segment.text).strip(),
                           'start':float(segment.start)+start,'end':float(segment.end)+start}
                    for field in ('avg_logprob','no_speech_prob','compression_ratio'):
                        value = getattr(segment,field,None)
                        if isinstance(value,(int,float)):
                            row[field] = value
                    rows.append(row)
                finished=time.perf_counter()
            timings={'lock_wait':acquired-queued,'inference':finished-acquired}
            stage['lock_wait']+=timings['lock_wait'];stage['inference']+=timings['inference'];stage['decoder_calls']+=1
            result={'text':' '.join(r['text'] for r in rows),'segments':rows,'stage_seconds':timings,'cache_hit':False}
            cache[key]=deepcopy(result)
            return result

        if existing_record is not None:
            from app.services.context_audio_recovery import complete_pending_thirds
            record=complete_pending_thirds(existing_record,audio_path,data,relation,read_window,model_label)
        else:
            record=collect(audio_path,data,relation,metadata,read_window,
                           model_label,include_tail=True,focused=focused)
        if record:
            from app.services.context_audio_recovery import record_digest
            record['stage_seconds']=stage
            record['stage_seconds']['context_total']=time.perf_counter()-began
            record['record_sha256']=record_digest(record)
        return record

    # =========================================================
    # TRANSCRIBIR AUDIO
    # =========================================================

    def transcribe_audio(
        self,
        audio_path: str | Path,
        output_directory: Optional[str | Path] = None,
        language: Optional[str] = None,
        beam_size: Optional[int] = None,
        vad_filter: Optional[bool] = None,
        word_timestamps: Optional[bool] = None,
        profile: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Transcribe un archivo de audio.

        Los parámetros recibidos explícitamente tienen prioridad.

        Si se omiten, se toman desde SettingsService.
        """

        # -----------------------------------------------------
        # CONFIGURACIÓN
        # -----------------------------------------------------

        runtime = self.get_runtime_configuration()

        selected_model = runtime[
            "model"
        ]

        selected_device = runtime[
            "device"
        ]

        selected_compute_type = runtime[
            "compute_type"
        ]

        configured_language = str(
            runtime[
                "language"
            ]
            or "es"
        )

        # Perfil explícito (laboratorio): sin perfil, comportamiento
        # histórico intacto. Con perfil, sus valores mandan salvo que el
        # llamador pase parámetros explícitos.
        profile_config = None
        profile_identity = None
        if profile is not None:
            from app.services.whisper_profiles import (
                get_profile, profile_identity as _identity)
            profile_config = get_profile(profile)
            profile_identity = _identity(profile)
            if beam_size is None:
                beam_size = profile_config["beam_size"]
            if vad_filter is None:
                vad_filter = profile_config["vad_filter"]
            if word_timestamps is None:
                word_timestamps = profile_config["word_timestamps"]

        # -----------------------------------------------------
        # IDIOMA
        # -----------------------------------------------------

        requested_language = (
            str(language).strip()
            if language is not None
            else configured_language.strip()
        )

        # Faster-Whisper usa language=None para autodetección.
        if requested_language.lower() == "auto":
            selected_language = None
        else:
            selected_language = (
                requested_language
            )

        # -----------------------------------------------------
        # BEAM SIZE
        # -----------------------------------------------------

        selected_beam_size = self._safe_int(
            beam_size
            if beam_size is not None
            else runtime[
                "beam_size"
            ],
            default=runtime[
                "beam_size"
            ],
            minimum=1,
            maximum=20,
        )

        # -----------------------------------------------------
        # VAD
        # -----------------------------------------------------

        selected_vad_filter = (
            self._safe_bool(
                vad_filter
            )
            if vad_filter is not None
            else self._safe_bool(
                runtime[
                    "vad_filter"
                ]
            )
        )

        # -----------------------------------------------------
        # WORD TIMESTAMPS
        # -----------------------------------------------------

        selected_word_timestamps = (
            self._safe_bool(
                word_timestamps
            )
            if word_timestamps is not None
            else self._safe_bool(
                runtime[
                    "word_timestamps"
                ]
            )
        )

        # -----------------------------------------------------
        # AUDIO
        # -----------------------------------------------------

        path = (
            Path(audio_path)
            .expanduser()
            .resolve()
        )

        self._validate_audio(
            path
        )

        # -----------------------------------------------------
        # DIRECTORIO DESTINO
        # -----------------------------------------------------

        destination = (
            Path(
                output_directory
            )
            .expanduser()
            .resolve()

            if output_directory

            else Path(
                TRANSCRIPTIONS_DIR
            ).resolve()
        )

        destination.mkdir(
            parents=True,
            exist_ok=True,
        )

        # -----------------------------------------------------
        # CARGAR MODELO
        # -----------------------------------------------------

        # Fijar el objeto y su procedencia para toda la llamada, incluidos
        # reintentos y ventanas. Un cambio de configuración no cambia el audio
        # que ya se estaba transcribiendo ni su nombre de modelo registrado.
        with self._model_lock:
            self.load_model(model_name=selected_model,device=selected_device,compute_type=selected_compute_type)
            active_model=self._model
            active_provenance=getattr(self,'_model_provenance',None)

        # -----------------------------------------------------
        # TRANSCRIPCIÓN
        # -----------------------------------------------------

        # Cronómetro interno de Whisper. Mide la inferencia real
        # (incluye un posible reintento sin VAD si fuera necesario).
        transcription_started = perf_counter()
        effective_vad_filter = selected_vad_filter

        try:
            segments, information = (
                self._run_transcription(
                    path=path,
                    model=active_model,
                    language=selected_language,
                    beam_size=selected_beam_size,
                    vad_filter=selected_vad_filter,
                    word_timestamps=(
                        selected_word_timestamps
                    ),
                    profile_config=profile_config,
                )
            )

        except Exception as first_error:

            # -------------------------------------------------
            # FALLBACK SIN VAD
            # -------------------------------------------------

            if selected_vad_filter:

                LOGGER.warning(
                    "Reintentando sin VAD: %s",
                    path.name,
                )

                try:
                    segments, information = (
                        self._run_transcription(
                            path=path,
                            model=active_model,
                            language=selected_language,
                            beam_size=(
                                selected_beam_size
                            ),
                            vad_filter=False,
                            word_timestamps=(
                                selected_word_timestamps
                            ),
                            profile_config=profile_config,
                        )
                    )
                    effective_vad_filter = False

                except Exception as retry_error:

                    raise WhisperServiceError(
                        "No fue posible transcribir "
                        "el audio:\n"
                        f"{path.name}\n\n"
                        f"Primer intento: "
                        f"{first_error}\n"
                        f"Segundo intento sin VAD: "
                        f"{retry_error}"
                    ) from retry_error

            else:

                raise WhisperServiceError(
                    "No fue posible transcribir "
                    "el audio:\n"
                    f"{path.name}\n\n"
                    f"Detalle: {first_error}"
                ) from first_error

        transcription_seconds = max(
            0.0,
            perf_counter() - transcription_started,
        )

        # -----------------------------------------------------
        # SEGMENTOS
        # -----------------------------------------------------

        normalized_segments = (
            self._consume_segments(
                segments,
                include_words=(
                    selected_word_timestamps
                ),
            )
        )

        complete_text = self._join_text(
            normalized_segments
        )

        # -----------------------------------------------------
        # DURACIÓN
        # -----------------------------------------------------

        duration = float(
            getattr(
                information,
                "duration",
                0.0,
            )
            or 0.0
        )

        # -----------------------------------------------------
        # IDIOMA DETECTADO
        # -----------------------------------------------------

        detected_language = getattr(
            information,
            "language",
            selected_language
            or "",
        )

        # -----------------------------------------------------
        # RESULTADO
        # -----------------------------------------------------

        data = {
            "archivo": path.name,

            "ruta_audio": str(
                path
            ),

            "modelo": selected_model,
            "modelo_identidad": active_provenance,

            "dispositivo": selected_device,

            "tipo_calculo": (
                selected_compute_type
            ),

            "idioma_solicitado": (
                requested_language
            ),

            "idioma_detectado": (
                detected_language
            ),

            "probabilidad_idioma": float(
                getattr(
                    information,
                    "language_probability",
                    0.0,
                )
                or 0.0
            ),

            "beam_size": (
                selected_beam_size
            ),

            "vad_filter": (
                selected_vad_filter
            ),

            "word_timestamps": (
                selected_word_timestamps
            ),

            "duracion_segundos": (
                duration
            ),

            "duracion_legible": (
                self._format_duration(
                    duration
                )
            ),

            # Métricas de rendimiento para diagnóstico.
            "tiempo_whisper_segundos": round(
                transcription_seconds,
                3,
            ),

            "tiempo_whisper_legible": (
                self._format_duration(
                    transcription_seconds
                )
            ),

            # factor_tiempo_real < 1.0 significa que Whisper
            # transcribió más rápido que la duración del audio.
            "factor_tiempo_real": round(
                (transcription_seconds / duration)
                if duration > 0
                else 0.0,
                4,
            ),

            # Ejemplo: 2.50x = procesa 2.5 segundos de audio
            # por cada segundo de reloj.
            "velocidad_tiempo_real_x": round(
                (duration / transcription_seconds)
                if transcription_seconds > 0
                else 0.0,
                3,
            ),

            "vad_efectivo": (
                effective_vad_filter
            ),

            "perfil_whisper": profile_identity,

            "texto": (
                complete_text
            ),

            "segmentos": (
                normalized_segments
            ),

            "fecha_transcripcion": (
                datetime.now().isoformat(
                    timespec="seconds"
                )
            ),
        }

        # -----------------------------------------------------
        # GUARDAR TXT + JSON
        # -----------------------------------------------------

        recovery_started = perf_counter()
        data["recuperacion_importes"] = self.recover_missing_amounts(
            path, complete_text, normalized_segments, selected_language, model=active_model)
        data["tiempo_recuperacion_importes_segundos"] = round(perf_counter()-recovery_started, 3)
        transcription_seconds = max(0.0, perf_counter()-transcription_started)
        data.update({
            "tiempo_whisper_segundos": round(transcription_seconds, 3),
            "tiempo_whisper_legible": self._format_duration(transcription_seconds),
            "factor_tiempo_real": round(transcription_seconds/duration, 4) if duration else 0.0,
            "velocidad_tiempo_real_x": round(duration/transcription_seconds, 3) if transcription_seconds else 0.0,
            "revision_transcripcion": "3.6.19-r14",
            "versiones_asr": self._dependency_versions(),
        })
        data.update(
            self._save_outputs(
                audio_path=path,
                output_directory=destination,
                data=data,
            )
        )

        return data

    # =========================================================
    # EJECUTAR FASTER-WHISPER
    # =========================================================

    def recover_missing_amounts(self, audio_path, text, segments, language="es", *, model=None):
        """Releer únicamente ofertas incompletas; conservar el texto original."""
        if str(language or "").lower() == "auto":
            language = None
        if not missing_proposals(text, segments):
            return recover_amounts(text, segments, lambda *args: "")
        audio = None

        def read_window(start, end, beam):
            nonlocal audio,model
            if model is None:
                with self._model_lock:
                    if self._model is None:self.load_model()
                    model=self._model
            if audio is None:
                from faster_whisper.audio import decode_audio
                audio = decode_audio(str(audio_path), sampling_rate=16000)
            clip = audio[int(start*16000):min(len(audio), int(end*16000))]
            if len(clip) == 0:
                raise ValueError("Ventana de audio vacía")
            with self._transcription_lock:
                self._count_inference("amount_window_attempts")
                generated, _ = model.transcribe(
                    clip, language=language, task="transcribe", beam_size=beam,
                    vad_filter=False, word_timestamps=True,
                    condition_on_previous_text=False, temperature=0)
                return " ".join(s.text.strip() for s in generated)

        return recover_amounts(text, segments, read_window)

    @staticmethod
    def _dependency_versions():
        versions = {}
        for name in ("faster-whisper", "ctranslate2", "av"):
            try:
                versions[name] = importlib.metadata.version(name)
            except importlib.metadata.PackageNotFoundError:
                versions[name] = "desconocida"
        return versions

    def _run_transcription(
        self,
        *,
        path: Path,
        language: Optional[str],
        beam_size: int,
        vad_filter: bool,
        word_timestamps: bool,
        model=None,
        profile_config=None,
    ):
        selected_model=self._model if model is None else model
        if selected_model is None:
            raise WhisperServiceError(
                "El modelo Whisper no está cargado."
            )

        extra_kwargs = {}
        vad_parameters = (
            {"min_silence_duration_ms": 700, "speech_pad_ms": 200}
            if vad_filter else None
        )
        condition_on_previous_text = False
        if profile_config is not None:
            from app.services.whisper_profiles import supported_extra
            extra_kwargs, omitted = supported_extra(
                selected_model, profile_config.get("extra") or {})
            if omitted:
                LOGGER.warning(
                    "Parámetros Whisper no soportados por la versión "
                    "instalada, omitidos y declarados: %s", ", ".join(omitted))
            if vad_filter and profile_config.get("vad_parameters"):
                vad_parameters = dict(profile_config["vad_parameters"])
            condition_on_previous_text = bool(
                profile_config.get("condition_on_previous_text", False))

        with self._transcription_lock:

            self._count_inference("primary_decode_attempts")
            segment_generator, information = (
                selected_model.transcribe(
                    str(path),
                    language=language,
                    task="transcribe",
                    beam_size=beam_size,
                    vad_filter=vad_filter,
                    # Silero VAD es conservador por defecto. En llamadas
                    # telefónicas hay pausas frecuentes; 700 ms reduce
                    # trabajo innecesario sin usar un corte agresivo.
                    vad_parameters=vad_parameters,
                    word_timestamps=(
                        word_timestamps
                    ),
                    condition_on_previous_text=condition_on_previous_text,
                    **extra_kwargs,
                )
            )

            # La transcripción real ocurre al consumir
            # el generador.
            segments = list(
                segment_generator
            )

        return (
            segments,
            information,
        )

    # =========================================================
    # VALIDAR AUDIO
    # =========================================================

    @staticmethod
    def _validate_audio(
        path: Path,
    ) -> None:

        if not path.exists():
            raise FileNotFoundError(
                f"No existe el archivo:\n{path}"
            )

        if not path.is_file():
            raise WhisperServiceError(
                f"La ruta no es un archivo:\n{path}"
            )

        if path.stat().st_size <= 0:
            raise WhisperServiceError(
                f"El archivo está vacío:\n{path.name}"
            )

    # =========================================================
    # CONSUMIR SEGMENTOS
    # =========================================================

    @staticmethod
    def _consume_segments(
        segments,
        include_words: bool,
    ) -> List[Dict[str, Any]]:

        result: List[
            Dict[str, Any]
        ] = []

        for index, segment in enumerate(
            segments
        ):

            item = {
                "id": int(
                    getattr(
                        segment,
                        "id",
                        index,
                    )
                ),

                "inicio": round(
                    float(
                        getattr(
                            segment,
                            "start",
                            0.0,
                        )
                        or 0.0
                    ),
                    3,
                ),

                "fin": round(
                    float(
                        getattr(
                            segment,
                            "end",
                            0.0,
                        )
                        or 0.0
                    ),
                    3,
                ),

                "texto": str(
                    getattr(
                        segment,
                        "text",
                        "",
                    )
                    or ""
                ).strip(),
            }

            # Confianza del segmento: antes se descartaba y ambos motores
            # recibían la transcripción primaria sin evidencia de calidad.
            for field in ("avg_logprob", "no_speech_prob",
                          "compression_ratio", "temperature"):
                value = getattr(segment, field, None)
                if isinstance(value, (int, float)):
                    item[field] = round(float(value), 4)

            # -------------------------------------------------
            # PALABRAS
            # -------------------------------------------------

            if include_words:

                words = []

                for word in (
                    getattr(
                        segment,
                        "words",
                        None,
                    )
                    or []
                ):

                    words.append(
                        {
                            "palabra": str(
                                getattr(
                                    word,
                                    "word",
                                    "",
                                )
                                or ""
                            ),

                            "inicio": round(
                                float(
                                    getattr(
                                        word,
                                        "start",
                                        0.0,
                                    )
                                    or 0.0
                                ),
                                3,
                            ),

                            "fin": round(
                                float(
                                    getattr(
                                        word,
                                        "end",
                                        0.0,
                                    )
                                    or 0.0
                                ),
                                3,
                            ),

                            "probabilidad": round(
                                float(
                                    getattr(
                                        word,
                                        "probability",
                                        0.0,
                                    )
                                    or 0.0
                                ),
                                4,
                            ),
                        }
                    )

                item[
                    "palabras"
                ] = words

            result.append(
                item
            )

        return result

    # =========================================================
    # UNIR TEXTO
    # =========================================================

    @staticmethod
    def _join_text(
        segments: List[
            Dict[str, Any]
        ],
    ) -> str:

        return " ".join(
            segment.get(
                "texto",
                "",
            ).strip()

            for segment in segments

            if segment.get(
                "texto",
                "",
            ).strip()
        ).strip()

    # =========================================================
    # GUARDAR RESULTADOS
    # =========================================================

    @staticmethod
    def _save_outputs(
        *,
        audio_path: Path,
        output_directory: Path,
        data: Dict[str, Any],
    ) -> Dict[str, str]:

        txt_path = (
            output_directory
            / f"{audio_path.stem}.txt"
        )

        json_path = (
            output_directory
            / f"{audio_path.stem}.json"
        )

        # -----------------------------------------------------
        # TXT
        # -----------------------------------------------------

        txt_path.write_text(
            data.get(
                "texto",
                "",
            ),
            encoding="utf-8",
        )

        # -----------------------------------------------------
        # JSON
        # -----------------------------------------------------

        with json_path.open(
            "w",
            encoding="utf-8",
        ) as file:

            json.dump(
                data,
                file,
                ensure_ascii=False,
                indent=4,
            )

        return {
            "ruta_txt": str(
                txt_path
            ),

            "ruta_json": str(
                json_path
            ),
        }

    # =========================================================
    # DURACIÓN
    # =========================================================

    @staticmethod
    def _format_duration(
        seconds: float,
    ) -> str:

        total = max(
            int(
                round(
                    seconds
                )
            ),
            0,
        )

        hours, remainder = divmod(
            total,
            3600,
        )

        minutes, seconds = divmod(
            remainder,
            60,
        )

        return (
            f"{hours:02d}:"
            f"{minutes:02d}:"
            f"{seconds:02d}"
        )

    # =========================================================
    # BOOLEANO SEGURO
    # =========================================================

    @staticmethod
    def _safe_bool(
        value,
    ) -> bool:

        if isinstance(
            value,
            bool,
        ):
            return value

        if isinstance(
            value,
            str,
        ):

            normalized = (
                value
                .strip()
                .lower()
            )

            if normalized in {
                "true",
                "1",
                "yes",
                "si",
                "sí",
                "on",
            }:
                return True

            if normalized in {
                "false",
                "0",
                "no",
                "off",
            }:
                return False

        return bool(
            value
        )

    # =========================================================
    # ENTERO SEGURO
    # =========================================================

    @staticmethod
    def _safe_int(
        value,
        default=1,
        minimum=None,
        maximum=None,
    ) -> int:

        try:
            number = int(
                value
            )

        except (
            TypeError,
            ValueError,
        ):
            number = int(
                default
            )

        if (
            minimum is not None
            and number < minimum
        ):
            number = minimum

        if (
            maximum is not None
            and number > maximum
        ):
            number = maximum

        return number


# =============================================================
# INSTANCIA GLOBAL
# =============================================================

whisper_service = WhisperService()
