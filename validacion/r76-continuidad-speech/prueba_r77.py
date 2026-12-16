"""Prueba operativa r77: Excel real, Whisper local y comparación triple.

No repite el entrenamiento, no descarga modelos, no modifica el programa
operativo ni reglas/ponderaciones MRS y no disminuye REVISAR artificialmente.
El informe compartible es solo agregado anonimizado; el Excel de revisión
humana y su clave de correspondencia quedan en la carpeta privada.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import statistics
import sys
import time
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import diagnostico as D  # noqa: E402
import lanzador as L  # noqa: E402
import validar as V  # noqa: E402

OPERATIVE_PROJECT_REL = Path("proyecto") / "MRS_Speech_Analytics_v3.6.19_Revision"
OPERATIVE_MODELS_WIN = Path(
    r"C:\MRS_Desarrollo\SpeechA\proyecto"
    r"\MRS_Speech_Analytics_v3.6.19_Revision\data\models")
WHISPER_NAMES = ("small", "medium")
WHISPER_FILES = ("config.json", "model.bin", "tokenizer.json")
OPERATIONAL_CONTEXT_FIELDS = (
    "fecha", "campana", "fecha_asignacion", "vencimiento", "corte", "mora",
    "pago_minimo", "saldo_total", "asignacion", "numero_de_tarjeta")
REVIEW_COLUMNS = (
    "id_revision", "estrato", "evidencia_conversacion",
    "interlocutor_confirmado", "intencion_confirmada", "convenio_confirmado",
    "parcialidades_confirmadas", "negativa_confirmada", "recado_confirmado",
    "divulgacion_confirmada", "dictaminacion_confirmada",
    "falla_grave_confirmada", "correccion", "observaciones")


# ---------------------------------------------------------------------------
# A. Excel operativo con el lector existente del programa MRS
# ---------------------------------------------------------------------------

def operative_project(root: Path) -> Path:
    return root / OPERATIVE_PROJECT_REL


def load_relation_records(excel: Path, root: Path,
                          service_factory=None) -> dict:
    """Usa RelationService del programa operativo; nunca un lector paralelo."""
    if service_factory is None:
        project = operative_project(root)
        if not (project / "app" / "services" / "relation_service.py").is_file():
            raise L.MissingFileError(
                f"No se localizó el lector de Excel operativo en {project}. "
                "Actualice el repositorio completo; no se usa un lector "
                "paralelo con columnas supuestas.")
        if str(project) not in sys.path:
            sys.path.insert(0, str(project))
        try:
            from app.services.relation_service import RelationService
        except Exception as error:  # dependencia del programa operativo
            raise L.DependencyError(
                "No se pudo importar RelationService del programa MRS "
                f"({type(error).__name__}: {error}). Use el venv r76 "
                "py312 con openpyxl instalado.") from error
        service_factory = RelationService
    service = service_factory()
    summary = service.load_excel(excel)
    records = [record.to_dict() if hasattr(record, "to_dict") else dict(record)
               for record in service.records]
    return {"records": records, "summary": summary,
            "reader": "app.services.relation_service.RelationService",
            "required_columns": list(getattr(
                service, "REQUIRED_COLUMNS",
                ("archivo_original", "gestor", "estatus_grabacion",
                 "nombre_final")))}


def _name_key(value) -> str:
    return Path(str(value or "").replace("\\", "/")).name.casefold()


def _stem_key(value) -> str:
    return Path(str(value or "").replace("\\", "/")).stem.casefold()


def match_operational(audios: list[Path], checkpoints: list[dict],
                      records: list[dict],
                      historical_keys: list[str] | None = None) -> dict:
    """Mapeo explícito audio/checkpoint <-> Excel; sin asumir claves históricas.

    Coincide por nombre de audio (archivo_original/nombre_final) o por
    id_llamada presente en el checkpoint. Duplicados = ambigüedad reportada,
    nunca elección silenciosa. Las claves históricas anonimizadas solo se
    cuentan como no relacionadas si no coinciden por esas vías verificables.
    """
    by_name: dict[str, list[dict]] = defaultdict(list)
    by_id: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        for field in ("archivo_original", "nombre_final"):
            if record.get(field):
                by_name[_name_key(record[field])].append(record)
                by_name[_stem_key(record[field])].append(record)
        if record.get("id_llamada"):
            by_id[str(record["id_llamada"]).strip().casefold()].append(record)

    def unique(candidates: list[dict]) -> dict | None:
        distinct = {id(c): c for c in candidates}
        return next(iter(distinct.values())) if len(distinct) == 1 else None

    matched, ambiguous, unmatched_audios = [], [], []
    matched_record_ids: set[int] = set()
    for audio in audios:
        candidates = by_name.get(_name_key(audio.name), []) \
            or by_name.get(_stem_key(audio.name), [])
        record = unique(candidates)
        if record is not None:
            matched.append({"audio": audio, "record": record,
                            "via": "nombre_audio"})
            matched_record_ids.add(id(record))
        elif candidates:
            ambiguous.append(audio.name)
        else:
            unmatched_audios.append(audio.name)
    checkpoint_matches = 0
    for checkpoint in checkpoints:
        candidates = []
        for field in ("archivo_original", "audio", "file_name", "nombre"):
            if checkpoint.get(field):
                candidates = by_name.get(_name_key(checkpoint[field]), [])
                if candidates:
                    break
        if not candidates and checkpoint.get("id_llamada"):
            candidates = by_id.get(
                str(checkpoint["id_llamada"]).strip().casefold(), [])
        record = unique(candidates)
        if record is not None:
            checkpoint_matches += 1
            matched_record_ids.add(id(record))
    historical = historical_keys or []
    historical_matched = sum(
        1 for key in historical
        if unique(by_name.get(_name_key(key), [])
                  or by_name.get(_stem_key(key), [])) is not None)
    return {
        "matched": matched,
        "counts": {
            "audios": len(audios), "checkpoints": len(checkpoints),
            "excel_records": len(records),
            "audios_matched": len(matched),
            "audios_unmatched": len(unmatched_audios),
            "audios_ambiguous": len(ambiguous),
            "checkpoints_matched": checkpoint_matches,
            "excel_records_matched": len(matched_record_ids),
            "excel_records_without_audio": len(records) - len(matched_record_ids),
            "historical_keys": len(historical),
            "historical_keys_matched_by_name": historical_matched,
            "historical_keys_unmatched": len(historical) - historical_matched,
        },
        "ambiguous_audio_names_count": len(ambiguous),
        "historical_keys_assumed_equal_to_excel_ids": False,
    }


def require_matches(match: dict, excel: Path) -> None:
    counts = match["counts"]
    if counts["audios"] and counts["audios_matched"] == 0:
        raise L.DataError(
            f"El Excel {excel.name} tiene {counts['excel_records']} registros "
            f"pero CERO coinciden con los {counts['audios']} audios "
            f"seleccionados ({counts['audios_ambiguous']} ambiguos). No se "
            "acepta silenciosamente: seleccione el Excel correspondiente al "
            "lote o revise archivo_original/nombre_final/id_llamada.")
    if counts["excel_records"] == 0:
        raise L.DataError(
            f"El Excel {excel.name} no contiene registros válidos en "
            "Relacion_Audios. Seleccione el Excel operativo del lote.")


def operational_context(record: dict) -> dict:
    context = {field: record[field] for field in OPERATIONAL_CONTEXT_FIELDS
               if record.get(field) not in (None, "")}
    if record.get("datos_excel_original"):
        context["datos_excel_original"] = record["datos_excel_original"]
    return context


def find_checkpoints(private: Path, limit: int = 2000) -> list[dict]:
    found = []
    for base in (private, private.parent):
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*checkpoint*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8-sig"))
            except (OSError, ValueError):
                continue
            items = data.get("items") if isinstance(data, dict) else None
            if isinstance(items, list):
                found.extend(i for i in items if isinstance(i, dict))
            elif isinstance(data, dict):
                found.append(data)
            if len(found) >= limit:
                return found[:limit]
    return found


# ---------------------------------------------------------------------------
# B. Whisper operativo small/medium y selector de audios/ZIP
# ---------------------------------------------------------------------------

def _is_whisper_dir(path: Path) -> bool:
    return path.is_dir() and all(
        (path / name).is_file() and (path / name).stat().st_size > 0
        for name in WHISPER_FILES)


def whisper_search_bases(private: Path, root: Path) -> list[Path]:
    bases = [OPERATIVE_MODELS_WIN,
             Path(r"C:\MRS_Desarrollo\SpeechA\proyecto"
                  r"\MRS_Speech_Analytics_v3.6.19_Revision\data"),
             operative_project(root) / "data" / "models",
             operative_project(root) / "data",
             root / "data" / "models", private / "models",
             private.parent / "models"]
    env = os.environ.get("MRS_R76_WHISPER") or os.environ.get("MRS_WHISPER")
    if env:
        bases.insert(0, Path(env))
    seen, unique = set(), []
    for base in bases:
        key = str(base).casefold()
        if key not in seen:
            seen.add(key)
            unique.append(base)
    return unique


def find_whisper_models(private: Path, root: Path,
                        bases: list[Path] | None = None) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for base in bases if bases is not None else whisper_search_bases(private, root):
        if _is_whisper_dir(base) and base.name.casefold() in WHISPER_NAMES:
            found.setdefault(base.name.casefold(), base)
        for name in WHISPER_NAMES:
            for candidate in (base / name, base / "models" / name,
                              base / f"faster-whisper-{name}",
                              base / "models" / f"faster-whisper-{name}"):
                if name not in found and _is_whisper_dir(candidate):
                    found[name] = candidate
    return found


def configured_whisper_name(root: Path) -> str:
    settings = operative_project(root) / "app" / "config" / "settings.py"
    try:
        match = re.search(r'WHISPER_MODEL\s*=\s*["\'](small|medium)["\']',
                          settings.read_text(encoding="utf-8"))
    except OSError:
        match = None
    return match.group(1) if match else "small"


def choose_whisper(models: dict[str, Path], requested: str | None,
                   configured: str) -> tuple[str, Path] | None:
    if requested and requested.casefold() in WHISPER_NAMES:
        name = requested.casefold()
        return (name, models[name]) if name in models else None
    if requested:  # ruta explícita a un modelo existente
        path = Path(requested)
        if _is_whisper_dir(path):
            name = path.name.casefold()
            return (name if name in WHISPER_NAMES else "personalizado", path)
        return None
    for name in (configured, "small", "medium"):
        if name in models:
            return name, models[name]
    return None


def collect_audios(source: Path, private: Path, limit: int) -> list[Path]:
    if source.is_file() and source.suffix.lower() == ".zip":
        destination = private / "prueba_r77_audios" / source.stem
        destination.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(source) as archive:
            for member in archive.infolist():
                name = member.filename.replace("\\", "/")
                parts = Path(name).parts
                if name.startswith("/") or ".." in parts or ":" in parts[0]:
                    raise L.DataError(
                        f"ZIP de audios con ruta insegura: {member.filename}")
                if Path(name).suffix.lower() not in V.AUDIO_SUFFIXES:
                    continue
                target = destination / Path(name).name
                if not target.is_file():
                    target.write_bytes(archive.read(member))
        source = destination
    if source.is_file() and source.suffix.lower() in V.AUDIO_SUFFIXES:
        return [source]
    if source.is_dir():
        return sorted(p for p in source.rglob("*")
                      if p.is_file()
                      and p.suffix.lower() in V.AUDIO_SUFFIXES)[:limit]
    return []


def _select(kind: str, title: str) -> Path | None:
    """Selector gráfico sencillo; sin interfaz, pregunta por consola."""
    try:
        import tkinter as tk
        from tkinter import filedialog
        window = tk.Tk()
        window.withdraw()
        window.attributes("-topmost", True)
        if kind == "folder":
            chosen = filedialog.askdirectory(title=title, parent=window)
        elif kind == "audios":
            chosen = filedialog.askopenfilename(
                title=title, parent=window,
                filetypes=[("Audios o ZIP", "*.wav *.mp3 *.m4a *.flac *.ogg "
                            "*.opus *.zip"), ("Todos", "*.*")])
            if not chosen:
                chosen = filedialog.askdirectory(
                    title=title + " (carpeta)", parent=window)
        else:
            chosen = filedialog.askopenfilename(
                title=title, parent=window,
                filetypes=[("Excel operativo", "*.xlsx *.xlsm"),
                           ("Todos", "*.*")])
        window.destroy()
        return Path(chosen) if chosen else None
    except Exception:
        answer = input(f"{title}\nRuta (Enter para omitir): ").strip().strip('"')
        return Path(answer) if answer else None


# ---------------------------------------------------------------------------
# C/D. Comparación triple r74/r76/r77 con trazabilidad
# ---------------------------------------------------------------------------

def load_stored_predictions(private: Path, system: str) -> dict[str, dict]:
    path = (private / "evaluation" / "r76-validacion" / "VALIDATION"
            / f"predicciones_{system}.jsonl")
    if not path.is_file():
        return {}
    return {row["key"]: row for row in V._read_jsonl(path)}


def model_trace(private: Path) -> dict:
    inventory = V.inventory_models(private)
    hashes = {}
    for relative in ("models/incremental/real01/estado.npz",
                     "models/incremental/real01/hechos.int8.onnx",
                     "models/incremental/real01/registro.json"):
        path = private / relative
        if path.is_file():
            hashes[relative] = L.sha256(path)
    return {"inventory": inventory, "trained_model_hashes": hashes,
            "trained_model_present": bool(hashes),
            "training_repeated": False}


def compare_triple(references: list[dict],
                   predictions: dict[str, list[dict]]) -> dict:
    summaries = {system: V.summarize_system(references, rows)
                 for system, rows in predictions.items()}
    by_key = {system: {r["key"]: r for r in rows}
              for system, rows in predictions.items()}
    keys = [r["key"] for r in references
            if all(r["key"] in by_key[s] for s in predictions)]
    transitions = Counter()
    for key in keys:
        transitions[(
            by_key["r74"][key]["quality"], by_key["r76"][key]["quality"],
            by_key["r77"][key]["quality"])] += 1
    changed_r77 = [k for k in keys
                   if by_key["r77"][k]["quality"]
                   != by_key["r76"][k]["quality"]]
    learned_evidence_calls = sum(
        1 for k in keys
        if (by_key["r77"][k].get("integration") or {}).get("events"))
    return {
        "calls_compared": len(keys),
        "systems": summaries,
        "separated": {
            system: {
                "comprension_conversacional": {
                    "role_accuracy": summaries[system]["role"]["accuracy"],
                    "intent_accuracy": summaries[system]["intent"]["accuracy"]},
                "dictaminacion": summaries[system]["quality_distribution"],
                "calidad": {
                    "revisar": summaries[system]["quality_distribution"].get(
                        "REVISAR", 0),
                    "aprobado": summaries[system]["categories"]["aprobado"]},
            } for system in predictions},
        "quality_transitions_r74_r76_r77": {
            " -> ".join(str(part) for part in transition): count
            for transition, count in sorted(transitions.items())},
        "decisions_changed_r76_to_r77": len(changed_r77),
        "calls_with_learned_evidence_events_r77": learned_evidence_calls,
        "revisar": {system: summaries[system]["quality_distribution"].get(
            "REVISAR", 0) for system in predictions},
        "reference_origin": "RULE_ASSISTED_TEXT",
        "human_verified": False,
        "improvement_demonstrated": False,
        "note": ("Cambios de decisión trazados por transición agregada; la "
                 "mejora funcional exige referencias humanas, no solo "
                 "referencias asistidas."),
    }


def review_causes(rows: list[dict]) -> dict:
    return D.summarize_diagnosis(rows)


# ---------------------------------------------------------------------------
# E. Excel privado de revisión humana, ciego de verdad
# ---------------------------------------------------------------------------

def write_blind_review(sample: list[dict], texts: dict[str, str],
                       predictions: dict[str, dict], destination: Path,
                       key_destination: Path) -> dict:
    """Excel práctico sin predicción alguna; la clave va en archivo aparte."""
    try:
        from openpyxl import Workbook
        from openpyxl.worksheet.datavalidation import DataValidation
    except ImportError as error:
        raise L.DependencyError(
            "Falta openpyxl para generar el Excel de revisión humana; "
            "use el venv r76 py312.") from error
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Revision_humana"
    sheet.append(list(REVIEW_COLUMNS))
    sheet.freeze_panes = "A2"
    widths = {"id_revision": 14, "estrato": 22, "evidencia_conversacion": 110,
              "correccion": 40, "observaciones": 40}
    for index, column in enumerate(REVIEW_COLUMNS, 1):
        from openpyxl.utils import get_column_letter
        sheet.column_dimensions[get_column_letter(index)].width = widths.get(
            column, 24)
    key_rows = []
    for number, item in enumerate(sample, 1):
        review_id = f"REV-{number:03d}"
        sheet.append([review_id, item.get("stratum"),
                      texts.get(item["key"], "")] +
                     [None] * (len(REVIEW_COLUMNS) - 3))
        row = sheet.max_row
        sheet.cell(row=row, column=3).alignment = sheet.cell(
            row=row, column=3).alignment.copy(wrap_text=True, vertical="top")
        sheet.row_dimensions[row].height = 90
        key_rows.append({
            "id_revision": review_id, "key": item["key"],
            "stratum": item.get("stratum"),
            "predictions": {system: {
                field: predictions.get(system, {}).get(item["key"], {}).get(field)
                for field in ("role", "intent", "quality", "firm")}
                for system in ("r74", "r76", "r77")}})
    validations = {
        "interlocutor_confirmado": '"TITULAR,FAMILIAR,TERCERO,DESCONOCIDO"',
        "convenio_confirmado": '"SI,NO,NO_APLICA"',
        "parcialidades_confirmadas": '"SI,NO,NO_APLICA"',
        "negativa_confirmada": '"SI,NO"',
        "recado_confirmado": '"ACEPTADO,RECHAZADO,NO_APLICA"',
        "divulgacion_confirmada": '"SI,NO,NO_APLICA"',
        "falla_grave_confirmada": '"SI,NO"',
    }
    for column, options in validations.items():
        letter = sheet.cell(
            row=1, column=REVIEW_COLUMNS.index(column) + 1).column_letter
        validation = DataValidation(type="list", formula1=options,
                                    allow_blank=True)
        sheet.add_data_validation(validation)
        validation.add(f"{letter}2:{letter}{sheet.max_row}")
    instructions = workbook.create_sheet("Instrucciones")
    instructions.append(["Revise cada conversación y complete los campos de "
                         "confirmación. No se muestra la predicción de "
                         "ninguna versión durante la adjudicación."])
    instructions.column_dimensions["A"].width = 120
    destination.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(destination)
    V._write_jsonl(key_destination, key_rows)
    return {"rows": len(sample), "blind": True,
            "prediction_columns_present": False,
            "key_file_separate_private": True}


# ---------------------------------------------------------------------------
# F. Orquestación PROBAR_R77 (Windows de Daniela)
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Prueba operativa r77 sin repetir entrenamiento")
    parser.add_argument("--privado", type=Path)
    parser.add_argument("--audios", type=Path,
                        help="Carpeta, ZIP o audio del lote de prueba")
    parser.add_argument("--excel", type=Path, help="Excel operativo del lote")
    parser.add_argument("--whisper", help="small, medium o ruta del modelo")
    parser.add_argument("--limite-audios", type=int, default=50)
    parser.add_argument("--limite", type=int,
                        help="Limitar conversaciones VALIDATION (prueba rápida)")
    parser.add_argument("--sin-interfaz", action="store_true",
                        help="No abrir selectores; usar solo argumentos")
    args = parser.parse_args(argv)
    started = time.perf_counter()
    root = L.repo_root()
    private = V.find_trained_private(args.privado, root)
    print(f"Directorio privado entrenado detectado: {private}")
    V.maybe_reexec_in_venv(private)
    interactive = not args.sin_interfaz

    # Whisper operativo small/medium, sin descargar.
    models = find_whisper_models(private, root)
    configured = configured_whisper_name(root)
    requested = args.whisper
    if interactive and not requested and len(models) > 1:
        answer = input(
            f"Modelo Whisper detectado: {', '.join(sorted(models))}. "
            f"Configuración operativa: {configured}. "
            "Escriba small o medium (Enter = configuración operativa): "
        ).strip()
        requested = answer or None
    chosen = choose_whisper(models, requested, configured)
    print(f"Whisper localizados: {sorted(models) or 'ninguno'}; "
          f"seleccionado: {chosen[0] if chosen else 'ninguno'}")

    # Audios y Excel: selección manual si la automática no relaciona.
    audio_source = args.audios
    if audio_source is None and interactive:
        audio_source = _select(
            "audios", "Seleccione la carpeta o ZIP de audios de prueba")
    audios = collect_audios(audio_source, private, args.limite_audios) \
        if audio_source else []
    print(f"Audios del lote: {len(audios)}")

    excel_path = args.excel or D.find_operational_excel(private, root)
    records, reader_info = [], {}
    match = None
    while True:
        if excel_path is None and interactive:
            excel_path = _select(
                "excel", "Seleccione el Excel operativo del lote")
        if excel_path is None or not Path(excel_path).is_file():
            raise L.MissingFileError(
                "No se seleccionó el Excel operativo del lote. Ejecute de "
                "nuevo y elija el Excel de relación Audios + Excel.")
        loaded = load_relation_records(Path(excel_path), root)
        records, reader_info = loaded["records"], loaded
        checkpoints = find_checkpoints(private)
        historical = [r["key"] for r in V.read_corpus_partition(
            private, "VALIDATION")]
        match = match_operational(audios, checkpoints, records, historical)
        print(f"Excel {Path(excel_path).name}: "
              f"{match['counts']['excel_records']} registros, "
              f"{match['counts']['audios_matched']}/{len(audios)} audios "
              "relacionados, "
              f"{match['counts']['checkpoints_matched']} checkpoints "
              "relacionados.")
        try:
            require_matches(match, Path(excel_path))
            break
        except L.DataError:
            if not interactive:
                raise
            print("Ese Excel no relaciona con el lote. Elija otro Excel.")
            excel_path = _select(
                "excel", "Seleccione OTRO Excel operativo del lote")
            if excel_path is None:
                raise

    engine = V.RealEngine(private, root)
    prepared = V.prepare_references(private, "VALIDATION", engine.annotator())
    inputs, references = prepared["inputs"], prepared["references"]
    if args.limite:
        inputs, references = inputs[:args.limite], references[:args.limite]
    stored_r76 = load_stored_predictions(private, "r76")
    predictions: dict[str, list[dict]] = {"r74": [], "r76": [], "r77": []}
    diagnostic_rows = []
    context_by_audio = {item["audio"].name.casefold():
                        operational_context(item["record"])
                        for item in match["matched"]}
    for index, (row, reference) in enumerate(zip(inputs, references), 1):
        operational = context_by_audio.get(
            _name_key(row["key"]), {})
        transcription = engine._transcription(
            "audio.wav", "", row["text"], duration_seconds=0, segments=[])
        start = time.perf_counter()
        r74_out = engine._run(transcription, operational, None)
        r74_s = time.perf_counter() - start
        start = time.perf_counter()
        r77_out = engine._run(transcription, operational, engine.detector)
        r77_s = time.perf_counter() - start
        for system, output, seconds in (("r74", r74_out, r74_s),
                                        ("r77", r77_out, r77_s)):
            projected = V.project_prediction(output, "r76")
            projected.update(key=row["key"], seconds=round(seconds, 4))
            predictions[system].append(projected)
        if row["key"] in stored_r76:
            predictions["r76"].append(stored_r76[row["key"]])
        diagnostic_rows.append(D.project_diagnostic_row(
            row["key"], reference, r74_out, r77_out, operational))
        if index % 100 == 0:
            print(f"  comparación VALIDATION: {index}/{len(inputs)}")
    if len(predictions["r76"]) != len(inputs):
        print("AVISO: no hay predicciones r76 guardadas para todas las "
              "entradas; la comparación triple usa solo las disponibles y "
              "no emula r76.")

    # Muestra humana ciega (140) desde el diagnóstico previo si existe.
    sample_path = (private / "evaluation" / "r77-diagnostico"
                   / "muestra_humana_estratificada.jsonl")
    sample = V._read_jsonl(sample_path) if sample_path.is_file() else \
        D.stratified_human_sample(diagnostic_rows)
    texts = {row["key"]: row["text"] for row in inputs}
    blind = write_blind_review(
        sample, texts,
        {system: {r["key"]: r for r in rows}
         for system, rows in predictions.items()},
        private / "evaluation" / "r77-diagnostico"
        / "revision_humana_ciega.xlsx",
        private / "evaluation" / "r77-diagnostico"
        / "clave_revision_humana.jsonl")
    print(f"Excel privado de revisión ciega: {blind['rows']} filas "
          "(sin predicciones; clave separada).")

    # Lote de audio real con tiempos por etapa.
    audio_result: dict = {"measured": False, "audios_found": len(audios),
                          "whisper_found": chosen is not None,
                          "target_500_in_8h_verified": False}
    if audios and chosen:
        asr_times, semantic_times, totals = [], [], []
        for audio in audios:
            operational = context_by_audio.get(audio.name.casefold(), {})
            start = time.perf_counter()
            from integral import WhisperRecognizer
            transcription, _ = WhisperRecognizer(chosen[1]).transcribe(audio)
            asr_s = time.perf_counter() - start
            start = time.perf_counter()
            engine._run(transcription, operational, engine.detector)
            semantic_s = time.perf_counter() - start
            asr_times.append(asr_s)
            semantic_times.append(semantic_s)
            totals.append(asr_s + semantic_s)
            print(f"  audio {len(totals)}/{len(audios)}: "
                  f"ASR {asr_s:.1f} s + semántica/normativa "
                  f"{semantic_s:.1f} s")
        audio_result = V.audio_extrapolation(totals, [])
        audio_result.update({
            "whisper_model": chosen[0],
            "median_asr_s": round(statistics.median(asr_times), 3),
            "median_semantic_normative_s": round(
                statistics.median(semantic_times), 3),
            "target_500_in_8h_verified": bool(
                audio_result.get("target_500_in_8h_met_at_median")
                and len(audios) >= V.TARGET_AUDIOS)})

    report = {
        "schema": "mrs-r77-prueba-operativa-1",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "branch": "muse/r77-integracion-efectiva",
        "training_repeated": False, "models_downloaded": False,
        "operative_program_modified": False,
        "rules_or_weights_changed": False, "installer_generated": False,
        "reserved_test_used_for_tuning": False,
        "diagnostic_reported": {
            "calls": 737, "revisar": 639,
            "falta_integracion_aprendizaje": 334,
            "interpretacion_diferente_calidad_identica": 363,
            "errores_propagacion_evidencias": 63,
            "excel_records_matched": 0, "whisper_found": False,
            "audios_found": 0},
        "excel": {"reader": reader_info.get("reader"),
                  "required_columns": reader_info.get("required_columns"),
                  "match_counts": match["counts"],
                  "historical_keys_assumed_equal_to_excel_ids": False},
        "whisper": {"models_found": sorted(models),
                    "configured": configured,
                    "selected": chosen[0] if chosen else None,
                    "downloaded": False},
        "trained_model_trace": model_trace(private),
        "comparison_r74_r76_r77": compare_triple(references, predictions)
        if all(predictions.values()) else {
            "calls_compared": 0,
            "note": "Faltan predicciones de un sistema; no se emula."},
        "review_causes_validation": review_causes(diagnostic_rows),
        "human_review_excel": blind,
        "audio_performance": audio_result,
        "operational_objective_met": False,
        "elapsed_s": round(time.perf_counter() - started, 3),
    }
    target = private / "informe_prueba_r77.json"
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                         encoding="utf-8")
    os.replace(temporary, target)
    print("\nPrueba operativa terminada. Informe anonimizado (compartible):")
    print(target)
    print("Comparta solo informe_prueba_r77.json. El Excel de revisión "
          "humana y su clave quedan en la carpeta privada.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except L.LauncherError as error:
        print(f"\nDETENIDO [{error.kind}, código {error.exit_code}]: {error}",
              file=sys.stderr)
        raise SystemExit(error.exit_code)
