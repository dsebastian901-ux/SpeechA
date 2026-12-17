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
import re
import statistics
import sys
import tempfile
import time
import unicodedata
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
                    model_loader=None) -> dict:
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
            model_loader = lambda src: WhisperModel(  # noqa: E731
                src, device="cpu", compute_type="int8", cpu_threads=4,
                local_files_only=True)
            recognizer._model = model_loader(source)
        else:
            recognizer._model = model_loader(str(path))
        if hasattr(recognizer, "loads"):
            recognizer.loads += 1
    load_s = time.perf_counter() - started
    print(f"Whisper {name} precargado una sola vez en {load_s:.1f} s; "
          "la misma instancia transcribe todo el lote.")
    return {"recognizer": recognizer, "model": name, "path": path,
            "load_s": round(load_s, 3),
            "loads": getattr(recognizer, "loads", 1)}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def batch_identity(audios: list[Path], excel_path: Path | None,
                   whisper: tuple[str, Path] | None,
                   config: dict | None = None) -> dict:
    """Identidad del lote: audios + Excel + modelo + configuración."""
    manifest = {
        "audios": [{"name": a.name, "size": a.stat().st_size,
                    "sha256": _sha256_file(a)} for a in audios],
        "excel_sha256": _sha256_file(excel_path)
        if excel_path and excel_path.is_file() else None,
        "whisper": {"name": whisper[0],
                    "files": {f: (whisper[1] / f).stat().st_size
                              for f in WHISPER_FILES
                              if (whisper[1] / f).is_file()}}
        if whisper else None,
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
                    partial_report: Path) -> dict:
    """Transcribe el lote reutilizando el modelo, con checkpoints.

    Checkpoint por audio en carpeta privada bajo la identidad del lote:
    al reejecutar se saltan los completados válidos; un lote distinto usa
    otra carpeta y nunca mezcla checkpoints incompatibles. Tras cada audio
    se guarda atómicamente el parcial anonimizado (sin nombres ni textos).
    Un error por audio se registra y el lote continúa; Ctrl+C deja el
    parcial recuperable y marca la interrupción.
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
    results: list[dict] = []
    recovered = errors = 0
    interrupted = False

    def save_partial() -> None:
        done = [r for r in results if r["status"] == "completed"]
        _atomic_write_json(partial_report, {
            "schema": "mrs-r77-prueba-parcial-1",
            "batch_id": identity["batch_id"][:16],
            "audios_total": len(audios), "completed": len(done),
            "errors": errors, "recovered_from_checkpoint": recovered,
            "interrupted": interrupted,
            "median_total_s": round(statistics.median(
                [r["total_s"] for r in done]), 3) if done else None,
            "results": [{k: r[k] for k in
                         ("index", "status", "asr_s", "semantic_s",
                          "total_s", "recovered") if k in r}
                        for r in results],
            "anonymized": True})

    for index, audio in enumerate(audios, 1):
        checkpoint = batch_dir / f"audio-{index:04d}.json"
        if checkpoint.is_file():
            try:
                saved = json.loads(checkpoint.read_text(encoding="utf-8"))
            except ValueError:
                saved = {}
            if (saved.get("batch_id") == identity["batch_id"]
                    and saved.get("status") == "completed"
                    and saved.get("audio_sha256")
                    == identity["audios"][index - 1]["sha256"]):
                results.append({**saved, "recovered": True})
                recovered += 1
                print(f"  audio {index}/{len(audios)}: recuperado de "
                      "checkpoint, sin reprocesar")
                save_partial()
                continue
        try:
            start = time.perf_counter()
            transcription, _acoustic = recognizer.transcribe(audio)
            asr_s = time.perf_counter() - start
            start = time.perf_counter()
            summary = process(audio, transcription) or {}
            semantic_s = time.perf_counter() - start
            entry = {"index": index, "status": "completed",
                     "batch_id": identity["batch_id"],
                     "audio_sha256": identity["audios"][index - 1]["sha256"],
                     "asr_s": round(asr_s, 3),
                     "semantic_s": round(semantic_s, 3),
                     "total_s": round(asr_s + semantic_s, 3),
                     "recovered": False, "summary": summary}
            _atomic_write_json(checkpoint, entry)
            results.append(entry)
            print(f"  audio {index}/{len(audios)}: ASR {asr_s:.1f} s + "
                  f"semántica/normativa {semantic_s:.1f} s")
        except KeyboardInterrupt:
            interrupted = True
            print("\nInterrupción recibida: avance guardado en checkpoints "
                  "y parcial; reejecute PROBAR_R77.cmd con el mismo lote "
                  "para continuar sin reprocesar los completados.")
            save_partial()
            break
        except Exception as error:  # un audio no pierde el lote
            errors += 1
            entry = {"index": index, "status": "error",
                     "batch_id": identity["batch_id"],
                     "audio_sha256": identity["audios"][index - 1]["sha256"],
                     "error": f"{type(error).__name__}: {error}",
                     "recovered": False}
            _atomic_write_json(checkpoint, entry)
            results.append(entry)
            print(f"  audio {index}/{len(audios)}: ERROR "
                  f"{entry['error']} (el lote continúa)")
        save_partial()
    done = [r for r in results if r["status"] == "completed"]
    return {"results": results, "completed": len(done), "errors": errors,
            "recovered_from_checkpoint": recovered,
            "interrupted": interrupted, "batch_dir": batch_dir,
            "totals": [r["total_s"] for r in done],
            "asr_times": [r["asr_s"] for r in done],
            "semantic_times": [r["semantic_s"] for r in done]}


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
    parser.add_argument("--hoja-excel",
                        help="Nombre de la hoja de relación si el Excel "
                             "tiene varias compatibles")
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
        # Precarga única y reutilización: una sola instancia para el lote,
        # con checkpoints por audio y parcial atómico tras cada audio.
        preloaded = preload_whisper(chosen)
        identity = batch_identity(
            audios, excel_path, chosen,
            {"limite_audios": args.limite_audios,
             "sheet": reader_info.get("selected_sheet")})
        partial_report = private / "informe_prueba_r77_parcial.json"

        def process(audio, transcription):
            operational = context_by_audio.get(audio.name.casefold(), {})
            output = engine._run(transcription, operational, engine.detector)
            projected = V.project_prediction(output, "r76")
            return {"quality": projected.get("quality"),
                    "intent": projected.get("intent"),
                    "firm": projected.get("firm")}

        batch = run_audio_batch(
            audios, preloaded["recognizer"], process,
            private / "evaluation" / "r77-prueba" / "checkpoints",
            identity, partial_report)
        totals = batch["totals"]
        audio_result = V.audio_extrapolation(totals, []) if totals else {
            "measured": False, "audios_found": len(audios),
            "whisper_found": True, "target_500_in_8h_verified": False}
        audio_result.update({
            "whisper_model": chosen[0],
            "whisper_load_s": preloaded["load_s"],
            "whisper_loads": preloaded["loads"],
            "model_reused_for_batch": True,
            "audios_completed": batch["completed"],
            "audios_errors": batch["errors"],
            "recovered_from_checkpoint": batch["recovered_from_checkpoint"],
            "interrupted": batch["interrupted"],
            "batch_id": identity["batch_id"][:16],
            "partial_report": partial_report.name,
            "median_asr_s": round(statistics.median(batch["asr_times"]), 3)
            if batch["asr_times"] else None,
            "median_semantic_normative_s": round(
                statistics.median(batch["semantic_times"]), 3)
            if batch["semantic_times"] else None,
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
