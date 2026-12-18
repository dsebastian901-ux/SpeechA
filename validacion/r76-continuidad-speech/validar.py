"""Validación local r76 de MRS Speech Analytics (sin repetir entrenamiento).

Verifica los modelos ya entrenados en la computadora de Daniela, construye
referencias asistidas selladas para VALIDATION (737) y RESERVED_TEST (657),
compara el control r74 (motor normativo sin modelo aprendido) contra el
candidato r76 (real01) con las mismas entradas, mide categorías operativas,
comprueba que la memoria conversacional/financiera y la resolución usan lo
aprendido, y prepara la medición de rendimiento desde audio real.

Honestidad de referencias: las referencias automáticas salen de
``anotar_reconstruccion.annotate`` (extractores heredados MRS,
``RULE_ASSISTED_TEXT``, ``human_verified=false``). Comparten familia de
reglas con el control r74, el historial de inspección de estas
conversaciones es desconocido y NO acreditan independencia ni mejora
funcional. Si existe ``referencias_humanas.jsonl`` adjudicado por una
persona (``HUMAN_CONFIRMED``), se usa en su lugar y se etiqueta como tal.
El informe compartible contiene solo agregados: sin textos, sin claves de
conversación, sin audios, sin pesos.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import sys
import time
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lanzador as L  # noqa: E402

PARTITIONS = ("VALIDATION", "RESERVED_TEST")
EXPECTED = {"VALIDATION": 737, "RESERVED_TEST": 657}
CATEGORIES = (
    "convenios", "parcialidades", "pagos_condicionados", "negativas",
    "recados_aceptados", "recados_rechazados", "desconocimiento_titular",
    "divulgacion", "cambios_interlocutor", "fallas_graves", "aprobado",
    "requiere_revision",
)
AUDIO_SUFFIXES = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".opus"}
TARGET_AUDIOS = 500
TARGET_HOURS = 8.0


# --------------------------------------------------------------------------
# Detección automática (sin pedir rutas localizables)
# --------------------------------------------------------------------------

def looks_like_trained_private(folder: Path) -> bool:
    return (L.looks_like_private_root(folder)
            and (folder / "corpus" / "VALIDATION.jsonl").is_file()
            and (folder / "corpus" / "RESERVED_TEST.jsonl").is_file()
            and (folder / "models" / "incremental" / "real01"
                 / "version.json").is_file())


def find_trained_private(explicit: Path | None, root: Path) -> Path:
    if explicit:
        private = explicit.resolve()
        if not looks_like_trained_private(private):
            raise L.MissingFileError(
                "El directorio indicado no contiene corpus, anotaciones y "
                "modelos r76 entrenados (models/incremental/real01).")
        return private
    env = os.environ.get("MRS_R76_PRIVADO")
    if env:
        return find_trained_private(Path(env), root)
    names = ("mrs-r76-privado", "mrs-r75-reconstruccion",
             "MRS_R75_Reconstruccion", "MRS_Speech_Privado")
    for base in L.search_roots():
        for name in names:
            candidate = base / name
            if looks_like_trained_private(candidate):
                return candidate.resolve()
        # Un nivel de subcarpetas, igual que la búsqueda de MiniLM.
        try:
            children = [p for p in base.iterdir() if p.is_dir()]
        except OSError:
            children = []
        for candidate in children:
            if looks_like_trained_private(candidate):
                return candidate.resolve()
    raise L.MissingFileError(
        "No se localizó el directorio privado con los modelos r76 ya "
        "entrenados en Descargas/Documentos/Escritorio. No se repite el "
        "entrenamiento: verifique que la carpeta privada de ENTRENAR_R76.cmd "
        "siga ahí o indique su ruta con --privado.")


def find_venv_python(private: Path) -> Path | None:
    """Python del venv r76 ya instalado; se prefiere 3.12 como pidió Danny."""
    for version in ((3, 12), (3, 13), (3, 11), (3, 10)):
        for base in (private.parent, private):
            venv = base / f"mrs-r76-venv-py{version[0]}{version[1]}"
            python = L.venv_python_path(venv)
            if python.is_file():
                return python
    return None


def maybe_reexec_in_venv(private: Path) -> str:
    """Si este Python no tiene dependencias y existe el venv r76, relanza ahí."""
    import importlib.util
    if os.environ.get("MRS_R76_VALIDAR_EN_VENV") == "1":
        return sys.executable
    if importlib.util.find_spec("onnxruntime") is not None:
        return sys.executable
    python = find_venv_python(private)
    if python is None or Path(sys.executable).resolve() == python.resolve():
        raise L.DependencyError(
            "Este Python no tiene onnxruntime y no se localizó el venv r76 "
            "(mrs-r76-venv-py312) junto al directorio privado. Ejecute antes "
            "ENTRENAR_R76.cmd aceptando instalar dependencias, o active el "
            "venv r76. No se instala nada desde la validación.")
    os.environ["MRS_R76_VALIDAR_EN_VENV"] = "1"
    print(f"Usando el entorno r76 ya instalado: {python}")
    os.execv(str(python), [str(python), str(Path(__file__).resolve()),
                           *sys.argv[1:]])
    return str(python)  # inalcanzable


# --------------------------------------------------------------------------
# A. Validación del aprendizaje (inventario, hashes, estados, inferencia)
# --------------------------------------------------------------------------

def _summarize_json(path: Path) -> dict:
    """Resumen sin textos: conteos, booleanos y cadenas cortas de metadatos."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {"legible": False}
    if not isinstance(data, dict):
        return {"legible": True, "tipo": type(data).__name__}
    summary: dict = {"legible": True}
    for key, value in data.items():
        if isinstance(value, (bool, int, float)) or value is None:
            summary[key] = value
        elif isinstance(value, str) and len(value) <= 80:
            summary[key] = value
        elif isinstance(value, (list, dict)):
            summary[key] = {"elementos": len(value)}
    return summary


def inventory_models(private: Path) -> dict:
    state = L.stage_state(private)
    if not all(state.values()):
        raise L.DataError(
            f"Etapas de entrenamiento incompletas según hashes: {state}. "
            "La validación no repite el entrenamiento; revise informe_r76.json.")
    files = []
    models = private / "models"
    for path in sorted(models.rglob("*")):
        if path.is_file() and "mini" not in path.relative_to(models).parts:
            files.append({"file": path.relative_to(private).as_posix(),
                          "bytes": path.stat().st_size,
                          "sha256": L.sha256(path)})
    incremental = {}
    for label in ("semillas", "real01"):
        folder = models / "incremental" / label
        entry = {"export_verified": L.completed_export(folder)}
        estado = folder / "estado.npz"
        if estado.is_file():
            try:
                with zipfile.ZipFile(estado) as bundle:
                    names = set(bundle.namelist())
                entry["gram_rhs_present"] = {"gram.npy", "rhs.npy"} <= names
            except Exception:
                entry["gram_rhs_present"] = False
        for name in ("version.json", "registro.json", "reconstruction.json",
                     "learning.json"):
            if (folder / name).is_file():
                entry[name] = _summarize_json(folder / name)
        incremental[label] = entry
    heads = {}
    for name in ("media", "secuencia", "contraste"):
        pt = models / "heads" / f"{name}.pt"
        entry = {"pt_present": pt.is_file(),
                 "onnx_present": (models / "heads" / f"{name}.onnx").is_file(),
                 "int8_present": (models / "heads"
                                  / f"{name}.int8.onnx").is_file()}
        if pt.is_file():
            try:
                with zipfile.ZipFile(pt) as bundle:
                    entry["optimizer_rng_container"] = any(
                        item.endswith("data.pkl") for item in bundle.namelist())
            except Exception:
                entry["optimizer_rng_container"] = False
        heads[name] = entry
    backups = []
    folder = private.parent / "mrs-r75-respaldos"
    if folder.is_dir():
        backups = [{"file": p.name, "bytes": p.stat().st_size}
                   for p in sorted(folder.glob("*.zip"))]
    return {"stages_verified": state,
            "backbone_substages": L.backbone_substages(private),
            "model_files": files, "incremental": incremental, "heads": heads,
            "minilm_installed": (models / "mini").is_dir(),
            "private_backups": backups,
            "training_repeated": False, "minilm_downloaded": False}


# --------------------------------------------------------------------------
# B. Referencias asistidas selladas (nunca presentadas como independientes)
# --------------------------------------------------------------------------

def reference_from_fragments(fragments: list[dict]) -> dict:
    """Referencia a nivel conversación desde fragmentos asistidos.

    ``None`` significa no adjudicado/no soportado, nunca un negativo.
    """
    actions = [f["fields"]["accion"] for f in fragments]
    actors = [f["fields"]["actor"] for f in fragments]
    has = lambda action: action in actions  # noqa: E731
    role = None
    if any(a == "TITULAR" and act in ("COMPROMISO", "RECHAZO", "TENTATIVA",
                                      "PAGO_PREVIO", "PAGO_NEGADO")
           for a, act in zip(actors, actions)):
        role = "TITULAR"
    elif any(a == "FAMILIAR" and act == "RECADO_ACEPTADO"
             for a, act in zip(actors, actions)):
        role = "FAMILIAR"
    elif has("DESCONOCIMIENTO") or any(
            a == "TERCERO" and act.startswith("RECADO")
            for a, act in zip(actors, actions)):
        role = "TERCERO"
    else:
        identities = [a for a, act in zip(actors, actions)
                      if act == "IDENTIDAD" and a in ("TITULAR", "FAMILIAR",
                                                      "TERCERO")]
        role = identities[-1] if identities else None
    intent = None
    for action, label in (("COMPROMISO", "FIRME"), ("RECHAZO", "RECHAZO"),
                          ("DESCONOCIMIENTO", "DESCONOCE"),
                          ("RECADO_ACEPTADO", "RECADO"),
                          ("RECADO_RECHAZADO", "NORECADO"),
                          ("PAGO_PREVIO", "REPORTADO"),
                          ("TENTATIVA", "TENTATIVO")):
        if has(action):
            intent = label
            break
    categories = dict.fromkeys(CATEGORIES)
    categories.update(
        convenios=has("COMPROMISO"),
        # El almacenamiento de importes/fechas no demuestra parcialidades ni
        # reestructura: quedan no soportadas hasta adjudicación humana.
        parcialidades=None,
        pagos_condicionados=any(
            f["fields"]["accion"] == "TENTATIVA"
            and f["fields"]["condicion"] == "CONDICIONAL" for f in fragments),
        negativas=has("RECHAZO"),
        recados_aceptados=has("RECADO_ACEPTADO"),
        recados_rechazados=has("RECADO_RECHAZADO"),
        desconocimiento_titular=has("DESCONOCIMIENTO"),
        # Importe revelado por el gestor sin titular acreditado: alerta
        # asistida de posible divulgación, no violación confirmada.
        divulgacion=bool(has("IMPORTE") and role != "TITULAR"),
        cambios_interlocutor=has("TRANSFERENCIA"),
        # Dictaminación/calidad exige adjudicación: no se inventa.
        fallas_graves=None, aprobado=None, requiere_revision=None,
    )
    return {"role": role, "intent": intent, "categories": categories,
            "fragments": len(fragments),
            "origin": "RULE_ASSISTED_TEXT", "human_verified": False}


def read_corpus_partition(private: Path, partition: str) -> list[dict]:
    """Solo clave y texto: las etiquetas de gestores nunca entran."""
    path = private / "corpus" / f"{partition}.jsonl"
    if not path.is_file():
        raise L.MissingFileError(f"Falta la partición privada {partition}.jsonl")
    rows = []
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                row = json.loads(line)
                rows.append({"key": row["key"], "text": row["text"]})
    if len(rows) != EXPECTED[partition]:
        raise L.DataError(
            f"{partition}: se esperaban {EXPECTED[partition]} conversaciones "
            f"y hay {len(rows)}. No se valida con otra muestra.")
    return rows


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    os.replace(temporary, path)


def _read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def prepare_references(private: Path, partition: str, annotate,
                       rebuild: bool = False) -> dict:
    """Sella entradas y referencias asistidas antes de cualquier predicción."""
    folder = private / "evaluation" / "r76-validacion" / partition
    folder.mkdir(parents=True, exist_ok=True)
    inputs_path = folder / "inputs.jsonl"
    references_path = folder / "references.jsonl"
    seal_path = folder / "references.sha256"
    human_path = folder / "referencias_humanas.jsonl"
    rows = read_corpus_partition(private, partition)

    if not rebuild and inputs_path.is_file() and references_path.is_file() \
            and seal_path.is_file():
        if L.sha256(references_path) != seal_path.read_text(
                encoding="utf-8").strip():
            raise L.DataError(
                f"Referencias selladas de {partition} alteradas; no se "
                "reutilizan ni se regeneran sin --rehacer-referencias.")
        inputs = _read_jsonl(inputs_path)
        if [r["key"] for r in inputs] != [r["key"] for r in rows]:
            raise L.DataError(f"Entradas selladas de {partition} no coinciden "
                              "con la partición actual.")
        references = _read_jsonl(references_path)
        reused = True
    else:
        inputs = [{"key": r["key"],
                   "alias": hashlib.sha256(r["key"].encode()).hexdigest()[:16],
                   "text": r["text"]} for r in rows]
        references = []
        for index, row in enumerate(rows, 1):
            reference = reference_from_fragments(annotate(row["text"]))
            reference.update(
                key=row["key"],
                text_sha256=hashlib.sha256(row["text"].encode()).hexdigest())
            references.append(reference)
            if index % 100 == 0:
                print(f"  referencias {partition}: {index}/{len(rows)}")
        _write_jsonl(inputs_path, inputs)
        _write_jsonl(references_path, references)
        seal_path.write_text(L.sha256(references_path) + "\n", encoding="utf-8")
        reused = False

    origin = "RULE_ASSISTED_TEXT"
    human_verified = False
    if human_path.is_file():
        human = {r["key"]: r for r in _read_jsonl(human_path)}
        if set(human) == {r["key"] for r in rows} and all(
                r.get("origin") == "HUMAN_CONFIRMED"
                and r.get("human_verified") is True for r in human.values()):
            references = [dict(human[r["key"]],
                               text_sha256=hashlib.sha256(
                                   r["text"].encode()).hexdigest())
                          for r in rows]
            origin = "HUMAN_CONFIRMED"
            human_verified = True
        else:
            print(f"  AVISO: referencias_humanas.jsonl de {partition} "
                  "incompleto o sin procedencia HUMAN_CONFIRMED; se ignoran "
                  "y se usan las asistidas etiquetadas.")
    # Plantilla de adjudicación humana: claves y categorías vacías, sin textos.
    template = folder / "plantilla_adjudicacion.jsonl"
    if not template.is_file():
        _write_jsonl(template, [
            {"key": r["key"], "role": None, "intent": None,
             "categories": dict.fromkeys(CATEGORIES),
             "origin": None, "human_verified": False} for r in rows])
    return {"folder": folder, "inputs": inputs, "references": references,
            "origin": origin, "human_verified": human_verified,
            "sealed_before_predictions": True, "reused_sealed": reused,
            "references_sha256": L.sha256(references_path),
            "inputs_sha256": L.sha256(inputs_path)}


# --------------------------------------------------------------------------
# C/D. Proyección de predicciones, métricas e integración
# --------------------------------------------------------------------------

def project_prediction(output: dict, system: str) -> dict:
    result = output["result"]
    trace = output.get("trace") or {}
    intent = result.get("intent")
    quality = result.get("quality")
    categories = dict.fromkeys(CATEGORIES)
    categories["convenios"] = result.get("firm")
    categories["parcialidades"] = None  # no demostrado por slots financieros
    if intent is not None:
        categories.update(
            negativas=intent == "RECHAZO",
            recados_aceptados=intent == "RECADO",
            recados_rechazados=intent == "NORECADO",
            desconocimiento_titular=intent == "DESCONOCE")
    if quality and quality != "ERROR":
        categories.update(
            aprobado=quality.startswith("APROBADO"),
            requiere_revision=quality == "REVISAR",
            fallas_graves=quality == "FALLA_GRAVE")
    privacy_states = {}
    if system == "r76":
        privacy = trace.get("privacy") or {}
        flags = privacy.get("possible_disclosures") or []
        # Solo una posible divulgación del gestor a tercero es alerta de
        # divulgación; atribución/receptor pendientes son incertidumbre y
        # se cuentan aparte, sin relajar el control (siguen en REVISAR).
        categories["divulgacion"] = any(
            f.get("state") == "POSIBLE_DIVULGACION_DEL_GESTOR" for f in flags)
        privacy_states = dict(Counter(f.get("state") for f in flags))
        events = trace.get("events") or []
        categories["pagos_condicionados"] = any(
            e.get("coherent") and e["fields"]["accion"] == "TENTATIVA"
            and e["fields"]["condicion"] == "CONDICIONAL" for e in events)
        categories["cambios_interlocutor"] = any(
            e.get("coherent") and e["fields"]["accion"] == "TRANSFERENCIA"
            and not e.get("question") for e in events)
    else:
        privacy = output.get("privacy") or {}
        categories["divulgacion"] = bool(
            privacy.get("confirmed_disclosure")
            or privacy.get("review_required"))
    memory = trace.get("memory") or {}
    return {"role": result.get("role"), "intent": intent,
            "quality": quality, "firm": result.get("firm"),
            "categories": categories, "privacy_states": privacy_states,
            "integration_trace": result.get("integration"),
            "normative_decision": trace.get("normative_decision"),
            "source_sha256": trace.get("source"),
            "integration": {
                "events": len(trace.get("events") or []),
                "memory_plans": len(memory.get("plans") or []),
                "memory_active_plan": memory.get("active") is not None,
                "financial_memory_present": memory.get("financial") is not None,
                "resolution_present": bool(trace.get("resolution")),
                "resolution_reason": (trace.get("resolution") or {}).get("reason"),
                "closing": memory.get("closing"),
                "disagreement_with_r74_status": result.get("disagreement"),
            } if system == "r76" else None}


def confusion(truth: list, prediction: list) -> dict:
    counts = Counter(tp=0, tn=0, fp=0, fn=0, unadjudicated=0, unsupported=0)
    for expected, got in zip(truth, prediction):
        if expected is None:
            counts["unadjudicated"] += 1
        elif got is None:
            counts["unsupported"] += 1
        else:
            counts["tp" if expected and got else
                   "fn" if expected else
                   "fp" if got else "tn"] += 1
    tp, tn, fp, fn = (counts[k] for k in ("tp", "tn", "fp", "fn"))
    evaluated = tp + tn + fp + fn
    return {**counts, "evaluated": evaluated,
            "precision": round(tp / (tp + fp), 4) if tp + fp else None,
            "sensitivity": round(tp / (tp + fn), 4) if tp + fn else None,
            "accuracy": round((tp + tn) / evaluated, 4) if evaluated else None}


def summarize_system(references: list[dict], predictions: list[dict]) -> dict:
    by_key = {p["key"]: p for p in predictions}
    ordered = [by_key[r["key"]] for r in references]
    metrics = {category: confusion(
        [r["categories"].get(category) for r in references],
        [p["categories"].get(category) for p in ordered])
        for category in CATEGORIES}
    summary: dict = {"calls": len(references), "categories": metrics}
    for field in ("role", "intent"):
        pairs = [(r[field], p[field]) for r, p in zip(references, ordered)
                  if r.get(field) is not None]
        summary[field] = {
            "evaluated": len(pairs),
            "correct": sum(1 for expected, got in pairs if expected == got),
            "accuracy": (round(sum(1 for e, g in pairs if e == g) / len(pairs), 4)
                         if pairs else None),
            "unadjudicated": len(references) - len(pairs)}
    by_intent: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for reference, prediction in zip(references, ordered):
        if reference.get("intent") is not None:
            by_intent[reference["intent"]][1] += 1
            by_intent[reference["intent"]][0] += (
                prediction["intent"] == reference["intent"])
    summary["by_intent"] = {k: {"correct": v[0], "evaluated": v[1]}
                            for k, v in sorted(by_intent.items())}
    summary["quality_distribution"] = dict(sorted(Counter(
        p["quality"] for p in ordered).items(), key=lambda item: str(item[0])))
    summary["derived"] = {
        "convenios_omitidos": metrics["convenios"]["fn"],
        "compromisos_falsos": metrics["convenios"]["fp"],
        "fallas_graves_omitidas": metrics["fallas_graves"]["fn"],
        "falsos_aprobados": metrics["aprobado"]["fp"],
        "revisar_innecesarios": metrics["requiere_revision"]["fp"],
        "negativas_omitidas": metrics["negativas"]["fn"],
        "recados_aceptados_omitidos": metrics["recados_aceptados"]["fn"],
        "divulgaciones_omitidas": metrics["divulgacion"]["fn"],
    }
    seconds = [p["seconds"] for p in ordered if p.get("seconds") is not None]
    summary["timing"] = {
        "total_s": round(sum(seconds), 3) if seconds else None,
        "median_s_per_call": (round(statistics.median(seconds), 4)
                              if seconds else None),
        "mean_s_per_call": (round(statistics.fmean(seconds), 4)
                            if seconds else None)}
    return summary


def summarize_integration(predictions: list[dict]) -> dict:
    """D: lo aprendido alimenta memoria conversacional/financiera/resolución."""
    rows = [p["integration"] for p in predictions if p.get("integration")]
    if not rows:
        return {"evaluated": 0}
    total = len(rows)
    return {
        "evaluated": total,
        "with_semantic_events": sum(1 for r in rows if r["events"] > 0),
        "with_memory_plans": sum(1 for r in rows if r["memory_plans"] > 0),
        "with_active_plan": sum(1 for r in rows if r["memory_active_plan"]),
        "with_financial_memory": sum(
            1 for r in rows if r["financial_memory_present"]),
        "with_resolution": sum(1 for r in rows if r["resolution_present"]),
        "resolution_reasons": dict(Counter(
            r["resolution_reason"] for r in rows).most_common()),
        "closing_states": dict(Counter(r["closing"] for r in rows).most_common()),
        "disagreement_with_r74_status": sum(
            1 for r in rows if r["disagreement_with_r74_status"]),
        "rules_or_weights_changed": False,
    }


def compare_systems(r74: dict, r76: dict) -> dict:
    """Comparación pareada honesta; mejora solo con referencia humana."""
    deltas = {}
    for category in CATEGORIES:
        old, new = r74["categories"][category], r76["categories"][category]
        deltas[category] = {
            "evaluated": new["evaluated"],
            "fp_delta_r76_minus_r74": new["fp"] - old["fp"],
            "fn_delta_r76_minus_r74": new["fn"] - old["fn"],
            "precision_r74": old["precision"], "precision_r76": new["precision"],
            "sensitivity_r74": old["sensitivity"],
            "sensitivity_r76": new["sensitivity"]}
    return {"category_deltas": deltas,
            "intent_accuracy_r74": r74["intent"]["accuracy"],
            "intent_accuracy_r76": r76["intent"]["accuracy"],
            "role_accuracy_r74": r74["role"]["accuracy"],
            "role_accuracy_r76": r76["role"]["accuracy"]}


# --------------------------------------------------------------------------
# E. Rendimiento desde audio real (medir allí; nunca inventar cifras)
# --------------------------------------------------------------------------

def find_audios(private: Path, limit: int) -> list[Path]:
    found: list[Path] = []
    for base in (private, private.parent):
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if path.is_file() and path.suffix.lower() in AUDIO_SUFFIXES:
                found.append(path)
                if len(found) >= limit:
                    return found
    return found


def find_whisper(private: Path, root: Path) -> Path | None:
    env = os.environ.get("MRS_R76_WHISPER")
    candidates = [Path(env)] if env else []
    candidates += [private / "models" / "whisper", private / "whisper",
                   private.parent / "whisper", root / "models" / "whisper"]
    for candidate in candidates:
        if candidate.is_dir() and any(candidate.iterdir()):
            return candidate
    return None


def audio_extrapolation(seconds_per_audio: list[float],
                        durations: list[float]) -> dict:
    if not seconds_per_audio:
        return {"measured": False}
    median = statistics.median(seconds_per_audio)
    return {"measured": True, "audios_measured": len(seconds_per_audio),
            "median_s_per_audio": round(median, 3),
            "mean_s_per_audio": round(statistics.fmean(seconds_per_audio), 3),
            "median_audio_duration_s": (round(statistics.median(durations), 3)
                                        if durations else None),
            "budget_s_per_audio": TARGET_HOURS * 3600 / TARGET_AUDIOS,
            "projected_hours_for_500_at_median": round(
                median * TARGET_AUDIOS / 3600, 3),
            "target_500_in_8h_met_at_median": bool(
                median * TARGET_AUDIOS <= TARGET_HOURS * 3600),
            "extrapolation_note": ("Proyección lineal desde la mediana de la "
                                   "muestra medida; no sustituye correr los "
                                   "500 audios completos.")}


# --------------------------------------------------------------------------
# Motor real (importación perezosa: las pruebas puras no lo necesitan)
# --------------------------------------------------------------------------

class RealEngine:
    """Control r74 = integral.run sin modelo; candidato = Detector real01."""

    def __init__(self, private: Path, root: Path):
        inc = L.incremental_dir(root)
        if str(inc) not in sys.path:
            sys.path.insert(0, str(inc))
        # evaluar_reconstruccion importa `resource` (Unix); integral no, pero
        # algunos módulos del árbol sí: sustituto mínimo en Windows.
        if sys.platform.startswith("win") and "resource" not in sys.modules:
            import types
            resource = types.ModuleType("resource")
            resource.RUSAGE_SELF = 0  # type: ignore[attr-defined]
            resource.getrusage = lambda who: types.SimpleNamespace(  # type: ignore[attr-defined]
                ru_maxrss=0)
            sys.modules["resource"] = resource
        from integral import Detector, run
        from app.models.transcriptions import TranscriptionModel
        self._run = run
        self._transcription = TranscriptionModel
        self.detector = Detector(private / "models",
                                 private / "models" / "incremental" / "real01",
                                 private / "vectors")
        self.model_id = getattr(self.detector, "model_id", None)
        self.annotate = None

    def annotator(self):
        if self.annotate is None:
            from anotar_reconstruccion import annotate
            self.annotate = annotate
        return self.annotate

    def predict_both(self, text: str) -> tuple[dict, dict, float, float]:
        transcription = self._transcription(
            "audio.wav", "", text, duration_seconds=0, segments=[])
        start = time.perf_counter()
        r74 = self._run(transcription, {}, None)
        r74_s = time.perf_counter() - start
        start = time.perf_counter()
        r76 = self._run(transcription, {}, self.detector)
        r76_s = time.perf_counter() - start
        return r74, r76, r74_s, r76_s

    def transcribe_and_predict(self, audio: Path, whisper: Path) -> tuple[float, float]:
        from integral import WhisperRecognizer
        start = time.perf_counter()
        transcription, _acoustic = WhisperRecognizer(whisper).transcribe(audio)
        asr_s = time.perf_counter() - start
        start = time.perf_counter()
        self._run(transcription, {}, self.detector)
        return asr_s, time.perf_counter() - start


def peak_memory_mib() -> float | None:
    try:
        import resource
        value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(value / 1024, 1) if value else None
    except Exception:
        return None


# --------------------------------------------------------------------------
# Orquestación
# --------------------------------------------------------------------------

def evaluate_partition(private: Path, partition: str, engine,
                       limit: int | None, rebuild_references: bool) -> dict:
    prepared = prepare_references(private, partition, engine.annotator(),
                                  rebuild=rebuild_references)
    inputs, references = prepared["inputs"], prepared["references"]
    if limit:
        inputs, references = inputs[:limit], references[:limit]
    folder = prepared["folder"]
    predictions: dict[str, list[dict]] = {"r74": [], "r76": []}
    for index, row in enumerate(inputs, 1):
        r74_out, r76_out, r74_s, r76_s = engine.predict_both(row["text"])
        for system, output, seconds in (("r74", r74_out, r74_s),
                                        ("r76", r76_out, r76_s)):
            projected = project_prediction(output, system)
            projected.update(key=row["key"], seconds=round(seconds, 4))
            predictions[system].append(projected)
        if index % 100 == 0:
            print(f"  {partition}: {index}/{len(inputs)} conversaciones")
    for system in ("r74", "r76"):
        _write_jsonl(folder / f"predicciones_{system}.jsonl",
                     predictions[system])
    summaries = {system: summarize_system(references, predictions[system])
                 for system in ("r74", "r76")}
    return {
        "partition": partition, "calls": len(inputs),
        "full_partition_calls": EXPECTED[partition],
        "partial_limit_applied": bool(limit and limit < EXPECTED[partition]),
        "reference_origin": prepared["origin"],
        "human_verified": prepared["human_verified"],
        "historical_independence": False,
        "sealed_before_predictions": True,
        "references_sha256": prepared["references_sha256"],
        "inputs_sha256": prepared["inputs_sha256"],
        "systems": summaries,
        "comparison": compare_systems(summaries["r74"], summaries["r76"]),
        "integration_r76": summarize_integration(predictions["r76"]),
    }


def measure_audio(private: Path, root: Path, engine, limit: int) -> dict:
    audios = find_audios(private, limit)
    whisper = find_whisper(private, root)
    if not audios or whisper is None:
        return {"measured": False,
                "audios_found": len(audios),
                "whisper_model_found": whisper is not None,
                "note": ("No se midió rendimiento de audio: "
                         + ("no se localizaron audios reales junto al "
                            "directorio privado. " if not audios else "")
                         + ("no se localizó modelo Whisper local "
                            "(MRS_R76_WHISPER o models/whisper). "
                            if whisper is None else "")
                         + "El objetivo 500 audios/8 h sigue sin verificar; "
                           "no se inventan cifras."),
                "target_500_in_8h_verified": False}
    totals, durations = [], []
    for audio in audios:
        asr_s, semantic_s = engine.transcribe_and_predict(audio, whisper)
        totals.append(asr_s + semantic_s)
        durations.append(0.0)
        print(f"  audio {len(totals)}/{len(audios)}: "
              f"{asr_s + semantic_s:.1f} s (ASR {asr_s:.1f} + semántica "
              f"{semantic_s:.1f})")
    result = audio_extrapolation(totals, [d for d in durations if d > 0])
    result["peak_memory_mib"] = peak_memory_mib()
    result["target_500_in_8h_verified"] = bool(
        result.get("target_500_in_8h_met_at_median")
        and len(audios) >= TARGET_AUDIOS)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validación r76 sin repetir entrenamiento ni descargar MiniLM")
    parser.add_argument("--privado", type=Path,
                        help="Directorio privado entrenado (se detecta solo)")
    parser.add_argument("--limite", type=int,
                        help="Limitar conversaciones por partición (humo)")
    parser.add_argument("--rehacer-referencias", action="store_true",
                        help="Regenerar y resellar referencias asistidas")
    parser.add_argument("--audios", type=int, default=20,
                        help="Máximo de audios reales a medir (0 = omitir)")
    args = parser.parse_args(argv)
    started = time.perf_counter()
    root = L.repo_root()
    private = find_trained_private(args.privado, root)
    print(f"Directorio privado entrenado detectado: {private}")
    python_used = maybe_reexec_in_venv(private)

    report: dict = {
        "schema": "mrs-r76-validacion-1",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "training_repeated": False, "minilm_downloaded": False,
        "rules_or_weights_changed": False, "installer_generated": False,
        "python": python_used,
        "reference_limitations": (
            "Referencias automáticas RULE_ASSISTED_TEXT con "
            "human_verified=false, generadas por extractores heredados MRS "
            "que comparten familia de reglas con el control r74; historial "
            "de inspección desconocido. No acreditan independencia ni "
            "mejora funcional. Parcialidades, reestructuras, fallas graves "
            "y dictaminación quedan sin adjudicar hasta revisión humana "
            "(plantilla_adjudicacion.jsonl en cada partición privada)."),
        "improvement_demonstrated": False,
    }
    print("A. Verificando modelos, estados incrementales y respaldos…")
    report["learning_validation"] = inventory_models(private)
    report["corpus"] = L.validate_private_root(private, root)

    print("B/C/D. Referencias selladas y comparación pareada r74 vs r76…")
    engine = RealEngine(private, root)
    report["candidate_model_id"] = engine.model_id
    # Inferencia real de humo antes de la evaluación completa.
    smoke_text = read_corpus_partition(private, "VALIDATION")[0]["text"]
    _r74, smoke, _s1, _s2 = engine.predict_both(smoke_text)
    report["real_inference_smoke"] = {
        "executed": True,
        "intent": smoke["result"].get("intent"),
        "role": smoke["result"].get("role"),
        "quality": smoke["result"].get("quality"),
        "text_exposed_in_report": False}
    report["partitions"] = [
        evaluate_partition(private, partition, engine, args.limite,
                           args.rehacer_referencias)
        for partition in PARTITIONS]
    human = all(p["human_verified"] for p in report["partitions"])
    report["improvement_demonstrated"] = bool(
        human and all(
            p["comparison"]["intent_accuracy_r76"] is not None
            and p["comparison"]["intent_accuracy_r74"] is not None
            and p["comparison"]["intent_accuracy_r76"]
            > p["comparison"]["intent_accuracy_r74"]
            for p in report["partitions"]))
    if not human:
        report["improvement_note"] = (
            "Sin referencias humanas independientes no se declara mejora "
            "funcional ni se genera instalador, aunque las métricas "
            "asistidas favorezcan a un sistema.")

    print("E. Rendimiento desde audio real…")
    report["audio_performance"] = (
        measure_audio(private, root, engine, args.audios)
        if args.audios > 0 else {"measured": False,
                                  "note": "Omitido con --audios 0.",
                                  "target_500_in_8h_verified": False})
    report["peak_memory_mib"] = peak_memory_mib()
    report["elapsed_s"] = round(time.perf_counter() - started, 3)

    target = private / "informe_validacion_r76.json"
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                         encoding="utf-8")
    os.replace(temporary, target)
    print("\nValidación r76 terminada. Informe anonimizado (compartible):")
    print(target)
    for partition in report["partitions"]:
        r74, r76 = partition["systems"]["r74"], partition["systems"]["r76"]
        print(f"{partition['partition']}: {partition['calls']} llamadas, "
              f"referencia {partition['reference_origin']}; intención "
              f"r74={r74['intent']['accuracy']} r76={r76['intent']['accuracy']}; "
              f"convenios omitidos r74={r74['derived']['convenios_omitidos']} "
              f"r76={r76['derived']['convenios_omitidos']}; compromisos "
              f"falsos r74={r74['derived']['compromisos_falsos']} "
              f"r76={r76['derived']['compromisos_falsos']}.")
    print("No se repitió el entrenamiento ni se descargó MiniLM. "
          "Comparta solo informe_validacion_r76.json.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except L.LauncherError as error:
        print(f"\nDETENIDO [{error.kind}, código {error.exit_code}]: {error}",
              file=sys.stderr)
        raise SystemExit(error.exit_code)
