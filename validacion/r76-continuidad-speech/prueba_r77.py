"""Prueba operativa r77: Excel real, Whisper local y comparación triple.

No repite el entrenamiento, no descarga modelos, no modifica el programa
operativo ni reglas/ponderaciones MRS y no disminuye REVISAR artificialmente.
El informe compartible es solo agregado anonimizado; el Excel de revisión
humana y su clave de correspondencia quedan en la carpeta privada.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.metadata
import json
import os
import platform
import queue
import re
import statistics
import sys
import tempfile
import threading
import time
import unicodedata
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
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


# Formatos que el programa operativo realmente admite para la relación
# Audios + Excel (RelationService.load_excel): libros .xlsx/.xlsm con una
# hoja de relación de columnas obligatorias abajo y, opcionalmente, una
# hoja de catálogo de estatus. El nombre de la pestaña NO es el formato:
# la hoja se reconoce por encabezados y contenido.
EXCEL_SUFFIXES = (".xlsx", ".xlsm")
RELATION_REQUIRED_COLUMNS = (
    "archivo_original", "gestor", "estatus_grabacion", "nombre_final")
RELATION_OPTIONAL_COLUMNS = (
    "id_llamada", "campana", "fecha", "supervisor", "numero_de_tarjeta",
    "fecha_asignacion", "corte", "vencimiento", "asignacion", "mora",
    "estatus_autorizado", "validacion_negociacion", "validacion_fila",
    "pago_minimo", "saldo_total")
CATALOG_HEADERS = {"estatus", "estatus_grabacion", "estatus_autorizado",
                   "estatus_autorizados"}
HEADER_SCAN_ROWS = 20


def normalize_header(value) -> str:
    """Igual que RelationService: sin acentos, minúsculas, separadores '_'."""
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"\s+", " ", text).strip().casefold()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def _open_workbook(excel: Path):
    if not Path(excel).is_file():
        raise L.MissingFileError(f"No existe el archivo Excel: {excel}")
    if Path(excel).suffix.lower() not in EXCEL_SUFFIXES:
        raise L.DataError(
            f"El Excel {Path(excel).name} no es un formato admitido por "
            "Speech Analytics: debe ser .xlsx o .xlsm.")
    try:
        from openpyxl import load_workbook
    except ImportError as error:
        raise L.DependencyError(
            "Falta openpyxl para leer el Excel operativo; use el venv "
            "r76 py312.") from error
    try:
        return load_workbook(excel, data_only=True, read_only=True)
    except Exception as error:
        raise L.DataError(
            f"No se pudo abrir el Excel {Path(excel).name} "
            f"({type(error).__name__}: {error}). Seleccione otro Excel "
            "operativo del lote.") from error


def inspect_excel_sheets(excel: Path, required=RELATION_REQUIRED_COLUMNS,
                         optional=RELATION_OPTIONAL_COLUMNS) -> list[dict]:
    """Puntúa cada hoja por encabezados y contenido, no por su nombre.

    Busca la fila de encabezados en las primeras filas (títulos previos
    admitidos), normaliza acentos/mayúsculas/espacios/guiones y verifica
    contenido tipo audio/gestor/estatus en las filas de datos.
    """
    book = _open_workbook(Path(excel))
    candidates = []
    try:
        for sheet in book.worksheets:
            rows = [tuple(row) for row in sheet.iter_rows(values_only=True)]
            best = None
            for header_index in range(min(HEADER_SCAN_ROWS, len(rows))):
                headers = [normalize_header(v) for v in rows[header_index]]
                present = [h for h in headers if h]
                if not present:
                    continue
                found_required = [c for c in required if c in headers]
                found_optional = [c for c in optional if c in headers]
                data_rows = [r for r in rows[header_index + 1:]
                             if any(v is not None and str(v).strip()
                                    for v in r)]
                content = 0.0
                if data_rows and "archivo_original" in headers:
                    col = headers.index("archivo_original")
                    sample = data_rows[:50]
                    audio_like = sum(
                        1 for r in sample
                        if col < len(r) and Path(
                            str(r[col] or "").replace("\\", "/")
                        ).suffix.lower() in V.AUDIO_SUFFIXES)
                    content += 3.0 * audio_like / len(sample)
                    for name in ("gestor", "estatus_grabacion"):
                        if name in headers:
                            c = headers.index(name)
                            content += sum(
                                1 for r in sample
                                if c < len(r) and str(r[c] or "").strip()
                            ) / len(sample)
                score = (10 * len(found_required) + 2 * len(found_optional)
                         + content)
                candidate = {
                    "sheet": sheet.title,
                    "header_row": header_index + 1,
                    "headers": headers,
                    "columns_detected": present,
                    "required_found": found_required,
                    "optional_found": found_optional,
                    "missing_columns": [c for c in required
                                        if c not in headers],
                    "data_rows": len(data_rows),
                    "score": round(score, 3),
                    "compatible": len(found_required) == len(required),
                    "is_catalog": bool(CATALOG_HEADERS.intersection(headers))
                    and len(found_required) < len(required),
                }
                if best is None or (len(found_required), score) > (
                        len(best["required_found"]), best["score"]):
                    best = candidate
            if best is None:
                best = {"sheet": sheet.title, "header_row": 1, "headers": [],
                        "columns_detected": [], "required_found": [],
                        "optional_found": [],
                        "missing_columns": list(required), "data_rows": 0,
                        "score": 0.0, "compatible": False,
                        "is_catalog": False}
            candidates.append(best)
    finally:
        book.close()
    return candidates


def _sheet_summary(candidate: dict) -> dict:
    return {key: candidate[key] for key in (
        "sheet", "header_row", "data_rows", "columns_detected",
        "missing_columns", "compatible", "score")}


def choose_excel_sheet(candidates: list[dict], requested: str | None = None,
                       interactive: bool = False, input_fn=input,
                       print_fn=print) -> dict:
    compatible = [c for c in candidates if c["compatible"]]
    if requested:
        for candidate in candidates:
            if candidate["sheet"].casefold() == requested.casefold():
                if not candidate["compatible"]:
                    raise L.DataError(
                        f"La hoja '{candidate['sheet']}' no es compatible: "
                        "faltan columnas obligatorias: "
                        + ", ".join(candidate["missing_columns"]) + ".")
                return {**candidate, "selection_mode": "solicitada"}
        raise L.DataError(
            f"El Excel no contiene la hoja '{requested}'. Hojas: "
            + ", ".join(c["sheet"] for c in candidates) + ".")
    if not compatible:
        detail = "; ".join(
            f"'{c['sheet']}' (faltan: "
            + (", ".join(c["missing_columns"]) or "ninguna") + ")"
            for c in candidates) or "sin hojas"
        raise L.DataError(
            "Ninguna hoja del Excel es compatible con la relación "
            "Audios + Excel de Speech Analytics. Columnas obligatorias: "
            + ", ".join(RELATION_REQUIRED_COLUMNS)
            + f". Revisión por hoja: {detail}. Seleccione otro Excel "
            "operativo del lote.")
    if len(compatible) == 1:
        return {**compatible[0], "selection_mode": "unica_compatible"}
    if interactive:
        print_fn("Hojas compatibles con la relación Audios + Excel:")
        for number, candidate in enumerate(compatible, 1):
            print_fn(f"  {number}. {candidate['sheet']} "
                     f"({candidate['data_rows']} filas, encabezados en la "
                     f"fila {candidate['header_row']}, columnas: "
                     + ", ".join(candidate["columns_detected"]) + ")")
        while True:
            answer = str(input_fn(
                "Seleccione la hoja por número o nombre: ")).strip()
            if answer.isdigit() and 1 <= int(answer) <= len(compatible):
                return {**compatible[int(answer) - 1],
                        "selection_mode": "manual"}
            for candidate in compatible:
                if candidate["sheet"].casefold() == answer.casefold():
                    return {**candidate, "selection_mode": "manual"}
            print_fn("Selección no válida; escriba el número o el nombre "
                     "exacto de una hoja de la lista.")
    ranked = sorted(
        compatible,
        key=lambda c: (-c["score"],
                       normalize_header(c["sheet"]) != "relacion_audios",
                       candidates.index(c)))
    return {**ranked[0],
            "selection_mode": "determinista_mayor_puntaje"}


def _prepare_for_relation_service(excel: Path, candidate: dict,
                                  candidates: list[dict]) -> Path | None:
    """Copia temporal normalizada solo si la hoja/fila difiere de la plantilla.

    RelationService exige la pestaña Relacion_Audios con encabezados en la
    primera fila; el Excel original de Daniela nunca se modifica. La hoja
    de catálogo de estatus, si existe, se conserva.
    """
    if candidate["sheet"] == "Relacion_Audios" \
            and candidate["header_row"] == 1:
        return None
    from openpyxl import Workbook, load_workbook
    source = load_workbook(excel, data_only=True, read_only=True)
    try:
        target = Workbook()
        sheet = target.active
        sheet.title = "Relacion_Audios"
        rows = list(source[candidate["sheet"]].iter_rows(values_only=True))
        for row in rows[candidate["header_row"] - 1:]:
            sheet.append(list(row))
        for other in candidates:
            if other["sheet"] == candidate["sheet"]:
                continue
            if normalize_header(other["sheet"]) == "catalogos" \
                    or other.get("is_catalog"):
                catalog = target.create_sheet("Catalogos")
                for row in source[other["sheet"]].iter_rows(values_only=True):
                    catalog.append(list(row))
                break
        handle = tempfile.NamedTemporaryFile(
            prefix="mrs-r77-excel-", suffix=".xlsx", delete=False)
        handle.close()
        target.save(handle.name)
        return Path(handle.name)
    finally:
        source.close()


def load_relation_records(excel: Path, root: Path,
                          service_factory=None, sheet: str | None = None,
                          interactive: bool = False, input_fn=input,
                          print_fn=print) -> dict:
    """Usa RelationService del programa operativo; nunca un lector paralelo.

    La hoja de relación se detecta por encabezados y contenido, con
    cualquier nombre de pestaña; RelationService sigue validando columnas,
    filas y estatus sobre la hoja elegida.
    """
    excel = Path(excel)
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
    required = tuple(getattr(service_factory, "REQUIRED_COLUMNS",
                             RELATION_REQUIRED_COLUMNS))
    optional = tuple(getattr(service_factory, "OPTIONAL_COLUMNS",
                             RELATION_OPTIONAL_COLUMNS)) + ("mora",)
    candidates = inspect_excel_sheets(excel, required, optional)
    chosen = choose_excel_sheet(candidates, requested=sheet,
                                interactive=interactive, input_fn=input_fn,
                                print_fn=print_fn)
    prepared = _prepare_for_relation_service(excel, chosen, candidates)
    service = service_factory()
    try:
        summary = service.load_excel(prepared or excel)
    except ValueError as error:
        raise L.DataError(
            f"El Excel {excel.name}, hoja '{chosen['sheet']}', no es "
            f"compatible: {error} Seleccione otro Excel operativo del "
            "lote.") from error
    finally:
        if prepared is not None:
            prepared.unlink(missing_ok=True)
    records = [record.to_dict() if hasattr(record, "to_dict") else dict(record)
               for record in service.records]
    return {"records": records, "summary": summary,
            "reader": "app.services.relation_service.RelationService",
            "required_columns": list(required),
            "selected_sheet": chosen["sheet"],
            "header_row": chosen["header_row"],
            "sheet_selection_mode": chosen["selection_mode"],
            "sheet_candidates": [_sheet_summary(c) for c in candidates],
            "excel_formats_recognized": list(EXCEL_SUFFIXES)}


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
    # A checkpoint may bridge an audio filename to a verified call ID even
    # when the Excel filename differs. Never infer an ID from a historical key.
    import sys
    product = operative_project(Path(__file__).resolve().parents[2])
    if str(product) not in sys.path:
        sys.path.insert(0, str(product))
    from app.services.verified_excel_relation import resolve_record, name_key
    checkpoint_matches = 0
    checkpoint_conflicts = 0
    bridged = 0
    for checkpoint in checkpoints:
        record, link = resolve_record(checkpoint, records)
        if record is None:
            if link['state'] in ('CONFLICT_OR_DUPLICATE_ID','AMBIGUOUS'):
                checkpoint_conflicts += 1
            continue
        checkpoint_matches += 1
        matched_record_ids.add(id(record))
        names = {name_key(checkpoint.get(f)) for f in
                 ('archivo_original','audio','file_name','nombre') if checkpoint.get(f)}
        for audio in audios:
            if (name_key(audio.name) in names
                    and audio.name in unmatched_audios
                    and link['via'] == 'explicit_call_id'):
                # Conflicting checkpoint bridges for the same audio stay
                # ambiguous rather than choosing whichever file was read first.
                alternatives = [resolve_record(c, records)[0] for c in checkpoints
                    if any(name_key(c.get(f)) == name_key(audio.name) for f in
                           ('archivo_original','audio','file_name','nombre') if c.get(f))]
                if any(c is None or c is not record for c in alternatives):
                    ambiguous.append(audio.name)
                    unmatched_audios.remove(audio.name)
                    continue
                matched.append({'audio':audio,'record':record,'via':'checkpoint_verified_id'})
                unmatched_audios.remove(audio.name)
                bridged += 1
    historical = historical_keys or []
    # Historical keys identify corpus rows, not audio filenames. Even an
    # accidental lexical match cannot establish provenance or an Excel link.
    historical_matched = 0
    return {
        "matched": matched,
        "counts": {
            "audios": len(audios), "checkpoints": len(checkpoints),
            "excel_records": len(records),
            "audios_matched": len(matched),
            "audios_unmatched": len(unmatched_audios),
            "audios_ambiguous": len(ambiguous),
            "checkpoints_matched": checkpoint_matches,
            "checkpoint_conflicts": checkpoint_conflicts,
            "audios_bridged_by_verified_id": bridged,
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
            f"El Excel {excel.name} no contiene registros válidos en la "
            "hoja de relación detectada. Seleccione el Excel operativo "
            "del lote.")



def load_excel_with_retry(initial: Path | None, audios: list[Path],
                          checkpoints: list[dict],
                          historical_keys: list[str], root: Path,
                          interactive: bool = False, selector=None,
                          service_factory=None, sheet: str | None = None,
                          input_fn=input, print_fn=print) -> dict:
    """Reintenta solo el Excel; audios y Whisper ya elegidos se conservan."""
    excel_path = initial
    attempts = 0
    while True:
        if excel_path is None and interactive and selector is not None:
            excel_path = selector(
                "excel", "Seleccione el Excel operativo del lote")
        if excel_path is None or not Path(excel_path).is_file():
            raise L.MissingFileError(
                "No se seleccionó el Excel operativo del lote. Ejecute de "
                "nuevo y elija el Excel de relación Audios + Excel.")
        attempts += 1
        try:
            loaded = load_relation_records(
                Path(excel_path), root, service_factory=service_factory,
                sheet=sheet, interactive=interactive, input_fn=input_fn,
                print_fn=print_fn)
            match = match_operational(
                audios, checkpoints, loaded["records"], historical_keys)
            print_fn(
                f"Excel {Path(excel_path).name} "
                f"(hoja '{loaded['selected_sheet']}'): "
                f"{match['counts']['excel_records']} registros, "
                f"{match['counts']['audios_matched']}/{len(audios)} audios "
                "relacionados, "
                f"{match['counts']['checkpoints_matched']} checkpoints "
                "relacionados.")
            require_matches(match, Path(excel_path))
            return {"excel_path": Path(excel_path), "loaded": loaded,
                    "match": match, "attempts": attempts}
        except (L.DataError, L.MissingFileError) as error:
            if not interactive or selector is None:
                raise
            print_fn(f"\nExcel no compatible: {error}")
            print_fn("Seleccione otro Excel; los audios y el modelo "
                     "Whisper ya elegidos se conservan.")
            excel_path = selector(
                "excel", "Seleccione OTRO Excel operativo del lote")
            if excel_path is None:
                raise L.MissingFileError(
                    "Selección de Excel cancelada. La ventana queda "
                    "abierta; vuelva a ejecutar PROBAR_R77.cmd cuando "
                    "tenga el Excel operativo del lote.") from error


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
# B2. Dependencias integrales, precarga Whisper, checkpoints y parciales
#
# Causa del error real: el venv r76 se creó con el conjunto de entrenamiento
# (onnxruntime/tokenizers/numpy/jsonschema/torch/onnx) y PROBAR_R77 importa
# además faster_whisper (vía integral.WhisperRecognizer ->
# app.conversation_core.acoustics) y openpyxl (lector Excel), que nunca se
# verificaron ni instalaron; el fallo aparecía ya dentro del lote y cada
# audio creaba un WhisperRecognizer nuevo, recargando el modelo.
# ---------------------------------------------------------------------------

# Inventario según código real que PROBAR_R77 importa/ejecuta:
#   faster_whisper + ctranslate2 + av + huggingface_hub + tokenizers
#   (acoustics.WhisperRecognizer), openpyxl (RelationService y Excel ciego),
#   onnxruntime/numpy/onnx/jsonschema/torch (Detector r76 y conjunto r76).
# Pines verificados con resolución completa pip --dry-run para
# win_amd64/Python 3.10-3.13 el 2026-12-16: faster-whisper 1.2.1 con
# ctranslate2 4.9.3 y av 15.1.0 (dentro del rango operativo av>=12,<16),
# compatibles con tokenizers 0.23.3, onnxruntime 1.32.0 y numpy 2.5.5.
PRUEBA_EXTRA_PINS = ("faster-whisper==1.2.1", "ctranslate2==4.9.3",
                     "av==15.1.0", "openpyxl==3.1.5")
PRUEBA_MODULES = (
    ("faster_whisper", "faster-whisper"), ("ctranslate2", "ctranslate2"),
    ("av", "av"), ("huggingface_hub", "huggingface-hub"),
    ("tokenizers", "tokenizers"), ("onnxruntime", "onnxruntime"),
    ("numpy", "numpy"), ("openpyxl", "openpyxl"),
    ("jsonschema", "jsonschema"), ("onnx", "onnx"), ("torch", "torch"),
)


def prueba_dependency_pins(version: tuple[int, int] | None = None) -> list[str]:
    """Conjunto r76 existente + extras de la prueba, sin duplicar pines."""
    version = version or sys.version_info[:2]
    pins: list[str] = []
    for pin in [*L.dependency_candidates(version)[0], *PRUEBA_EXTRA_PINS]:
        if pin.split("==")[0].casefold() not in {
                p.split("==")[0].casefold() for p in pins}:
            pins.append(pin)
    return pins


def check_prueba_dependencies(importer=None, version=None) -> dict:
    """Importa todo el inventario y reporta faltantes y versiones."""
    importer = importer or importlib.import_module
    missing, versions = [], {}
    for module, distribution in PRUEBA_MODULES:
        try:
            importer(module)
        except Exception as error:  # ausente o roto: se reporta igual
            missing.append({"module": module, "package": distribution,
                            "error": f"{type(error).__name__}: {error}"})
            continue
        try:
            versions[distribution] = importlib.metadata.version(distribution)
        except importlib.metadata.PackageNotFoundError:
            versions[distribution] = "desconocida"
    return {"ok": not missing, "missing": missing, "versions": versions,
            "pins": prueba_dependency_pins(version),
            "python": ".".join(map(str, (version or sys.version_info[:2]))),
            "executable": sys.executable}


def ensure_prueba_dependencies(interactive: bool = True, ask=input,
                               runner=None, checker=None) -> dict:
    """Verifica antes del lote; si falta algo ofrece instalar en el venv.

    Nunca instala a mitad del lote ni en el programa operativo: solo en el
    venv r76 activo, con resolución completa --dry-run previa del conjunto.
    """
    runner = runner or L.run_capture
    checker = checker or check_prueba_dependencies
    report = checker()
    if report["ok"]:
        print("Dependencias de la prueba verificadas: "
              + ", ".join(f"{k} {v}" for k, v in
                          sorted(report["versions"].items())))
        return {**report, "installed_now": False}
    names = ", ".join(m["package"] for m in report["missing"])
    print(f"Faltan dependencias para la prueba r77: {names}.")
    for item in report["missing"]:
        print(f"  - {item['module']} ({item['package']}): {item['error']}")
    if sys.prefix == getattr(sys, "base_prefix", sys.prefix):
        raise L.DependencyError(
            f"Faltan dependencias ({names}) y este Python no es el venv "
            "r76 independiente; no se instala en el Python del sistema ni "
            "en el programa operativo. Ejecute PROBAR_R77.cmd para usar "
            "mrs-r76-venv-py312.")
    if not interactive:
        raise L.DependencyError(
            f"Faltan dependencias en el venv r76: {names}. Conjunto "
            "compatible verificado: " + " ".join(report["pins"]))
    answer = ask(
        "¿Instalar el conjunto compatible verificado en el venv r76 "
        "independiente antes de procesar el lote? [S/N]: ").strip()
    if answer.casefold() not in ("s", "si", "sí", "y", "yes"):
        raise L.DependencyError(
            f"Instalación rechazada; faltan dependencias: {names}. "
            "No se procesó ningún audio.")
    pins = report["pins"]
    code, output = runner(
        [sys.executable, "-m", "pip", "install", "--dry-run",
         "--only-binary=:all:", *pins], timeout=900)
    if code != 0:
        raise L.DependencyError(
            "La resolución completa de dependencias no verificó para este "
            f"Python/Windows x64; no se instaló nada. Detalle: "
            f"{output[-500:]}")
    code, output = runner(
        [sys.executable, "-m", "pip", "install",
         "--only-binary=:all:", *pins], timeout=1800)
    if code != 0:
        raise L.DependencyError(
            f"La instalación en el venv r76 falló. Detalle: "
            f"{output[-500:]}")
    importlib.invalidate_caches()
    verified = checker()
    if not verified["ok"]:
        still = ", ".join(m["package"] for m in verified["missing"])
        raise L.DependencyError(
            f"Tras instalar siguen faltando dependencias: {still}. "
            "No se procesó ningún audio.")
    print("Dependencias instaladas y verificadas en el venv r76.")
    return {**verified, "installed_now": True,
            "missing_before_install": report["missing"]}


def preload_whisper(chosen: tuple[str, Path], recognizer_factory=None,
                    model_loader=None, cpu_threads: int | None = None,
                    num_workers: int = 1) -> dict:
    """Importa faster_whisper y carga el modelo local una sola vez.

    Devuelve el reconocedor listo para reutilizar en todo el lote. No
    descarga: exige los archivos locales completos antes de cargar.
    """
    name, path = chosen
    incomplete = [f for f in WHISPER_FILES
                  if not (path / f).is_file()
                  or (path / f).stat().st_size == 0]
    if incomplete:
        raise L.MissingFileError(
            f"Modelo Whisper {name} incompleto en {path}: faltan o están "
            f"vacíos {', '.join(incomplete)}. No se descarga ningún modelo; "
            "use el small/medium existente completo.")
    started = time.perf_counter()
    if recognizer_factory is None:
        from integral import WhisperRecognizer
        recognizer_factory = WhisperRecognizer
    if cpu_threads is None:
        cpu_threads = conservative_config(detect_resources(),
                                          name)["cpu_threads"]
    cpu_threads = max(1, int(cpu_threads))
    try:
        recognizer = recognizer_factory(path, threads=cpu_threads)
    except TypeError:
        recognizer = recognizer_factory(path)
    if getattr(recognizer, "_model", None) is None:
        if model_loader is None:
            try:
                from faster_whisper import WhisperModel
            except ImportError as error:
                raise L.DependencyError(
                    "Falta faster_whisper en el venv r76; la verificación "
                    "integral previa debió instalarlo. No se procesó "
                    f"ningún audio. Detalle: {error}") from error
            try:
                from app.services.offline_model_service import \
                    local_model_source
                source = local_model_source(str(path))
            except Exception:
                source = str(path)
            def model_loader(src, threads=cpu_threads,
                             workers=num_workers):
                return WhisperModel(
                    src, device="cpu", compute_type="int8",
                    cpu_threads=threads, num_workers=max(1, workers),
                    local_files_only=True)
            recognizer._model = model_loader(source)
        else:
            try:
                recognizer._model = model_loader(
                    str(path), cpu_threads, num_workers)
            except TypeError:
                recognizer._model = model_loader(str(path))
        if hasattr(recognizer, "loads"):
            recognizer.loads += 1
    load_s = time.perf_counter() - started
    print(f"Whisper {name} precargado una sola vez en {load_s:.1f} s "
          f"(cpu_threads={cpu_threads}, num_workers={num_workers}); "
          "la instancia se reutiliza en todo el lote.")
    return {"recognizer": recognizer, "model": name, "path": path,
            "load_s": round(load_s, 3), "cpu_threads": cpu_threads,
            "num_workers": num_workers,
            "loads": getattr(recognizer, "loads", 1)}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def batch_identity(audios: list[Path], excel_path: Path | None,
                   whisper: tuple[str, Path] | None,
                   config: dict | None = None,
                   engine: dict | None = None) -> dict:
    """Identidad del lote con hashes completos.

    Audios + Excel + archivos completos del modelo Whisper + modelo
    aprendido/motor/versiones (engine) + configuración completa. Cualquier
    cambio incompatible produce otra identidad y nunca mezcla checkpoints.
    """
    manifest = {
        "audios": [{"name": a.name, "size": a.stat().st_size,
                    "sha256": _sha256_file(a)} for a in audios],
        "excel_sha256": _sha256_file(excel_path)
        if excel_path and excel_path.is_file() else None,
        "whisper": {"name": whisper[0],
                    "files": {f: {"size": (whisper[1] / f).stat().st_size,
                                  "sha256": _sha256_file(whisper[1] / f)}
                              for f in WHISPER_FILES
                              if (whisper[1] / f).is_file()}}
        if whisper else None,
        "engine": engine or {},
        "config": config or {},
    }
    canonical = json.dumps(manifest, sort_keys=True, ensure_ascii=False)
    manifest["batch_id"] = hashlib.sha256(
        canonical.encode("utf-8")).hexdigest()
    return manifest


def _atomic_write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                         encoding="utf-8")
    os.replace(temporary, path)


def run_audio_batch(audios: list[Path], recognizer, process,
                    checkpoint_root: Path, identity: dict,
                    partial_report: Path, workers: int = 1,
                    transcription_cache: Path | None = None,
                    asr_identity: dict | None = None,
                    second_listen=None,
                    ram_monitor: RamMonitor | None = None) -> dict:
    """Lote concurrente reutilizando modelos, con recuperación completa.

    - Una instancia por trabajador, cargada antes y reutilizada; nunca se
      recarga por audio. Concurrencia acotada por la configuración segura.
    - Caché de transcripción separada de la evaluación: reanalizar no
      retranscribe; solo invalida si cambia audio/modelo/config ASR.
    - Checkpoint atómico por audio bajo la identidad completa del lote;
      parcial anonimizado atómico tras cada audio.
    - Segunda escucha focalizada con Medium si second_listen (reconocedor)
      está presente y el criterio estructural lo justifica; se registra.
    - r74/r76/r77 reciben la MISMA transcripción vía process(audio, payload).
    """
    batch_dir = checkpoint_root / identity["batch_id"][:16]
    manifest_path = batch_dir / "manifiesto_lote.json"
    if manifest_path.is_file():
        saved = json.loads(manifest_path.read_text(encoding="utf-8"))
        if saved.get("batch_id") != identity["batch_id"]:
            raise L.DataError(
                "La carpeta de checkpoints pertenece a otro lote; no se "
                "mezclan avances incompatibles.")
    else:
        _atomic_write_json(manifest_path, identity)
    recognizers = recognizer if isinstance(recognizer, (list, tuple)) \
        else [recognizer]
    workers = max(1, min(int(workers), len(recognizers), len(audios) or 1))
    pool: queue.Queue = queue.Queue()
    for item in recognizers:
        pool.put(item)
    monitor = ram_monitor or ResourceMonitor()
    monitor.start()
    results: list[dict] = []
    recovered = errors = 0
    interrupted = False
    lock = threading.Lock()
    wall_started = time.perf_counter()

    def save_partial() -> None:
        done = [r for r in results if r["status"] == "completed"]
        _atomic_write_json(partial_report, {
            "schema": "mrs-r77-prueba-parcial-2",
            "batch_id": identity["batch_id"][:16],
            "audios_total": len(audios), "completed": len(done),
            "errors": errors, "recovered_from_checkpoint": recovered,
            "interrupted": interrupted,
            "wall_time_s": round(time.perf_counter() - wall_started, 3),
            "total_processing_s": round(
                sum(r["total_s"] for r in done), 3),
            "audio_duration_total_s": round(sum(
                r["duration_s"] for r in done if r.get("duration_s")), 3)
            or None,
            "results": [{k: r[k] for k in
                         ("index", "status", "asr_s", "semantic_s",
                          "total_s", "duration_s", "recovered",
                          "transcription_from_cache") if k in r}
                        for r in results],
            "anonymized": True})

    def transcribe_cached(audio: Path, audio_sha: str, rec):
        """Devuelve (payload, acoustic, desde_caché, segundos_asr)."""
        cache_file = None
        if transcription_cache is not None and asr_identity:
            cache_file = (transcription_cache / asr_identity["asr_id"][:16]
                          / f"{audio_sha}.json")
            if cache_file.is_file():
                try:
                    cached = json.loads(
                        cache_file.read_text(encoding="utf-8"))
                except ValueError:
                    cached = {}
                if (cached.get("asr_id") == asr_identity["asr_id"]
                        and cached.get("audio_sha256") == audio_sha
                        and cached.get("payload") is not None):
                    return cached["payload"], cached.get("acoustic"), True, 0.0
        start = time.perf_counter()
        transcription, acoustic = rec.transcribe(audio)
        asr_s = time.perf_counter() - start
        payload = transcription_payload(transcription)
        if cache_file is not None:
            _atomic_write_json(cache_file, {
                "asr_id": asr_identity["asr_id"], "audio_sha256": audio_sha,
                "payload": payload,
                "acoustic": acoustic if isinstance(acoustic, dict) else None,
                "duration_s": transcription_duration(payload, acoustic)})
        return payload, acoustic, False, asr_s

    submitted_at = time.perf_counter()

    def work(index: int, audio: Path) -> dict:
        work_started = time.perf_counter()
        queue_wait_s = max(0.0, work_started - submitted_at)
        audio_sha = identity["audios"][index - 1]["sha256"]
        checkpoint = batch_dir / f"audio-{index:04d}.json"
        if checkpoint.is_file():
            try:
                saved = json.loads(checkpoint.read_text(encoding="utf-8"))
            except ValueError:
                saved = {}
            if (saved.get("batch_id") == identity["batch_id"]
                    and saved.get("status") == "completed"
                    and saved.get("audio_sha256") == audio_sha):
                return {**saved, "recovered": True}
        rec = pool.get()
        try:
            payload, acoustic, from_cache, small_asr_s = transcribe_cached(
                audio, audio_sha, rec)
            asr_s = small_asr_s
            start = time.perf_counter()
            summary = process(audio, payload) or {}
            semantic_s = time.perf_counter() - start
            semantic_first_s = semantic_s
            medium_asr_s = 0.0
            semantic_second_s = 0.0
            listen = {"used": False, "reasons": []}
            if second_listen is not None:
                reasons = second_listen_reasons(payload, summary)
                if reasons:
                    # Segunda escucha Medium focalizada por fragmentos;
                    # completa solo si la incertidumbre no se localiza.
                    # No pisa la caché Small.
                    duration_before = transcription_duration(payload,
                                                             acoustic)
                    medium_start = time.perf_counter()
                    payload, listen_record = transcribe_second_listen(
                        second_listen, audio, payload, duration_before)
                    medium_asr_s = time.perf_counter() - medium_start
                    start = time.perf_counter()
                    summary = process(audio, payload) or {}
                    semantic_second_s = time.perf_counter() - start
                    semantic_s += semantic_second_s
                    asr_s += medium_asr_s
                    listen = {"used": True, "reasons": reasons,
                              "medium_asr_s": round(medium_asr_s, 3),
                              **listen_record,
                              "same_transcription_for_systems": True}
            duration = transcription_duration(payload, acoustic)
            process_timing = (summary.get("timing_s") or {})
            entry = {"index": index, "status": "completed",
                     "batch_id": identity["batch_id"],
                     "audio_sha256": audio_sha, "audio_name": audio.name,
                     "asr_s": round(asr_s, 3),
                     "semantic_s": round(semantic_s, 3),
                     "timings_s": {
                         "queue_wait_s": round(queue_wait_s, 3),
                         "small_asr_s": round(small_asr_s, 3),
                         "medium_second_listen_s": round(medium_asr_s, 3),
                         "semantic_normative_first_s": round(
                             semantic_first_s, 3),
                         "semantic_normative_second_s": round(
                             semantic_second_s, 3),
                         "semantic_r74_s": process_timing.get("r74"),
                         "semantic_r77_s": process_timing.get("r77"),
                         "from_transcription_cache": from_cache},
                     "total_s": round(asr_s + semantic_s, 3),
                     "duration_s": round(duration, 3) if duration else None,
                     "real_time_factor": round(asr_s / duration, 4)
                     if duration else None,
                     "transcription_from_cache": from_cache,
                     "second_listen": listen,
                     "recovered": False, "summary": summary}
            io_start = time.perf_counter()
            _atomic_write_json(checkpoint, entry)
            entry["timings_s"]["checkpoint_io_s"] = round(
                time.perf_counter() - io_start, 3)
            entry["timings_s"]["work_wall_s"] = round(
                time.perf_counter() - work_started, 3)
            return entry
        finally:
            pool.put(rec)
            monitor.sample()

    pending = list(enumerate(audios, 1))
    if workers == 1:
        for index, audio in pending:
            try:
                entry = work(index, audio)
            except KeyboardInterrupt:
                interrupted = True
                print("\nInterrupción recibida: avance guardado en "
                      "checkpoints y parcial; reejecute PROBAR_R77.cmd "
                      "con el mismo lote para continuar sin reprocesar "
                      "los completados.")
                with lock:
                    save_partial()
                break
            except Exception as error:  # un audio no pierde el lote
                errors += 1
                entry = {"index": index, "status": "error",
                         "batch_id": identity["batch_id"],
                         "audio_sha256":
                             identity["audios"][index - 1]["sha256"],
                         "audio_name": audio.name,
                         "error": f"{type(error).__name__}: {error}",
                         "recovered": False}
                _atomic_write_json(
                    batch_dir / f"audio-{index:04d}.json", entry)
                print(f"  audio {index}/{len(audios)}: ERROR "
                      f"{entry['error']} (el lote continúa)")
            else:
                if entry.get("recovered"):
                    recovered += 1
                    print(f"  audio {index}/{len(audios)}: recuperado de "
                          "checkpoint, sin reprocesar")
                else:
                    print(f"  audio {index}/{len(audios)}: ASR "
                          f"{entry['asr_s']:.1f} s + semántica/normativa "
                          f"{entry['semantic_s']:.1f} s")
            results.append(entry)
            with lock:
                save_partial()
    else:
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {executor.submit(work, index, audio): (index, audio)
                       for index, audio in pending}
            try:
                for future in as_completed(futures):
                    index, audio = futures[future]
                    try:
                        entry = future.result()
                    except Exception as error:
                        errors += 1
                        entry = {"index": index, "status": "error",
                                 "batch_id": identity["batch_id"],
                                 "audio_sha256":
                                     identity["audios"][index - 1]["sha256"],
                                 "audio_name": audio.name,
                                 "error": f"{type(error).__name__}: {error}",
                                 "recovered": False}
                        _atomic_write_json(
                            batch_dir / f"audio-{index:04d}.json", entry)
                    else:
                        if entry.get("recovered"):
                            recovered += 1
                    results.append(entry)
                    results.sort(key=lambda r: r["index"])
                    with lock:
                        save_partial()
                    print(f"  audio {index}/{len(audios)}: "
                          f"{entry['status']}"
                          + (" (checkpoint)" if entry.get("recovered")
                             else ""))
            except KeyboardInterrupt:
                interrupted = True
                executor.shutdown(wait=False, cancel_futures=True)
                print("\nInterrupción recibida: avance guardado en "
                      "checkpoints y parcial; reejecute con el mismo lote "
                      "para continuar.")
                with lock:
                    save_partial()
    results.sort(key=lambda r: r["index"])
    done = [r for r in results if r["status"] == "completed"]
    resources_measured = monitor.stop()
    return {"results": results, "completed": len(done), "errors": errors,
            "recovered_from_checkpoint": recovered,
            "interrupted": interrupted, "batch_dir": batch_dir,
            "wall_time_s": round(time.perf_counter() - wall_started, 3),
            "workers": workers, "ram": resources_measured,
            "resources_measured": resources_measured,
            "totals": [r["total_s"] for r in done],
            "asr_times": [r["asr_s"] for r in done],
            "semantic_times": [r["semantic_s"] for r in done]}



# ---------------------------------------------------------------------------
# B3. Rendimiento adaptativo, recuperación completa y validación operativa
#
# Equipo objetivo: Intel Core Ultra 7, 32 GB RAM; objetivo 500 audios en
# ocho horas sin sacrificar calidad. Nada de esto declara rendimiento: el
# mecanismo mide en el equipo real y el informe separa medición de
# proyección. Sin cpu_threads fijo: hilos y trabajadores salen de los
# recursos detectados con presupuesto total y reserva para SO/operativo.
# ---------------------------------------------------------------------------

# Memoria estimada por instancia int8 cargada + búferes de transcripción.
WHISPER_RAM_GB = {"small": 1.2, "medium": 2.8, "personalizado": 2.8}
RAM_RESERVE_GB = 8.0       # SO + programa operativo + evaluación normativa
CPU_RESERVE_THREADS = 2    # SO + operativo + interfaz
SECOND_LISTEN_LOGPROB = -0.8
SECOND_LISTEN_NO_SPEECH = 0.6


def _total_ram_gb() -> float | None:
    try:
        import psutil
        return psutil.virtual_memory().total / 1024 ** 3
    except Exception:
        pass
    try:  # Windows sin psutil
        import ctypes

        class _MemoryStatus(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong),
                        ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        status = _MemoryStatus()
        status.dwLength = ctypes.sizeof(_MemoryStatus)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(  # type: ignore
                ctypes.byref(status)):
            return status.ullTotalPhys / 1024 ** 3
    except Exception:
        pass
    try:  # Linux
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) / 1024 ** 2
    except Exception:
        pass
    return None


def _physical_cores(logical: int) -> int:
    try:
        import psutil
        physical = psutil.cpu_count(logical=False)
        if physical:
            return int(physical)
    except Exception:
        pass
    return max(1, logical // 2) if logical > 4 else logical


def detect_resources(logical: int | None = None,
                     physical: int | None = None,
                     ram_gb: float | None = None) -> dict:
    """Recursos reales del equipo; parámetros inyectables para pruebas."""
    logical = int(logical or os.cpu_count() or 4)
    physical = int(physical or _physical_cores(logical))
    ram = ram_gb if ram_gb is not None else _total_ram_gb()
    return {"processor": platform.processor() or platform.machine(),
            "logical_cores": logical, "physical_cores": physical,
            "ram_total_gb": round(ram, 1) if ram else None,
            "cpu_reserve_threads": CPU_RESERVE_THREADS,
            "ram_reserve_gb": RAM_RESERVE_GB}


def _strategy_ram_gb(strategy: str, workers: int) -> float:
    if strategy == "hibrida":
        # Small por trabajador + un Medium compartido de segunda escucha.
        return workers * WHISPER_RAM_GB["small"] + WHISPER_RAM_GB["medium"]
    return workers * WHISPER_RAM_GB.get(strategy, WHISPER_RAM_GB["medium"])


def performance_candidates(resources: dict,
                           strategy: str = "small") -> list[dict]:
    """Configuraciones seguras: presupuesto de hilos y RAM con reserva."""
    logical = resources["logical_cores"]
    physical = resources["physical_cores"]
    ram = resources.get("ram_total_gb") or 16.0
    thread_budget = max(1, logical - CPU_RESERVE_THREADS)
    ram_budget = max(1.0, ram - RAM_RESERVE_GB)
    candidates = []
    for workers in (1, 2, 3, 4):
        threads = max(1, min(physical, thread_budget // workers))
        total_threads = workers * threads
        estimated_ram = _strategy_ram_gb(strategy, workers)
        if total_threads > thread_budget or estimated_ram > ram_budget:
            continue
        candidates.append({
            "strategy": strategy, "workers": workers,
            "cpu_threads": threads, "total_threads": total_threads,
            "thread_budget": thread_budget,
            "estimated_ram_gb": round(estimated_ram, 1),
            "ram_budget_gb": round(ram_budget, 1),
            "safe": True})
    if not candidates:  # equipo mínimo: una instancia, hilos acotados
        candidates.append({
            "strategy": strategy, "workers": 1,
            "cpu_threads": max(1, min(physical, thread_budget)),
            "total_threads": max(1, min(physical, thread_budget)),
            "thread_budget": thread_budget,
            "estimated_ram_gb": round(_strategy_ram_gb(strategy, 1), 1),
            "ram_budget_gb": round(ram_budget, 1), "safe": True})
    return candidates


def conservative_config(resources: dict, strategy: str = "small") -> dict:
    """Sin medición previa: 2 trabajadores si caben; si no, 1.

    Documentado y seguro para Ultra 7/32 GB; --comparar-rendimiento mide
    las candidatas en el equipo real y elige por factor de tiempo real.
    """
    candidates = performance_candidates(resources, strategy)
    for candidate in candidates:
        if candidate["workers"] == 2:
            return {**candidate, "selection": "conservadora_sin_medicion"}
    return {**candidates[0], "selection": "conservadora_sin_medicion"}


def validate_config(resources: dict, strategy: str, workers: int,
                    cpu_threads: int) -> dict:
    """Valida una configuración pedida contra los presupuestos seguros."""
    thread_budget = max(
        1, resources["logical_cores"] - CPU_RESERVE_THREADS)
    ram_budget = max(1.0, (resources.get("ram_total_gb") or 16.0)
                     - RAM_RESERVE_GB)
    estimated = _strategy_ram_gb(strategy, workers)
    if workers < 1 or cpu_threads < 1:
        raise L.DataError("Trabajadores e hilos deben ser >= 1.")
    if workers * cpu_threads > thread_budget:
        raise L.DataError(
            f"Configuración insegura: {workers} trabajadores x "
            f"{cpu_threads} hilos = {workers * cpu_threads} supera el "
            f"presupuesto de {thread_budget} hilos "
            f"({resources['logical_cores']} lógicos menos reserva "
            f"{CPU_RESERVE_THREADS}). Saturaría CPU y el programa "
            "operativo.")
    if estimated > ram_budget:
        raise L.DataError(
            f"Configuración insegura: RAM estimada {estimated:.1f} GB "
            f"supera el presupuesto {ram_budget:.1f} GB (total menos "
            f"reserva {RAM_RESERVE_GB:.0f} GB).")
    return {"strategy": strategy, "workers": workers,
            "cpu_threads": cpu_threads,
            "total_threads": workers * cpu_threads,
            "thread_budget": thread_budget,
            "estimated_ram_gb": round(estimated, 1),
            "ram_budget_gb": round(ram_budget, 1), "safe": True,
            "selection": "solicitada_validada"}


def process_rss_mib() -> float | None:
    try:
        import psutil
        return round(psutil.Process().memory_info().rss / 1024 ** 2, 1)
    except Exception:
        return V.peak_memory_mib()


def system_ram_mib() -> tuple[float, float] | None:
    """(usada, total) MiB del sistema, medido; None si no se puede."""
    try:
        import psutil
        memory = psutil.virtual_memory()
        return (round(memory.used / 1024 ** 2, 1),
                round(memory.total / 1024 ** 2, 1))
    except Exception:
        pass
    try:  # Windows sin psutil
        import ctypes

        class _MemoryStatus(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong),
                        ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        status = _MemoryStatus()
        status.dwLength = ctypes.sizeof(_MemoryStatus)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(  # type: ignore
                ctypes.byref(status)):
            total = status.ullTotalPhys / 1024 ** 2
            return (round(total - status.ullAvailPhys / 1024 ** 2, 1),
                    round(total, 1))
    except Exception:
        pass
    try:  # Linux
        info = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, _, rest = line.partition(":")
            info[key] = int(rest.split()[0]) / 1024
        return (round(info["MemTotal"] - info["MemAvailable"], 1),
                round(info["MemTotal"], 1))
    except Exception:
        return None


def _cpu_times() -> tuple[float, float] | None:
    """(ocupado, total) segundos CPU del sistema para calcular %."""
    try:
        import psutil
        times = psutil.cpu_times()
        total = sum(times)
        return (total - times.idle, total)
    except Exception:
        pass
    try:  # Linux /proc/stat
        fields = [float(x) for x in
                  Path("/proc/stat").read_text().splitlines()[0].split()[1:]]
        return (sum(fields) - fields[3] - fields[4], sum(fields))
    except Exception:
        pass
    try:  # Windows GetSystemTimes (unidades de 100 ns)
        import ctypes

        class _FileTime(ctypes.Structure):
            _fields_ = [("low", ctypes.c_ulong), ("high", ctypes.c_ulong)]

        idle, kernel, user = _FileTime(), _FileTime(), _FileTime()
        if ctypes.windll.kernel32.GetSystemTimes(  # type: ignore
                ctypes.byref(idle), ctypes.byref(kernel),
                ctypes.byref(user)):
            def value(item):
                return (item.high << 32) | item.low
            total = value(kernel) + value(user)
            return ((total - value(idle)) / 1e7, total / 1e7)
    except Exception:
        pass
    return None


def _process_cpu_s() -> float | None:
    try:
        import psutil
        times = psutil.Process().cpu_times()
        return times.user + times.system
    except Exception:
        try:
            return time.process_time()
        except Exception:
            return None


class ResourceMonitor:
    """RAM y CPU reales (proceso y sistema) muestreados en segundo plano.

    Nada estimado se presenta como medición: si una fuente no está
    disponible, su campo queda null y measured=False para esa fuente.
    sampler inyectable para pruebas: devuelve dict parcial o float RSS.
    """

    def __init__(self, sampler=None, interval_s: float = 0.5):
        self.sampler = sampler
        self.interval_s = interval_s
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.rss: list[float] = []
        self.system_ram: list[float] = []
        self.system_ram_total: float | None = None
        self.cpu_system_pct: list[float] = []
        self.cpu_process_pct: list[float] = []
        self._last_cpu = None
        self._last_process = None
        self._last_wall = None

    def sample(self):
        now = time.perf_counter()
        if self.sampler is not None:
            value = self.sampler()
            data = value if isinstance(value, dict) else {"rss_mib": value}
        else:
            data = {"rss_mib": process_rss_mib()}
            system = system_ram_mib()
            if system:
                data["system_ram_used_mib"], data["system_ram_total_mib"] = \
                    system
            cpu = _cpu_times()
            process = _process_cpu_s()
            if cpu and self._last_cpu and now > self._last_wall:
                busy = cpu[0] - self._last_cpu[0]
                total = cpu[1] - self._last_cpu[1]
                if total > 0:
                    data["cpu_system_pct"] = round(
                        max(0.0, min(100.0, busy / total * 100)), 1)
                if process is not None and self._last_process is not None:
                    # % de un núcleo; puede superar 100 con varios hilos.
                    data["cpu_process_pct_one_core"] = round(
                        max(0.0, (process - self._last_process)
                            / (now - self._last_wall) * 100), 1)
            self._last_cpu, self._last_process = cpu, process
        self._last_wall = now
        with self._lock:
            if data.get("rss_mib"):
                self.rss.append(float(data["rss_mib"]))
            if data.get("system_ram_used_mib"):
                self.system_ram.append(float(data["system_ram_used_mib"]))
                self.system_ram_total = data.get("system_ram_total_mib")
            if data.get("cpu_system_pct") is not None:
                self.cpu_system_pct.append(float(data["cpu_system_pct"]))
            if data.get("cpu_process_pct_one_core") is not None:
                self.cpu_process_pct.append(
                    float(data["cpu_process_pct_one_core"]))
        return data.get("rss_mib")

    def start(self):
        self.sample()
        if self._thread is None:
            def loop():
                while not self._stop.wait(self.interval_s):
                    self.sample()
            self._thread = threading.Thread(target=loop, daemon=True)
            self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None
        self.sample()
        return self.summary()

    @staticmethod
    def _stats(values):
        if not values:
            return None, None
        return round(max(values), 1), round(statistics.fmean(values), 1)

    def summary(self) -> dict:
        rss_peak, rss_mean = self._stats(self.rss)
        sys_peak, sys_mean = self._stats(self.system_ram)
        cpu_sys_peak, cpu_sys_mean = self._stats(self.cpu_system_pct)
        cpu_proc_peak, cpu_proc_mean = self._stats(self.cpu_process_pct)
        logical = os.cpu_count() or 1
        return {
            "ram_measured": bool(self.rss),
            "ram_peak_mib": rss_peak, "ram_mean_mib": rss_mean,
            "ram_samples": len(self.rss),
            "ram_process_peak_mib": rss_peak,
            "ram_process_mean_mib": rss_mean,
            "ram_system_measured": bool(self.system_ram),
            "ram_system_used_peak_mib": sys_peak,
            "ram_system_used_mean_mib": sys_mean,
            "ram_system_total_mib": self.system_ram_total,
            "cpu_measured": bool(self.cpu_system_pct
                                 or self.cpu_process_pct),
            "cpu_system_peak_pct": cpu_sys_peak,
            "cpu_system_mean_pct": cpu_sys_mean,
            "cpu_process_peak_pct_one_core": cpu_proc_peak,
            "cpu_process_mean_pct_one_core": cpu_proc_mean,
            "cpu_process_mean_pct_of_machine": (
                round(cpu_proc_mean / logical, 1)
                if cpu_proc_mean is not None else None),
            "logical_cores": logical,
            "resource_samples": max(len(self.rss), len(self.system_ram),
                                    len(self.cpu_system_pct)),
            "resource_measurement": (
                "muestreo real proceso+sistema durante la corrida; "
                "null = fuente no disponible, nunca estimación"),
        }


# Compatibilidad con el nombre anterior.
RamMonitor = ResourceMonitor


def transcription_payload(transcription) -> dict:
    """Serializa la transcripción para la caché ASR privada."""
    if isinstance(transcription, dict):
        return transcription
    payload = {}
    for field in ("text", "duration_seconds", "duration", "language"):
        value = getattr(transcription, field, None)
        if value is not None:
            payload[field] = value
    segments = getattr(transcription, "segments", None)
    if segments:
        payload["segments"] = [
            {field: getattr(segment, field, None)
             for field in ("start", "end", "text", "avg_logprob",
                           "no_speech_prob", "speaker", "role")
             if getattr(segment, field, None) is not None}
            if not isinstance(segment, dict) else segment
            for segment in segments]
    if not payload:
        payload = {"text": str(transcription)}
    return payload


def transcription_duration(payload: dict, acoustic=None) -> float | None:
    for source in (payload or {}, acoustic or {}):
        if isinstance(source, dict):
            for field in ("duration_seconds", "duration", "audio_duration_s"):
                value = source.get(field)
                if value:
                    return float(value)
            segments = source.get("segments") or []
            ends = [float(s["end"]) for s in segments
                    if isinstance(s, dict) and s.get("end")]
            if ends:
                return max(ends)
    return None


def asr_cache_identity(whisper: tuple[str, Path] | None,
                       config: dict | None = None) -> dict:
    """Identidad SOLO de transcripción: audio + modelo Whisper + ASR.

    Cambiar la evaluación normativa no invalida la caché; cambiar audio,
    modelo o configuración ASR sí.
    """
    manifest = {
        "whisper": {"name": whisper[0],
                    "files": {f: _sha256_file(whisper[1] / f)
                              for f in WHISPER_FILES
                              if (whisper[1] / f).is_file()}}
        if whisper else None,
        "asr_config": config or {},
    }
    manifest["asr_id"] = hashlib.sha256(json.dumps(
        manifest, sort_keys=True).encode("utf-8")).hexdigest()
    return manifest


def engine_identity(private: Path, root: Path,
                    config: dict | None = None) -> dict:
    """Hashes completos del modelo aprendido, motor y versiones."""
    trained = {}
    for relative in ("models/incremental/real01/estado.npz",
                     "models/incremental/real01/hechos.int8.onnx",
                     "models/incremental/real01/registro.json"):
        path = private / relative
        if path.is_file():
            trained[relative] = _sha256_file(path)
    code = {}
    here = Path(__file__).resolve().parent
    for name in ("prueba_r77.py", "validar.py", "diagnostico.py"):
        if (here / name).is_file():
            code[name] = _sha256_file(here / name)
    try:
        for name in ("integral.py", "integracion_calidad.py"):
            path = L.incremental_dir(root) / name
            if path.is_file():
                code[name] = _sha256_file(path)
    except Exception:
        pass
    # Gate/adapters live in the product, not only in incremental scripts.
    # Their changes invalidate saved verdicts while preserving ASR cache IDs.
    product = operative_project(root)
    for path in sorted((product / "app").rglob("*.py")):
        if path.is_file():
            code[path.relative_to(product).as_posix()] = _sha256_file(path)
    versions = {}
    for distribution in ("faster-whisper", "ctranslate2", "onnxruntime",
                         "numpy", "openpyxl", "tokenizers"):
        try:
            versions[distribution] = importlib.metadata.version(distribution)
        except Exception:
            versions[distribution] = None
    manifest = {"trained_model_sha256": trained, "engine_code_sha256": code,
                "versions": versions, "python": sys.version.split()[0],
                "config": config or {}}
    manifest["engine_id"] = hashlib.sha256(json.dumps(
        manifest, sort_keys=True).encode("utf-8")).hexdigest()
    return manifest


def second_listen_reasons(payload: dict, summary: dict | None) -> list[str]:
    """Criterio estructural de segunda escucha focalizada con Medium.

    Incertidumbre ASR (segmentos con baja confianza) o impacto normativo
    (REVISAR/FALLA_GRAVE o convenio dudoso en la primera escucha). No es
    una regla MRS ni memoriza casos: solo decide re-escuchar con Medium.
    """
    reasons = []
    segments = (payload or {}).get("segments") or []
    weak = [s for s in segments if isinstance(s, dict) and (
        (s.get("avg_logprob") is not None
         and float(s["avg_logprob"]) < SECOND_LISTEN_LOGPROB)
        or (s.get("no_speech_prob") is not None
            and float(s["no_speech_prob"]) > SECOND_LISTEN_NO_SPEECH))]
    if weak:
        reasons.append(f"segmentos_baja_confianza:{len(weak)}")
    summary = summary or {}
    r77 = summary.get("r77") or summary
    quality = r77.get("quality")
    if quality in ("REVISAR", "FALLA_GRAVE"):
        reasons.append(f"impacto_normativo:{quality}")
    if r77.get("firm") is None and r77.get("intent") in (
            "COMPROMISO", "RECADO", "NORECADO"):
        reasons.append(f"convenio_o_recado_sin_confirmar:{r77.get('intent')}")
    return reasons


SECOND_LISTEN_CONTEXT_S = 5.0
SECOND_LISTEN_MAX_FRAGMENT_FRACTION = 0.6


def second_listen_windows(payload: dict, duration: float | None,
                          context_s: float = SECOND_LISTEN_CONTEXT_S) -> dict:
    """Ventanas focalizadas de segunda escucha desde segmentos débiles.

    Solo los fragmentos inciertos (con contexto acotado) se re-escuchan
    con Medium; escucha completa únicamente si no hay timestamps para
    localizar la incertidumbre o los fragmentos cubren casi todo el
    audio, y queda registrado el motivo.
    """
    segments = [seg for seg in (payload or {}).get("segments") or []
                if isinstance(seg, dict)]
    weak = [seg for seg in segments if (
        (seg.get("avg_logprob") is not None
         and float(seg["avg_logprob"]) < SECOND_LISTEN_LOGPROB)
        or (seg.get("no_speech_prob") is not None
            and float(seg["no_speech_prob"]) > SECOND_LISTEN_NO_SPEECH))]
    if not weak:
        return {"mode": "impacto_normativo_sin_fragmento_localizable",
                "windows": [], "fragment_s": 0.0,
                "reason": ("la incertidumbre es normativa y ningún "
                           "segmento débil la localiza")}
    if any(seg.get("start") is None or seg.get("end") is None
           for seg in weak):
        return {"mode": "completa", "windows": [], "fragment_s": None,
                "reason": "segmentos débiles sin timestamps"}
    windows = []
    for seg in weak:
        start = max(0.0, float(seg["start"]) - context_s)
        end = float(seg["end"]) + context_s
        if duration:
            end = min(float(duration), end)
        windows.append([start, end])
    windows.sort()
    merged: list[list[float]] = []
    for start, end in windows:
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    fragment_s = sum(end - start for start, end in merged)
    if duration and fragment_s > SECOND_LISTEN_MAX_FRAGMENT_FRACTION * duration:
        return {"mode": "completa",
                "windows": [[round(a, 3), round(b, 3)] for a, b in merged],
                "fragment_s": round(fragment_s, 3),
                "reason": ("los fragmentos cubren "
                           f"{fragment_s / duration:.0%} del audio; "
                           "escucha completa registrada")}
    return {"mode": "fragmentos",
            "windows": [[round(a, 3), round(b, 3)] for a, b in merged],
            "fragment_s": round(fragment_s, 3),
            "reason": "solo fragmentos inciertos con contexto acotado"}


def merge_fragment_payload(payload: dict, fragment_payloads: list[dict],
                           windows: list[list[float]]) -> dict:
    """Sustituye segmentos en ventanas por la relectura Medium.

    Conserva el resto de la transcripción Small y la trazabilidad de
    qué ventana vino de Medium; el texto se reconstruye en orden.
    """
    kept = []
    for seg in (payload or {}).get("segments") or []:
        if not isinstance(seg, dict):
            continue
        start, end = seg.get("start"), seg.get("end")
        # Solo se sustituye el segmento mayoritariamente dentro de la
        # ventana; los vecinos parcialmente solapados por el contexto
        # se conservan para no perder conversación.
        inside = False
        if start is not None and end is not None and float(end) > float(start):
            overlap = max(
                (min(float(end), w_end) - max(float(start), w_start)
                 for w_start, w_end in windows), default=0)
            inside = overlap > 0.5 * (float(end) - float(start))
        if not inside:
            kept.append({**seg, "source": seg.get("source", "small")})
    for window, fragment in zip(windows, fragment_payloads):
        for seg in (fragment or {}).get("segments") or []:
            if isinstance(seg, dict):
                kept.append({**seg, "source": "medium_fragmento",
                             "window": window})
        if not (fragment or {}).get("segments") and \
                (fragment or {}).get("text"):
            kept.append({"start": window[0], "end": window[1],
                         "text": fragment["text"],
                         "source": "medium_fragmento", "window": window})
    kept.sort(key=lambda seg: float(seg.get("start") or 0))
    merged = dict(payload or {})
    merged["segments"] = kept
    merged["text"] = " ".join(
        str(seg.get("text", "")).strip() for seg in kept
        if str(seg.get("text", "")).strip())
    merged["second_listen_merge"] = {
        "windows": windows, "segments_total": len(kept),
        "segments_medium": sum(1 for seg in kept
                               if seg.get("source") == "medium_fragmento")}
    return merged


def _decode_fragment_samples(audio: Path, start: float, end: float):
    """Decodifica [start,end) a float32 16 kHz mono con av (dependencia
    ya verificada de faster-whisper). None si no se puede."""
    try:
        import av
        import numpy as np
    except Exception:
        return None
    try:
        container = av.open(str(audio))
        stream = container.streams.audio[0]
        resampler = av.AudioResampler(format="s16", layout="mono",
                                      rate=16000)
        chunks = []
        container.seek(int(start * av.time_base), stream=stream)
        for frame in container.decode(stream):
            if frame.time is not None and frame.time > end:
                break
            for resampled in resampler.resample(frame):
                array = resampled.to_ndarray().reshape(-1)
                chunks.append(array)
        container.close()
        if not chunks:
            return None
        samples = np.concatenate(chunks).astype("float32") / 32768.0
        # Recorte exacto a la ventana tras el seek aproximado.
        expected = int((end - start) * 16000)
        return samples[:expected] if expected else samples
    except Exception:
        return None


def transcribe_second_listen(recognizer, audio: Path, payload: dict,
                             duration: float | None) -> tuple[dict, dict]:
    """Segunda escucha Medium focalizada; completa solo si no localiza.

    Devuelve (payload_resultante, registro). El registro declara modo,
    ventanas, segundos escuchados vs duración y motivo de completa.
    """
    plan = second_listen_windows(payload, duration)
    record = {"mode": plan["mode"], "windows": plan["windows"],
              "fragment_s": plan["fragment_s"], "reason": plan["reason"],
              "audio_duration_s": duration}
    if plan["mode"] == "fragmentos":
        fragments = []
        for start, end in plan["windows"]:
            fragment = None
            if hasattr(recognizer, "transcribe_fragment"):
                transcription, _ = recognizer.transcribe_fragment(
                    audio, start, end)
                fragment = transcription_payload(transcription)
            elif getattr(recognizer, "_model", None) is not None:
                samples = _decode_fragment_samples(audio, start, end)
                if samples is not None and len(samples):
                    segments, _info = recognizer._model.transcribe(samples)
                    fragment = {"segments": [
                        {"start": round(start + seg.start, 3),
                         "end": round(start + seg.end, 3),
                         "text": seg.text,
                         "avg_logprob": seg.avg_logprob,
                         "no_speech_prob": seg.no_speech_prob}
                        for seg in segments]}
                    fragment["text"] = " ".join(
                        seg["text"].strip() for seg in fragment["segments"])
            if fragment is None:
                record.update(mode="completa",
                              reason=("fragmento no decodificable con las "
                                      "dependencias disponibles; escucha "
                                      "completa registrada"))
                break
            fragments.append(fragment)
        else:
            record["listened_s"] = plan["fragment_s"]
            return merge_fragment_payload(payload, fragments,
                                          plan["windows"]), record
    transcription, _acoustic = recognizer.transcribe(audio)
    record["listened_s"] = duration
    return transcription_payload(transcription), record


def operational_counts(summary: dict) -> dict:
    """Conteos operativos reales desde el resumen pareado con referencia."""
    categories = summary.get("categories", {})
    derived = summary.get("derived", {})

    def cell(category, field):
        return categories.get(category, {}).get(field)

    return {
        "convenios_correctos": cell("convenios", "tp"),
        "convenios_omitidos": derived.get("convenios_omitidos"),
        "compromisos_falsos": derived.get("compromisos_falsos"),
        "negativas_correctas": cell("negativas", "tp"),
        "negativas_omitidas": derived.get("negativas_omitidas"),
        "recados_aceptados_correctos": cell("recados_aceptados", "tp"),
        "recados_aceptados_omitidos": derived.get(
            "recados_aceptados_omitidos"),
        "recados_rechazados_correctos": cell("recados_rechazados", "tp"),
        "fallas_graves": cell("fallas_graves", "tp"),
        "fallas_graves_omitidas": derived.get("fallas_graves_omitidas"),
        "falsos_aprobados": derived.get("falsos_aprobados"),
        "revisar": summary.get("quality_distribution", {}).get("REVISAR", 0),
        "revisar_innecesarios": derived.get("revisar_innecesarios"),
        "calidad_distribucion": summary.get("quality_distribution", {}),
    }


def summarize_audio_results(results: list[dict],
                            matched_names: set[str]) -> dict:
    """Calidad/dictaminación del lote, separando relación con Excel.

    Sin referencia adjudicada por audio, falsos aprobados y omisiones se
    reportan como no adjudicados (null), nunca inventados.
    """
    groups: dict[str, list[dict]] = {"excel_relacionados": [],
                                     "sin_relacion_excel": []}
    for result in results:
        if result.get("status") != "completed":
            continue
        key = ("excel_relacionados"
               if str(result.get("audio_name", "")).casefold()
               in matched_names else "sin_relacion_excel")
        groups[key].append(result)

    def describe(rows: list[dict]) -> dict:
        summaries = [(r.get("summary") or {}).get("r77")
                     or (r.get("summary") or {}) for r in rows]
        qualities = Counter(s.get("quality") for s in summaries)
        intents = Counter(s.get("intent") for s in summaries)
        return {
            "audios": len(rows),
            "calidad_distribucion": dict(sorted(
                qualities.items(), key=lambda kv: str(kv[0]))),
            "dictaminacion_revisar": qualities.get("REVISAR", 0),
            "fallas_graves": qualities.get("FALLA_GRAVE", 0),
            "aprobados": sum(v for k, v in qualities.items()
                             if str(k).startswith("APROBADO")),
            "convenios_detectados": sum(
                1 for s in summaries if s.get("firm")),
            "negativas_detectadas": intents.get("RECHAZO", 0),
            "recados_aceptados": intents.get("RECADO", 0),
            "recados_rechazados": intents.get("NORECADO", 0),
            "falsos_aprobados": None,
            "convenios_omitidos": None,
            "referencia_adjudicada_por_audio": False,
            "nota": ("Falsos aprobados y omisiones exigen referencia "
                     "humana por audio; sin ella quedan no adjudicados."),
        }

    return {name: describe(rows) for name, rows in groups.items()}


def stage_breakdown(results: list[dict], wall_s: float,
                    workers: int = 1, load_s: float = 0.0,
                    extra_stages_s: dict | None = None) -> dict:
    """Desglose exacto por etapa que reconcilia con el tiempo de pared.

    Las sumas por etapa son tiempo de trabajo (suma entre trabajadores);
    pared es reloj. concurrencia_factor = trabajo/pared muestra el
    paralelismo real; unexplained separa lo no atribuido en vez de
    esconderlo en otra etapa.
    """
    done = [r for r in results if r["status"] == "completed"]

    def stage(name):
        return round(sum((r.get("timings_s") or {}).get(name) or 0
                         for r in done), 3)

    breakdown = {
        "model_load_s": round(load_s, 3),
        "small_asr_s": stage("small_asr_s"),
        "medium_second_listen_s": stage("medium_second_listen_s"),
        "semantic_normative_s": round(
            sum(r["semantic_s"] for r in done), 3),
        "semantic_normative_first_s": stage(
            "semantic_normative_first_s"),
        "semantic_normative_second_s": stage(
            "semantic_normative_second_s"),
        "semantic_r74_s": stage("semantic_r74_s"),
        "semantic_r77_s": stage("semantic_r77_s"),
        "checkpoint_io_s": stage("checkpoint_io_s"),
        "queue_wait_sum_s": stage("queue_wait_s"),
        "second_listen_activations": sum(
            1 for r in done if (r.get("second_listen") or {}).get("used")),
        "second_listen_fragment_mode": sum(
            1 for r in done
            if (r.get("second_listen") or {}).get("mode") == "fragmentos"),
        "second_listen_full_mode": sum(
            1 for r in done
            if (r.get("second_listen") or {}).get("mode") == "completa"),
        "second_listen_listened_s": round(sum(
            (r.get("second_listen") or {}).get("listened_s") or 0
            for r in done), 3),
    }
    for name, seconds in (extra_stages_s or {}).items():
        breakdown[name] = round(float(seconds), 3)
    work_s = round(breakdown["small_asr_s"]
                   + breakdown["medium_second_listen_s"]
                   + breakdown["semantic_normative_s"]
                   + breakdown["checkpoint_io_s"], 3)
    breakdown.update({
        "work_sum_s": work_s,
        "wall_time_s": round(wall_s, 3),
        "workers": workers,
        "concurrency_factor_work_over_wall": (
            round(work_s / wall_s, 3) if wall_s else None),
        "unexplained_wall_s": round(
            wall_s - (work_s / max(1, workers)), 3),
        "note": ("sumas por etapa = trabajo entre trabajadores; "
                 "pared = reloj del lote; carga de modelos, histórico "
                 "e identidad se reportan aparte y no están en la pared "
                 "del lote salvo que se sumen en total_run_wall_s"),
    })
    return breakdown


def performance_report(batch: dict, wall_s: float,
                       load_s: float = 0.0,
                       extra_stages_s: dict | None = None) -> dict:
    """Objetivo 500/8 h desde el tiempo TOTAL real, no solo la mediana."""
    done = [r for r in batch["results"] if r["status"] == "completed"]
    durations = [r["duration_s"] for r in done if r.get("duration_s")]
    asr_total = sum(r["asr_s"] for r in done)
    semantic_total = sum(r["semantic_s"] for r in done)
    total_processing = sum(r["total_s"] for r in done)
    projected = (wall_s / len(done) * V.TARGET_AUDIOS
                 if done else None)
    return {
        "measured": bool(done),
        "audios_completed": len(done),
        "wall_time_s": round(wall_s, 3),
        "model_load_s": round(load_s, 3),
        "total_processing_s": round(total_processing, 3),
        "asr_total_s": round(asr_total, 3),
        "semantic_normative_total_s": round(semantic_total, 3),
        "audio_duration_total_s": round(sum(durations), 3)
        if durations else None,
        "real_time_factor_asr": round(asr_total / sum(durations), 4)
        if durations else None,
        "real_time_factor_total": round(wall_s / sum(durations), 4)
        if durations else None,
        "throughput_audios_per_hour": round(len(done) / wall_s * 3600, 2)
        if done and wall_s else None,
        "median_total_s_per_audio": round(statistics.median(
            [r["total_s"] for r in done]), 3) if done else None,
        "mean_total_s_per_audio": round(
            total_processing / len(done), 3) if done else None,
        "budget_s_per_audio": V.TARGET_HOURS * 3600 / V.TARGET_AUDIOS,
        "projected_hours_for_500_from_total_wall_time": round(
            projected / 3600, 3) if projected else None,
        "projection_basis": ("pared real del lote / audios completados "
                             "x 500; incluye ASR, segundas escuchas, "
                             "semántica/normativa, checkpoints y "
                             "concurrencia; la precarga se suma aparte "
                             "en projected_hours_including_load"),
        "projected_hours_including_load": round(
            (projected + load_s) / 3600, 3) if projected else None,
        "target_500_in_8h_projected": bool(
            projected and projected <= V.TARGET_HOURS * 3600),
        "target_500_in_8h_verified": bool(
            len(done) >= V.TARGET_AUDIOS
            and wall_s <= V.TARGET_HOURS * 3600),
        "second_listen_activations": sum(
            1 for r in done if (r.get("second_listen") or {}).get("used")),
        "transcriptions_from_cache": sum(
            1 for r in done if r.get("transcription_from_cache")),
        "stage_breakdown": stage_breakdown(
            batch["results"], wall_s, batch.get("workers", 1), load_s,
            extra_stages_s),
        "throughput_scope": (
            "pared del lote de audio: ASR Small + segundas escuchas + "
            "evaluación normativa r74/r77 + checkpoints; NO incluye "
            "precarga de modelos, histórico 737, identidad/hashes ni "
            "benchmark previo (ver stage_breakdown y total_run)"),
        **batch.get("resources_measured",
                    batch.get("ram", {"ram_measured": False})),
    }


def _pipeline_one(audio, recognizer, process, second_listen=None):
    """Un audio por el pipeline completo: ASR + normativa + 2ª escucha.

    Es exactamente lo que hace el lote por audio (sin checkpoints ni
    caché), para que el benchmark prediga la ejecución completa.
    """
    timings = {}
    start = time.perf_counter()
    transcription, acoustic = recognizer.transcribe(audio)
    timings["small_asr_s"] = time.perf_counter() - start
    payload = transcription_payload(transcription)
    summary = {}
    timings["semantic_normative_s"] = 0.0
    timings["medium_second_listen_s"] = 0.0
    if process is not None:
        start = time.perf_counter()
        summary = process(audio, payload) or {}
        timings["semantic_normative_s"] += time.perf_counter() - start
    listen = {"used": False}
    if second_listen is not None and process is not None:
        reasons = second_listen_reasons(payload, summary)
        if reasons:
            duration = transcription_duration(payload, acoustic)
            start = time.perf_counter()
            payload, record = transcribe_second_listen(
                second_listen, audio, payload, duration)
            timings["medium_second_listen_s"] = \
                time.perf_counter() - start
            start = time.perf_counter()
            summary = process(audio, payload) or {}
            timings["semantic_normative_s"] += \
                time.perf_counter() - start
            listen = {"used": True, "reasons": reasons, **record}
    return {"payload": payload, "summary": summary, "timings_s": timings,
            "second_listen": listen,
            "duration_s": transcription_duration(payload, acoustic)}


def benchmark_configurations(sample_audios: list[Path], candidates: list[dict],
                             make_recognizer, durations: dict | None = None,
                             ram_monitor: ResourceMonitor | None = None,
                             process=None, make_second_listen=None) -> dict:
    """Mide candidatas con el pipeline COMPLETO de la muestra.

    Corrección de comparabilidad: antes el benchmark solo transcribía
    (Small, sin evaluación normativa, sin segunda escucha Medium, sin
    precarga en la pared), por eso marcaba 44.23 audios/hora mientras
    la ejecución completa —que suma normativa r74/r77 por audio,
    segundas escuchas y checkpoints— marcaba 7.67. Ahora cada candidata
    corre ASR + evaluación + segunda escucha focalizada sobre la misma
    muestra; la precarga se mide y reporta aparte; checkpoints/caché/
    histórico quedan fuera y se declara. La elección es por pared del
    pipeline, no solo ASR.
    """
    measurements = []
    for config in candidates:
        load_start = time.perf_counter()
        recognizers = [make_recognizer(config)
                       for _ in range(config["workers"])]
        second = make_second_listen(config) if make_second_listen else None
        load_s = time.perf_counter() - load_start
        pool: queue.Queue = queue.Queue()
        for recognizer in recognizers:
            pool.put(recognizer)
        monitor = ram_monitor or ResourceMonitor()
        monitor.start()

        def run_one(audio):
            recognizer = pool.get()
            try:
                return _pipeline_one(audio, recognizer, process, second)
            finally:
                pool.put(recognizer)

        started = time.perf_counter()
        errors = 0
        outcomes = []
        with ThreadPoolExecutor(max_workers=config["workers"]) as executor:
            futures = [executor.submit(run_one, audio)
                       for audio in sample_audios]
            for future in as_completed(futures):
                try:
                    outcomes.append(future.result())
                except Exception:
                    errors += 1
        wall = time.perf_counter() - started
        resources = monitor.stop()
        total_duration = sum((durations or {}).get(a.name, 0)
                             for a in sample_audios) or sum(
            o["duration_s"] or 0 for o in outcomes)
        stage = {name: round(sum(o["timings_s"][name] for o in outcomes), 3)
                  for name in ("small_asr_s", "medium_second_listen_s",
                               "semantic_normative_s")}
        asr_only_wall_estimate = stage["small_asr_s"] / config["workers"]
        measurements.append({
            **config, "sample_audios": len(sample_audios),
            "errors": errors, "wall_time_s": round(wall, 3),
            "model_load_s_excluded_from_wall": round(load_s, 3),
            "stage_work_s": stage,
            "second_listen_activations": sum(
                1 for o in outcomes if o["second_listen"].get("used")),
            "audio_duration_total_s": round(total_duration, 3)
            if total_duration else None,
            "real_time_factor": round(wall / total_duration, 4)
            if total_duration else None,
            "throughput_audios_per_hour": round(
                len(sample_audios) / wall * 3600, 2) if wall else None,
            "throughput_asr_only_not_comparable": round(
                len(sample_audios) / asr_only_wall_estimate * 3600, 2)
            if asr_only_wall_estimate else None,
            "scope": {
                "includes": ["ASR Small", "evaluación normativa r74/r77",
                             "segunda escucha Medium focalizada si aplica",
                             "concurrencia de la configuración"],
                "excludes": ["precarga de modelos (reportada aparte)",
                             "checkpoints y parciales", "caché ASR",
                             "histórico 737", "identidad/hashes",
                             "lectura Excel"],
                "predicts": ("pared del lote completo por audio en las "
                             "mismas condiciones; el lote suma además "
                             "checkpoints y la precarga una sola vez"),
            },
            **resources})
    valid = [m for m in measurements if m["errors"] == 0]
    selected = min(valid or measurements,
                   key=lambda m: m["wall_time_s"]) if measurements else None
    if selected is not None:
        selected = {key: selected[key] for key in (
            "strategy", "workers", "cpu_threads", "total_threads",
            "thread_budget", "estimated_ram_gb", "ram_budget_gb", "safe")}
        selected["selection"] = "medicion_local_muestra_pipeline_completo"
    return {"measurements": measurements, "selected": selected,
            "comparability_note": (
                "44.23 audios/hora del benchmark anterior era solo ASR "
                "Small de la muestra; 7.67 de la corrida completa suma "
                "normativa, segundas escuchas completas y checkpoints. "
                "Este benchmark mide el pipeline completo y declara su "
                "alcance; no declara el objetivo 500/8 h sin el lote.")}


def compare_strategies_same_sample(sample_audios: list[Path],
                                   make_recognizer_for,
                                   process=None,
                                   workers: int = 1,
                                   cpu_threads: int | None = None) -> dict:
    """Small vs Medium vs híbrido: mismos audios y condiciones.

    Exactamente los mismos tres audios (o la muestra dada), mismos
    trabajadores/hilos, sin caché ASR (fría declarada) y pipeline
    completo por estrategia. make_recognizer_for(strategy) devuelve
    (reconocedor_principal, reconocedor_segunda_escucha_o_None) ya
    precargados; la precarga se mide fuera de la pared.
    """
    strategies = {}
    for strategy in ("small", "medium", "hibrida"):
        load_start = time.perf_counter()
        recognizers, second = make_recognizer_for(strategy)
        if not isinstance(recognizers, (list, tuple)):
            recognizers = [recognizers]
        load_s = time.perf_counter() - load_start
        pool: queue.Queue = queue.Queue()
        for recognizer in recognizers:
            pool.put(recognizer)
        monitor = ResourceMonitor()
        monitor.start()

        def run_one(audio):
            recognizer = pool.get()
            try:
                return _pipeline_one(audio, recognizer, process, second)
            finally:
                pool.put(recognizer)

        started = time.perf_counter()
        outcomes, errors = [], 0
        with ThreadPoolExecutor(
                max_workers=max(1, min(workers, len(recognizers)))) as ex:
            futures = [ex.submit(run_one, audio) for audio in sample_audios]
            for future in as_completed(futures):
                try:
                    outcomes.append(future.result())
                except Exception:
                    errors += 1
        wall = time.perf_counter() - started
        resources = monitor.stop()
        qualities = Counter(
            ((o["summary"] or {}).get("r77") or {}).get("quality")
            for o in outcomes)
        intents = Counter(
            ((o["summary"] or {}).get("r77") or {}).get("intent")
            for o in outcomes)
        strategies[strategy] = {
            "audios": len(sample_audios), "errors": errors,
            "wall_time_s": round(wall, 3),
            "model_load_s_excluded_from_wall": round(load_s, 3),
            "throughput_audios_per_hour": round(
                len(sample_audios) / wall * 3600, 2) if wall else None,
            "stage_work_s": {name: round(sum(
                o["timings_s"][name] for o in outcomes), 3)
                for name in ("small_asr_s", "medium_second_listen_s",
                             "semantic_normative_s")},
            "second_listen_activations": sum(
                1 for o in outcomes if o["second_listen"].get("used")),
            "quality_distribution_r77": dict(sorted(
                qualities.items(), key=lambda kv: str(kv[0]))),
            "intent_distribution_r77": dict(sorted(
                intents.items(), key=lambda kv: str(kv[0]))),
            **resources}
    return {
        "sample_audios": len(sample_audios),
        "same_audios_same_conditions": True,
        "workers": workers, "cpu_threads": cpu_threads,
        "asr_cache": "fria_sin_cache_declarada",
        "pipeline": "ASR + normativa r74/r77 + segunda escucha focalizada",
        "strategies": strategies,
        "note": ("Comparación pequeña de 3 audios para decidir estrategia; "
                 "no es prueba masiva ni declara 500/8 h."),
    }


def run_historical_comparison(inputs: list[dict], evaluate_one,
                              checkpoint_root: Path, identity: dict,
                              partial_report: Path | None = None) -> dict:
    """Checkpoints atómicos también para las 737 conversaciones históricas.

    No repite comparaciones completadas y verificadas bajo la misma
    identidad (entradas/referencias + modelo aprendido + motor +
    configuración). Un cambio incompatible usa otra carpeta.
    """
    folder = checkpoint_root / identity["identity_id"][:16]
    manifest_path = folder / "manifiesto_historico.json"
    if manifest_path.is_file():
        saved = json.loads(manifest_path.read_text(encoding="utf-8"))
        if saved.get("identity_id") != identity["identity_id"]:
            raise L.DataError(
                "La carpeta de checkpoints históricos pertenece a otra "
                "identidad; no se mezclan avances incompatibles.")
    else:
        _atomic_write_json(manifest_path, identity)
    rows: list[dict] = []
    recovered = 0
    interrupted = False
    started = time.perf_counter()

    def save_partial():
        if partial_report is not None:
            _atomic_write_json(partial_report, {
                "schema": "mrs-r77-historico-parcial-1",
                "identity_id": identity["identity_id"][:16],
                "conversations_total": len(inputs),
                "completed": len(rows),
                "recovered_from_checkpoint": recovered,
                "interrupted": interrupted, "anonymized": True})

    for index, row in enumerate(inputs, 1):
        checkpoint = folder / f"conv-{index:04d}.json"
        text_sha = hashlib.sha256(row["text"].encode()).hexdigest()
        if checkpoint.is_file():
            try:
                saved = json.loads(checkpoint.read_text(encoding="utf-8"))
            except ValueError:
                saved = {}
            if (saved.get("identity_id") == identity["identity_id"]
                    and saved.get("key") == row["key"]
                    and saved.get("text_sha256") == text_sha
                    and saved.get("status") == "completed"):
                rows.append({**saved, "recovered": True})
                recovered += 1
                save_partial()
                continue
        try:
            evaluated = evaluate_one(row) or {}
        except KeyboardInterrupt:
            interrupted = True
            save_partial()
            break
        entry = {"index": index, "key": row["key"],
                 "text_sha256": text_sha, "status": "completed",
                 "identity_id": identity["identity_id"],
                 "recovered": False, **evaluated}
        _atomic_write_json(checkpoint, entry)
        rows.append(entry)
        if index % 100 == 0:
            print(f"  comparación VALIDATION: {index}/{len(inputs)} "
                  f"({recovered} recuperadas de checkpoint)")
        save_partial()
    return {"rows": rows, "completed": len(rows),
            "recovered_from_checkpoint": recovered,
            "interrupted": interrupted, "folder": folder,
            "wall_time_s": round(time.perf_counter() - started, 3)}


def historical_identity(prepared: dict, engine: dict,
                        config: dict | None = None) -> dict:
    manifest = {"inputs_sha256": prepared.get("inputs_sha256"),
                "references_sha256": prepared.get("references_sha256"),
                "reference_origin": prepared.get("origin"),
                "engine": engine, "config": config or {}}
    manifest["identity_id"] = hashlib.sha256(json.dumps(
        manifest, sort_keys=True).encode("utf-8")).hexdigest()
    return manifest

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
    traces = [by_key["r77"][k].get("integration_trace") or {} for k in keys]
    integration_summary = {
        "evidence_propagated_to_quality": sum(
            1 for t in traces if t.get("propagated")),
        "quality_changed_by_learned_evidence": sum(
            1 for t in traces if t.get("quality_changed")),
        "without_excel_context": sum(
            1 for t in traces
            if t.get("quality_basis") == "SIN_CONTEXTO_EXCEL"),
        "with_excel_context": sum(
            1 for t in traces
            if t.get("quality_basis") == "CON_CONTEXTO_EXCEL"),
        "duration_unknown_text_historical": sum(
            1 for t in traces if t.get("duration_unknown")),
        "blocking_codes_remaining": dict(Counter(
            code for t in traces for code in t.get("blocking_codes") or [])),
        "note": ("Comprensión (rol/intención) es válida sin Excel; la "
                 "calidad sin contexto se marca SIN_CONTEXTO_EXCEL y no "
                 "se penaliza por ausencia de relación ni se inventa "
                 "coincidencia. Las claves históricas anonimizadas no "
                 "son identificadores Excel."),
    }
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
        "learned_integration_r77": integration_summary,
        "revisar": {system: summaries[system]["quality_distribution"].get(
            "REVISAR", 0) for system in predictions},
        "operational_counts": {
            system: operational_counts(summaries[system])
            for system in predictions},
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
    """Excel ciego sin predicciones; NUNCA sobrescribe trabajo humano.

    Si revision_humana_ciega.xlsx ya existe, conserva todas las
    adjudicaciones por id_revision, completa solo filas/columnas
    faltantes y, si la estructura difiere, deja respaldo atómico previo.
    La clave separada también se fusiona sin borrar correspondencias.
    """
    try:
        from openpyxl import Workbook, load_workbook
        from openpyxl.styles import Alignment
        from openpyxl.utils import get_column_letter
        from openpyxl.worksheet.datavalidation import DataValidation
    except ImportError as error:
        raise L.DependencyError(
            "Falta openpyxl para generar el Excel de revisión humana; "
            "use el venv r76 py312.") from error
    destination.parent.mkdir(parents=True, exist_ok=True)
    existing: dict[str, dict] = {}
    structure_changed = False
    backup = None
    if destination.is_file():
        book = load_workbook(destination)
        try:
            sheet = book["Revision_humana"] \
                if "Revision_humana" in book.sheetnames else book.active
            rows = list(sheet.iter_rows(values_only=True))
            headers = [str(h) for h in rows[0]] if rows else []
            structure_changed = headers != list(REVIEW_COLUMNS)
            for row in rows[1:]:
                record = dict(zip(headers, row))
                if record.get("id_revision"):
                    existing[str(record["id_revision"])] = record
        finally:
            book.close()
        if structure_changed:
            stamp = datetime.now().strftime("%Y%m%d%H%M%S")
            backup = destination.with_name(
                f"{destination.stem}.respaldo-{stamp}.xlsx")
            temporary = backup.with_suffix(".xlsx.tmp")
            temporary.write_bytes(destination.read_bytes())
            os.replace(temporary, backup)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Revision_humana"
    sheet.append(list(REVIEW_COLUMNS))
    sheet.freeze_panes = "A2"
    widths = {"id_revision": 14, "estrato": 22, "evidencia_conversacion": 110,
              "correccion": 40, "observaciones": 40}
    for index, column in enumerate(REVIEW_COLUMNS, 1):
        sheet.column_dimensions[get_column_letter(index)].width = widths.get(
            column, 24)
    adjudication_columns = REVIEW_COLUMNS[3:]
    preserved = adjudicated = 0
    key_rows = []
    seen_ids = set()
    for number, item in enumerate(sample, 1):
        review_id = f"REV-{number:03d}"
        seen_ids.add(review_id)
        prior = existing.get(review_id, {})
        if prior:
            preserved += 1
        values = [prior.get(column) for column in adjudication_columns]
        if any(v not in (None, "") for v in values):
            adjudicated += 1
        sheet.append([review_id, item.get("stratum"),
                      texts.get(item["key"], "")] + values)
        row = sheet.max_row
        sheet.cell(row=row, column=3).alignment = Alignment(
            wrap_text=True, vertical="top")
        sheet.row_dimensions[row].height = 90
        key_rows.append({
            "id_revision": review_id, "key": item["key"],
            "stratum": item.get("stratum"),
            "predictions": {system: {
                field: predictions.get(system, {}).get(item["key"], {}).get(field)
                for field in ("role", "intent", "quality", "firm")}
                for system in ("r74", "r76", "r77")}})
    # Filas humanas fuera de la muestra actual: se conservan íntegras.
    extra_preserved = 0
    for review_id, prior in existing.items():
        if review_id in seen_ids:
            continue
        sheet.append([prior.get(column) for column in REVIEW_COLUMNS])
        extra_preserved += 1
        if any(prior.get(c) not in (None, "")
               for c in adjudication_columns):
            adjudicated += 1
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
        letter = get_column_letter(REVIEW_COLUMNS.index(column) + 1)
        validation = DataValidation(type="list", formula1=options,
                                    allow_blank=True)
        sheet.add_data_validation(validation)
        validation.add(f"{letter}2:{letter}{sheet.max_row}")
    instructions = workbook.create_sheet("Instrucciones")
    instructions.append(["Revise cada conversación y complete los campos de "
                         "confirmación. No se muestra la predicción de "
                         "ninguna versión durante la adjudicación. "
                         "Este archivo conserva las adjudicaciones ya "
                         "realizadas; puede cerrarlo y continuar después."])
    instructions.column_dimensions["A"].width = 120
    temporary = destination.with_suffix(".xlsx.tmp")
    workbook.save(temporary)
    os.replace(temporary, destination)
    # Clave: fusionar sin borrar correspondencias previas.
    merged_keys = {}
    if key_destination.is_file():
        for row in V._read_jsonl(key_destination):
            merged_keys[row["id_revision"]] = row
    for row in key_rows:
        merged_keys[row["id_revision"]] = row
    V._write_jsonl(key_destination,
                   [merged_keys[k] for k in sorted(merged_keys)])
    return {"rows": len(sample), "blind": True,
            "prediction_columns_present": False,
            "key_file_separate_private": True,
            "existing_file_preserved": bool(existing),
            "rows_preserved": preserved,
            "extra_rows_preserved": extra_preserved,
            "adjudicated_rows_preserved": adjudicated,
            "structure_backup": backup.name if backup else None,
            "overwritten_without_preservation": False}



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
    parser.add_argument("--hoja-excel",
                        help="Nombre de la hoja de relación si el Excel "
                             "tiene varias compatibles")
    parser.add_argument("--whisper", help="small, medium o ruta del modelo")
    parser.add_argument("--limite-audios", type=int, default=50)
    parser.add_argument("--limite", type=int,
                        help="Limitar conversaciones VALIDATION (prueba rápida)")
    parser.add_argument("--sin-interfaz", action="store_true",
                        help="No abrir selectores; usar solo argumentos")
    parser.add_argument("--estrategia",
                        choices=("auto", "small", "medium", "hibrida"),
                        default="auto",
                        help="auto = modelo de la configuración operativa; "
                             "hibrida = Small + segunda escucha Medium")
    parser.add_argument("--hilos", type=int,
                        help="cpu_threads por instancia (validado contra "
                             "el presupuesto seguro del equipo)")
    parser.add_argument("--trabajadores", type=int,
                        help="Trabajadores concurrentes (validado)")
    parser.add_argument("--comparar-rendimiento", action="store_true",
                        help="Medir configuraciones candidatas con una "
                             "muestra breve real y elegir la más rápida")
    parser.add_argument("--muestra-rendimiento", type=int, default=3,
                        help="Audios de la muestra de rendimiento")
    parser.add_argument("--comparar-estrategias", action="store_true",
                        help="Comparar Small/Medium/híbrido con los "
                             "mismos 3 audios y condiciones (validación "
                             "pequeña, no prueba masiva)")
    args = parser.parse_args(argv)
    started = time.perf_counter()
    root = L.repo_root()
    private = V.find_trained_private(args.privado, root)
    print(f"Directorio privado entrenado detectado: {private}")
    V.maybe_reexec_in_venv(private)
    interactive = not args.sin_interfaz
    # Verificación integral ANTES de procesar: ninguna dependencia debe
    # descubrirse faltante a mitad del lote (faster_whisper incluido).
    dependencies = ensure_prueba_dependencies(interactive=interactive)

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
    strategy = args.estrategia
    if strategy in ("small", "medium"):
        requested = strategy
    elif strategy == "hibrida":
        requested = "small"
        if "small" not in models or "medium" not in models:
            raise L.MissingFileError(
                "La estrategia híbrida exige Small y Medium locales "
                f"existentes; localizados: {sorted(models) or 'ninguno'}. "
                "No se descarga ningún modelo.")
    chosen = choose_whisper(models, requested, configured)
    if strategy == "auto" and chosen:
        strategy = chosen[0]
    print(f"Whisper localizados: {sorted(models) or 'ninguno'}; "
          f"seleccionado: {chosen[0] if chosen else 'ninguno'}; "
          f"estrategia: {strategy}")
    resources = detect_resources()
    print(f"Equipo: {resources['processor']}, "
          f"{resources['physical_cores']} núcleos físicos / "
          f"{resources['logical_cores']} lógicos, "
          f"RAM {resources['ram_total_gb']} GB")

    # Audios y Excel: selección manual si la automática no relaciona.
    audio_source = args.audios
    if audio_source is None and interactive:
        audio_source = _select(
            "audios", "Seleccione la carpeta o ZIP de audios de prueba")
    audios = collect_audios(audio_source, private, args.limite_audios) \
        if audio_source else []
    print(f"Audios del lote: {len(audios)}")

    excel_path = args.excel or D.find_operational_excel(private, root)
    checkpoints = find_checkpoints(private)
    historical = [r["key"] for r in V.read_corpus_partition(
        private, "VALIDATION")]
    selected_excel = load_excel_with_retry(
        excel_path, audios, checkpoints, historical, root,
        interactive=interactive, selector=_select, sheet=args.hoja_excel)
    excel_path = selected_excel["excel_path"]
    reader_info = selected_excel["loaded"]
    records = reader_info["records"]
    match = selected_excel["match"]

    engine = V.RealEngine(private, root)
    prepared = V.prepare_references(private, "VALIDATION", engine.annotator())
    inputs, references = prepared["inputs"], prepared["references"]
    if args.limite:
        inputs, references = inputs[:args.limite], references[:args.limite]
    stored_r76 = load_stored_predictions(private, "r76")
    context_by_audio = {item["audio"].name.casefold():
                        {**operational_context(item["record"]),
                         "_verified_excel_relation": {"state":"LINKED",
                            "via":item["via"],
                            "excel_sha256":_sha256_file(excel_path)}}
                        for item in match["matched"]}
    reference_by_key = {r["key"]: r for r in references}
    engine_id = engine_identity(private, root, {
        "sheet": reader_info.get("selected_sheet"),
        "excel_sha256": _sha256_file(excel_path)
        if excel_path and Path(excel_path).is_file() else None,
        "stored_r76_keys": len(stored_r76)})

    def evaluate_historical(row):
        # No provenance manifest links these historical keys to Excel.
        # Never borrow context from a filename that merely resembles the key.
        operational = {}
        # Misma transcripción/entrada para r74 y r77; r76 es la predicción
        # guardada de su corrida (no se emula desde el árbol r77).
        transcription = engine._transcription(
            "audio.wav", "", row["text"], duration_seconds=0, segments=[])
        start = time.perf_counter()
        r74_out = engine._run(transcription, operational, None)
        r74_s = time.perf_counter() - start
        start = time.perf_counter()
        r77_out = engine._run(transcription, operational, engine.detector)
        r77_s = time.perf_counter() - start
        projected = {}
        for system, output, seconds in (("r74", r74_out, r74_s),
                                        ("r77", r77_out, r77_s)):
            item = V.project_prediction(output, "r76")
            item.update(key=row["key"], seconds=round(seconds, 4))
            projected[system] = item
        return {"predictions": projected,
                "r76_stored": stored_r76.get(row["key"]),
                "diagnostic": D.project_diagnostic_row(
                    row["key"], reference_by_key[row["key"]],
                    r74_out, r77_out, operational)}

    historical_run = run_historical_comparison(
        inputs, evaluate_historical,
        private / "evaluation" / "r77-prueba" / "checkpoints-historico",
        historical_identity(prepared, engine_id),
        private / "informe_historico_r77_parcial.json")
    predictions: dict[str, list[dict]] = {"r74": [], "r76": [], "r77": []}
    diagnostic_rows = []
    for entry in historical_run["rows"]:
        for system in ("r74", "r77"):
            predictions[system].append(entry["predictions"][system])
        if entry.get("r76_stored"):
            predictions["r76"].append(entry["r76_stored"])
        diagnostic_rows.append(entry["diagnostic"])
    print(f"Histórico VALIDATION: {historical_run['completed']}/"
          f"{len(inputs)} completadas, "
          f"{historical_run['recovered_from_checkpoint']} recuperadas de "
          "checkpoint sin repetir comparación.")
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

    # Lote de audio real: rendimiento adaptativo y recuperación completa.
    audio_result: dict = {"measured": False, "audios_found": len(audios),
                          "whisper_found": chosen is not None,
                          "strategy": strategy,
                          "target_500_in_8h_verified": False}
    benchmark = None
    perf_config = None
    if audios and chosen:
        matched_names = {item["audio"].name.casefold()
                         for item in match["matched"]}

        def process(audio, payload):
            # Misma transcripción para r74 y r77; r76 de audio no se emula
            # desde el árbol r77 y se declara no disponible. Tiempos por
            # sistema para el desglose exacto de la evaluación normativa.
            operational = context_by_audio.get(audio.name.casefold(), {})
            text = payload.get("text", "") if isinstance(payload, dict) \
                else str(payload)
            duration = transcription_duration(payload) or 0
            transcription = engine._transcription(
                audio.name, "", text, duration_seconds=duration,
                segments=(payload.get("segments") or [])
                if isinstance(payload, dict) else [])
            summary = {}
            timing = {}
            for system, detector in (("r74", None),
                                     ("r77", engine.detector)):
                start = time.perf_counter()
                output = engine._run(transcription, operational, detector)
                timing[system] = round(time.perf_counter() - start, 3)
                projected = V.project_prediction(output, "r76")
                summary[system] = {
                    "quality": projected.get("quality"),
                    "intent": projected.get("intent"),
                    "role": projected.get("role"),
                    "firm": projected.get("firm"),
                    "categories": projected.get("categories"),
                    "integration_trace": projected.get(
                        "integration_trace")}
            summary["timing_s"] = timing
            summary["r76"] = {"available": False,
                              "reason": ("sin predicción r76 guardada para "
                                         "este audio; no se emula")}
            summary["same_transcription_for_systems"] = True
            summary["excel_related"] = audio.name.casefold() in matched_names
            return summary

        candidates = performance_candidates(resources, strategy)
        if args.hilos or args.trabajadores:
            base = conservative_config(resources, strategy)
            perf_config = validate_config(
                resources, strategy,
                args.trabajadores or base["workers"],
                args.hilos or base["cpu_threads"])
        elif args.comparar_rendimiento:
            sample = audios[:max(1, args.muestra_rendimiento)]
            print(f"Midiendo {len(candidates)} configuraciones con "
                  f"{len(sample)} audios reales (sin caché ASR)...")

            def make_recognizer(config):
                return preload_whisper(
                    chosen, cpu_threads=config["cpu_threads"])["recognizer"]

            def make_second_listen(config):
                if strategy != "hibrida":
                    return None
                return preload_whisper(
                    ("medium", models["medium"]),
                    cpu_threads=config["cpu_threads"])["recognizer"]

            benchmark = benchmark_configurations(
                sample, candidates, make_recognizer, process=process,
                make_second_listen=make_second_listen)
            perf_config = benchmark["selected"] or conservative_config(
                resources, strategy)
            for measurement in benchmark["measurements"]:
                print(f"  {measurement['workers']} trabajadores x "
                      f"{measurement['cpu_threads']} hilos: "
                      f"{measurement['wall_time_s']} s de pared, "
                      f"{measurement['throughput_audios_per_hour']} "
                      "audios/hora")
        else:
            perf_config = conservative_config(resources, strategy)
        print(f"Configuración: estrategia {strategy}, "
              f"{perf_config['workers']} trabajador(es) x "
              f"{perf_config['cpu_threads']} hilos "
              f"({perf_config['selection']}); RAM estimada "
              f"{perf_config['estimated_ram_gb']} GB de "
              f"{perf_config['ram_budget_gb']} GB de presupuesto.")
        # Una instancia precargada por trabajador, reutilizada en el lote.
        preloaded = [preload_whisper(
            chosen, cpu_threads=perf_config["cpu_threads"])
            for _ in range(perf_config["workers"])]
        second = None
        load_s = sum(item["load_s"] for item in preloaded)
        if strategy == "hibrida":
            medium = preload_whisper(
                ("medium", models["medium"]),
                cpu_threads=perf_config["cpu_threads"])
            second = medium["recognizer"]
            load_s += medium["load_s"]
        identity_start = time.perf_counter()
        identity = batch_identity(
            audios, excel_path, chosen,
            {"limite_audios": args.limite_audios,
             "sheet": reader_info.get("selected_sheet"),
             "strategy": strategy, "performance": perf_config},
            engine=engine_id)
        identity_s = time.perf_counter() - identity_start
        strategy_comparison = None
        if args.comparar_estrategias:
            if "small" not in models or "medium" not in models:
                raise L.MissingFileError(
                    "Comparar estrategias exige Small y Medium locales; "
                    f"localizados: {sorted(models)}. Sin descargas.")
            sample3 = audios[:3]
            print(f"Comparando Small/Medium/híbrido con los mismos "
                  f"{len(sample3)} audios y condiciones...")

            def make_for(strategy_name):
                main_model = "medium" if strategy_name == "medium" \
                    else "small"
                recognizers = [preload_whisper(
                    (main_model, models[main_model]),
                    cpu_threads=perf_config["cpu_threads"])["recognizer"]
                    for _ in range(perf_config["workers"])]
                second_recognizer = preload_whisper(
                    ("medium", models["medium"]),
                    cpu_threads=perf_config["cpu_threads"])["recognizer"] \
                    if strategy_name == "hibrida" else None
                return recognizers, second_recognizer

            strategy_comparison = compare_strategies_same_sample(
                sample3, make_for, process=process,
                workers=perf_config["workers"],
                cpu_threads=perf_config["cpu_threads"])
        asr_id = asr_cache_identity(chosen, {"strategy": strategy})
        partial_report = private / "informe_prueba_r77_parcial.json"

        batch = run_audio_batch(
            audios, [item["recognizer"] for item in preloaded], process,
            private / "evaluation" / "r77-prueba" / "checkpoints",
            identity, partial_report, workers=perf_config["workers"],
            transcription_cache=private / "evaluation" / "r77-prueba"
            / "cache-transcripciones",
            asr_identity=asr_id, second_listen=second)
        audio_result = performance_report(
            batch, batch["wall_time_s"], load_s,
            extra_stages_s={
                "identity_hashing_s": identity_s,
                "historical_737_wall_s": historical_run["wall_time_s"],
                "benchmark_wall_s": sum(
                    m["wall_time_s"] for m in
                    (benchmark or {}).get("measurements", [])),
            })
        audio_result.update({
            "whisper_model": chosen[0], "strategy": strategy,
            "performance_config": perf_config,
            "performance_candidates": candidates,
            "benchmark": benchmark,
            "strategy_comparison_same_3_audios": strategy_comparison,
            "resources": resources,
            "whisper_load_s": round(load_s, 3),
            "whisper_loads": sum(item["loads"] for item in preloaded)
            + (1 if second is not None else 0),
            "models_reused_for_batch": True,
            "audios_errors": batch["errors"],
            "recovered_from_checkpoint": batch["recovered_from_checkpoint"],
            "interrupted": batch["interrupted"],
            "batch_id": identity["batch_id"][:16],
            "partial_report": partial_report.name,
            "operational_by_excel_relation": summarize_audio_results(
                batch["results"], matched_names),
            "same_transcription_r74_r77": True,
            "r76_audio_available": False,
            "r76_audio_note": ("r76 se compara en el histórico con sus "
                               "predicciones guardadas; en audio nuevo no "
                               "se emula desde el árbol r77.")})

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
                  "selected_sheet": reader_info.get("selected_sheet"),
                  "header_row": reader_info.get("header_row"),
                  "sheet_selection_mode": reader_info.get(
                      "sheet_selection_mode"),
                  "sheet_candidates": reader_info.get("sheet_candidates"),
                  "formats_recognized": reader_info.get(
                      "excel_formats_recognized"),
                  "selection_attempts": selected_excel["attempts"],
                  "match_counts": match["counts"],
                  "historical_keys_assumed_equal_to_excel_ids": False},
        "whisper": {"models_found": sorted(models),
                    "configured": configured,
                    "selected": chosen[0] if chosen else None,
                    "downloaded": False},
        "dependencies": {
            "verified_before_batch": True,
            "installed_now": dependencies.get("installed_now", False),
            "missing_before_install": [
                m["package"] for m in
                dependencies.get("missing_before_install", [])],
            "versions": dependencies.get("versions", {}),
            "pins": dependencies.get("pins", [])},
        "trained_model_trace": model_trace(private),
        "comparison_r74_r76_r77": compare_triple(references, predictions)
        if all(predictions.values()) else {
            "calls_compared": 0,
            "note": "Faltan predicciones de un sistema; no se emula."},
        "review_causes_validation": review_causes(diagnostic_rows),
        "historical_checkpoints": {
            "conversations": len(inputs),
            "completed": historical_run["completed"],
            "recovered_from_checkpoint":
                historical_run["recovered_from_checkpoint"],
            "interrupted": historical_run["interrupted"],
            "wall_time_s": historical_run["wall_time_s"],
            "identity_id": historical_identity(
                prepared, engine_id)["identity_id"][:16]},
        "resources": resources,
        "reference_limitations": {
            "origin": prepared.get("origin"),
            "human_verified": prepared.get("human_verified"),
            "note": ("Calidad/dictaminación del histórico contra "
                     "referencias asistidas salvo referencias humanas "
                     "completas; falsos aprobados y omisiones del lote "
                     "de audio quedan no adjudicados sin referencia "
                     "humana por audio.")},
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
    if audio_result.get("interrupted"):
        print("Lote interrumpido: reejecute con el mismo lote para "
              "continuar desde los checkpoints.")
        return 130
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nInterrumpido. Los checkpoints y el parcial ya guardados "
              "se conservan; reejecute PROBAR_R77.cmd con el mismo lote "
              "para continuar.", file=sys.stderr)
        raise SystemExit(130)
    except L.LauncherError as error:
        print(f"\nDETENIDO [{error.kind}, código {error.exit_code}]: {error}",
              file=sys.stderr)
        raise SystemExit(error.exit_code)
