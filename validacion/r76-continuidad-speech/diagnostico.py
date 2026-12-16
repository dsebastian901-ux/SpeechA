"""Diagnóstico estructural r76/r77 sin repetir entrenamiento.

Explica, por conversación y solo en agregados anonimizados, por qué una
llamada queda en REVISAR, por qué la calidad no cambia entre r74 y r76, qué
bloquea los convenios y qué tipo de alerta de privacidad se emitió. Solo usa
VALIDATION para diagnóstico/ajuste: RESERVED_TEST ya fue inspeccionado en
agregado y no debe usarse para ajustar el sistema.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import statistics
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lanzador as L  # noqa: E402
import validar as V  # noqa: E402

OPERATIONAL_FIELDS = (
    "fecha", "campana", "fecha_asignacion", "vencimiento", "corte", "mora",
    "pago_minimo", "saldo_total", "asignacion", "numero_de_tarjeta")
REVIEW_CAUSES = (
    "limitacion_validador_sin_contexto", "ausencia_datos_excel",
    "incertidumbre_conversacional", "bloqueo_normativo_legitimo",
    "falta_integracion_aprendizaje_calificacion",
    "error_propagacion_evidencias", "sin_bloqueo_identificado")
# Muestra humana: suficiente para estimar cada estrato de error sin revisar
# las 1,394; tope por estrato para que un estrato grande no oculte a los
# pequeños (fallas graves, compromisos falsos).
HUMAN_SAMPLE_MAX = 180
HUMAN_SAMPLE_PER_STRATUM = 30


# ---------------------------------------------------------------------------
# Análisis de los números reales ya reportados
# ---------------------------------------------------------------------------

def analyze_reported_numbers() -> dict:
    """Lectura honesta de los agregados reales de informe_validacion_r76."""
    return {
        "calls": 1394, "validation": 737, "reserved_test": 657,
        "reference_origin": "RULE_ASSISTED_TEXT", "human_verified": False,
        "improved": {
            "interlocutores_pp": round(98.2 - 92.0, 1),
            "intenciones_pp": round(65.4 - 49.1, 1),
            "negativas_correctas_delta": 54 - 5,
            "convenios_correctos_delta": 9 - 2,
            "convenios_omitidos_delta": 136 - 143},
        "worsened_or_unresolved": {
            "compromisos_falsos_delta": 5 - 0,
            "falsas_alertas_divulgacion_delta": 318 - 280,
            "revisar_delta": 0,
            "calidad_identica": True},
        "interpretation": (
            "El aprendizaje mejora comprensión (interlocutor, intención, "
            "negativas) pero casi no llega a dictaminación: convenios "
            "siguen omitiéndose por bloqueos de vínculo/términos, la "
            "privacidad mezcla atribución pendiente con posible "
            "divulgación y la calidad se copia del motor r74 salvo una "
            "ruta crítica estrecha. REVISAR idéntico no prueba que las "
            "mismas llamadas queden en REVISAR ni que no haya mejora "
            "conversacional; prueba que la puerta de calidad no consume "
            "la evidencia aprendida y que el validador corrió sin datos "
            "operativos del Excel y con duración cero."),
        "reserved_test_used_for_tuning": False,
    }


# ---------------------------------------------------------------------------
# Causas de REVISAR y de calidad idéntica (medibles por conversación)
# ---------------------------------------------------------------------------

def classify_review_causes(row: dict) -> list[str]:
    """Causas agregables de REVISAR; una llamada puede tener varias.

    ``row`` es la proyección anonimizada de una conversación: calidad de
    ambos sistemas, intención/rol aprendidos, bloqueos de convenio,
    conflicto, contexto operativo presente y duración.
    """
    causes: list[str] = []
    if row.get("quality_r76") != "REVISAR":
        return causes
    if not row.get("operational_context_present"):
        causes.append("ausencia_datos_excel")
        causes.append("limitacion_validador_sin_contexto")
    if not row.get("duration_seconds"):
        causes.append("limitacion_validador_sin_contexto")
    if row.get("intent_r76") in (None, "INCIERTO") or row.get("conflict"):
        causes.append("incertidumbre_conversacional")
    if row.get("normative_blockers"):
        causes.append("bloqueo_normativo_legitimo")
    learned_differs = (
        row.get("intent_r76") != row.get("intent_r74")
        or row.get("role_r76") != row.get("role_r74")
        or bool(row.get("firm_r76")) != bool(row.get("firm_r74")))
    if learned_differs and row.get("quality_r76") == row.get("quality_r74"):
        causes.append("falta_integracion_aprendizaje_calificacion")
    if row.get("firm_blockers") and row.get("reference_convenio"):
        causes.append("error_propagacion_evidencias")
    if not causes:
        causes.append("sin_bloqueo_identificado")
    return sorted(set(causes))


def convenio_error_causes(row: dict) -> list[str]:
    """Por qué un convenio de referencia se omitió o uno falso se afirmó."""
    causes: list[str] = []
    if row.get("reference_convenio") and not row.get("firm_r76"):
        causes.extend(row.get("firm_blockers") or ["SIN_BLOQUEO_REGISTRADO"])
        if row.get("intent_r76") == "TENTATIVO":
            causes.append("ACEPTACION_CLASIFICADA_TENTATIVA")
        if row.get("conditional"):
            causes.append("OFERTA_O_ACEPTACION_CONDICIONADA")
        if row.get("multipart_terms"):
            causes.append("PARCIALIDADES_O_REESTRUCTURA_MULTIPARTE")
    if row.get("firm_r76") and row.get("reference_convenio") is False:
        causes.append("COMPROMISO_FALSO")
        if row.get("conditional"):
            causes.append("CONDICION_NO_PROPAGADA")
        if row.get("later_retraction"):
            causes.append("RETRACTACION_POSTERIOR_NO_PROPAGADA")
    return sorted(set(causes))


def privacy_breakdown(flags: list[dict]) -> dict:
    """Separa divulgación posible de atribución/receptor pendientes.

    Solo ``POSIBLE_DIVULGACION_DEL_GESTOR`` es alerta de divulgación; los
    estados pendientes son incertidumbre de atribución y no deben contarse
    como falsas alertas ni relajarse: siguen exigiendo revisión.
    """
    states = Counter(f.get("state") for f in flags)
    return {
        "posible_divulgacion_gestor": states.get(
            "POSIBLE_DIVULGACION_DEL_GESTOR", 0),
        "atribucion_pendiente": states.get("ATRIBUCION_PENDIENTE", 0),
        "receptor_pendiente": states.get("RECEPTOR_PENDIENTE", 0),
        "otros_estados": {k: v for k, v in sorted(states.items())
                          if k not in ("POSIBLE_DIVULGACION_DEL_GESTOR",
                                       "ATRIBUCION_PENDIENTE",
                                       "RECEPTOR_PENDIENTE")},
        "controls_relaxed": False,
    }


def summarize_diagnosis(rows: list[dict]) -> dict:
    review = [r for r in rows if r.get("quality_r76") == "REVISAR"]
    causes = Counter()
    for row in review:
        causes.update(classify_review_causes(row))
    convenio = Counter()
    for row in rows:
        convenio.update(convenio_error_causes(row))
    same_quality = sum(1 for r in rows
                       if r.get("quality_r74") == r.get("quality_r76"))
    learned_differs_same_quality = sum(
        1 for r in rows
        if r.get("quality_r74") == r.get("quality_r76")
        and (r.get("intent_r74") != r.get("intent_r76")
             or r.get("role_r74") != r.get("role_r76")
             or bool(r.get("firm_r74")) != bool(r.get("firm_r76"))))
    return {
        "calls": len(rows),
        "revisar_r74": sum(1 for r in rows if r.get("quality_r74") == "REVISAR"),
        "revisar_r76": len(review),
        "revisar_both": sum(1 for r in rows
                            if r.get("quality_r74") == r.get("quality_r76") == "REVISAR"),
        "quality_identical_calls": same_quality,
        "learned_differs_but_quality_identical": learned_differs_same_quality,
        "review_causes": {cause: causes.get(cause, 0)
                          for cause in REVIEW_CAUSES},
        "convenio_error_causes": dict(sorted(convenio.items())),
        "privacy": privacy_breakdown(
            [flag for r in rows for flag in r.get("privacy_flags") or []]),
        "disagreements": {
            "intent": sum(1 for r in rows
                          if r.get("intent_r74") != r.get("intent_r76")),
            "role": sum(1 for r in rows
                        if r.get("role_r74") != r.get("role_r76")),
            "firm": sum(1 for r in rows
                        if bool(r.get("firm_r74")) != bool(r.get("firm_r76"))),
            "quality": sum(1 for r in rows
                           if r.get("quality_r74") != r.get("quality_r76")),
        },
    }


# ---------------------------------------------------------------------------
# Muestra estratificada humana (solo VALIDATION) y nueva muestra final
# ---------------------------------------------------------------------------

def error_stratum(row: dict) -> str | None:
    if row.get("reference_convenio") and not row.get("firm_r76"):
        return "convenio_omitido"
    if row.get("firm_r76") and row.get("reference_convenio") is False:
        return "compromiso_falso"
    if row.get("privacy_flags"):
        return "alerta_privacidad"
    if row.get("quality_r76") == "REVISAR":
        return "revisar"
    if (row.get("intent_r74") != row.get("intent_r76")
            or row.get("role_r74") != row.get("role_r76")):
        return "desacuerdo_versiones"
    if row.get("intent_r76") != row.get("reference_intent"):
        return "intencion_discrepante"
    return None


def stratified_human_sample(rows: list[dict],
                            max_total: int = HUMAN_SAMPLE_MAX,
                            per_stratum: int = HUMAN_SAMPLE_PER_STRATUM
                            ) -> list[dict]:
    """Determinista por hash de clave; nunca usa RESERVED_TEST."""
    strata: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        if row.get("partition") not in (None, "VALIDATION"):
            continue
        stratum = error_stratum(row)
        if stratum:
            strata[stratum].append(row)
    sample: list[dict] = []
    for stratum in sorted(strata):
        ordered = sorted(
            strata[stratum],
            key=lambda r: hashlib.sha256(
                str(r.get("key")).encode()).hexdigest())
        for row in ordered[:per_stratum]:
            if len(sample) >= max_total:
                return sample
            sample.append({"key": row.get("key"), "stratum": stratum,
                           "role": None, "intent": None,
                           "categories": dict.fromkeys(V.CATEGORIES),
                           "origin": None, "human_verified": False})
    return sample


def seal_new_final_sample(private: Path, source_label: str) -> dict:
    """Registra el mecanismo de una muestra final nueva e independiente.

    No toca RESERVED_TEST: crea el registro sellado donde Daniela colocará
    conversaciones futuras nunca inspeccionadas; sin ese archivo no se
    declara evaluación final.
    """
    folder = private / "evaluation" / "r77-muestra-final"
    folder.mkdir(parents=True, exist_ok=True)
    registry = folder / "registro_muestra_final.json"
    if not registry.is_file():
        payload = {
            "schema": "mrs-r77-muestra-final-1",
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "source": source_label,
            "reserved_test_reused": False,
            "inspected_before_sealing": False,
            "instructions": (
                "Colocar aquí conversaciones nuevas nunca inspeccionadas "
                "en muestra_final.jsonl (key/text), sellar su SHA-256 en "
                "muestra_final.sha256 antes de predecir y adjudicar con "
                "referencias humanas. RESERVED_TEST no se reutiliza para "
                "ajustar ni como muestra final."),
        }
        registry.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                            encoding="utf-8")
    sample = folder / "muestra_final.jsonl"
    seal = folder / "muestra_final.sha256"
    return {"registry_created": registry.is_file(),
            "sample_present": sample.is_file(),
            "sealed": bool(sample.is_file() and seal.is_file()
                           and L.sha256(sample) == seal.read_text(
                               encoding="utf-8").strip()),
            "reserved_test_reused": False}


# ---------------------------------------------------------------------------
# Datos operativos Excel y audio/Whisper operativos
# ---------------------------------------------------------------------------

def _normalize_header(value) -> str:
    text = str(value or "").strip().lower()
    for old, new in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"),
                     ("ú", "u"), ("ñ", "n"), (" ", "_")):
        text = text.replace(old, new)
    return text


def read_operational_excel(path: Path) -> dict[str, dict]:
    """Mapa clave -> campos operativos permitidos; sin etiquetas de gestor."""
    rows: list[dict] = []
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
    else:
        try:
            from openpyxl import load_workbook
        except ImportError as error:
            raise L.DependencyError(
                "Falta openpyxl para leer el Excel operativo; use el venv "
                "r76 o exporte el lote a CSV.") from error
        workbook = load_workbook(path, read_only=True, data_only=True)
        sheet = workbook.active
        values = sheet.iter_rows(values_only=True)
        headers = [str(h or "") for h in next(values, [])]
        rows = [dict(zip(headers, row)) for row in values]
        workbook.close()
    key_names = ("key", "clave", "id", "archivo", "audio", "grabacion",
                 "nombre_archivo")
    mapped: dict[str, dict] = {}
    for row in rows:
        normalized = {_normalize_header(k): v for k, v in row.items()}
        key = next((str(normalized[name]) for name in key_names
                    if normalized.get(name) not in (None, "")), None)
        if not key:
            continue
        operational = {field: normalized[field]
                       for field in OPERATIONAL_FIELDS
                       if normalized.get(field) not in (None, "")}
        if operational:
            mapped[key] = operational
            mapped[Path(key).stem] = operational
    return mapped


def find_operational_excel(private: Path, root: Path) -> Path | None:
    candidates: list[Path] = []
    for base in (private, private.parent, root):
        if base.is_dir():
            candidates.extend(sorted(base.glob("*.xlsx")))
            candidates.extend(sorted(base.glob("*.csv")))
    return candidates[0] if candidates else None


def find_operative_whisper(private: Path, root: Path) -> Path | None:
    """Whisper en el directorio operativo existente de Speech Analytics."""
    found = V.find_whisper(private, root)
    if found:
        return found
    env = os.environ.get("MRS_WHISPER") or os.environ.get("WHISPER_MODEL")
    if env and Path(env).exists():
        return Path(env)
    names = ("whisper", "models/whisper", "modelo_whisper", "faster-whisper",
             "small", "medium", "models/small", "models/medium")
    # Ruta operativa real reportada por Daniela: los modelos small/medium
    # viven en data/models del programa, no junto al directorio privado.
    bases = [Path(r"C:\MRS_Desarrollo\SpeechA\proyecto"
                  r"\MRS_Speech_Analytics_v3.6.19_Revision\data\models"),
             root / "proyecto" / "MRS_Speech_Analytics_v3.6.19_Revision"
             / "data" / "models",
             private, private.parent, root, root.parent]
    bases.extend(L.search_roots())
    for base in bases:
        if not base.is_dir():
            continue
        for name in names:
            candidate = base / name
            if candidate.is_dir() and any(candidate.iterdir()):
                return candidate
        try:
            children = [p for p in base.iterdir() if p.is_dir()
                        and "speech" in p.name.lower()]
        except OSError:
            children = []
        for child in children:
            for name in names:
                candidate = child / name
                if candidate.is_dir() and any(candidate.iterdir()):
                    return candidate
    return None


def select_audio_batch(folder: Path | None, private: Path,
                       limit: int) -> list[Path]:
    if folder and folder.is_dir():
        return sorted(p for p in folder.rglob("*")
                      if p.is_file()
                      and p.suffix.lower() in V.AUDIO_SUFFIXES)[:limit]
    return V.find_audios(private, limit)


def measure_audio_batch(engine, audios: list[Path], whisper: Path | None,
                        excel_rows: int) -> dict:
    if not audios or whisper is None:
        return {"measured": False, "audios_found": len(audios),
                "whisper_found": whisper is not None,
                "excel_rows_matched": excel_rows,
                "note": ("No se midió audio: falta lote real o Whisper "
                         "operativo local. No se inventan cifras."),
                "target_500_in_8h_verified": False}
    asr, semantic, totals = [], [], []
    for audio in audios:
        asr_s, semantic_s = engine.transcribe_and_predict(audio, whisper)
        asr.append(asr_s)
        semantic.append(semantic_s)
        totals.append(asr_s + semantic_s)
    result = V.audio_extrapolation(totals, [])
    result.update({
        "median_asr_s": round(statistics.median(asr), 3),
        "median_semantic_normative_s": round(statistics.median(semantic), 3),
        "excel_rows_matched": excel_rows,
        "target_500_in_8h_verified": bool(
            result.get("target_500_in_8h_met_at_median")
            and len(audios) >= V.TARGET_AUDIOS)})
    return result


# ---------------------------------------------------------------------------
# Orquestación en Windows de Daniela (solo VALIDATION)
# ---------------------------------------------------------------------------

def project_diagnostic_row(key: str, reference: dict, r74_out: dict,
                           r76_out: dict, operational: dict) -> dict:
    r74 = V.project_prediction(r74_out, "r74")
    r76 = V.project_prediction(r76_out, "r76")
    trace = r76_out.get("trace") or {}
    resolution = trace.get("resolution") or {}
    plan = None
    memory = trace.get("memory") or {}
    if memory.get("active") is not None:
        plan = memory["plans"][memory["active"]]
    return {
        "key": key, "partition": "VALIDATION",
        "quality_r74": r74["quality"], "quality_r76": r76["quality"],
        "intent_r74": r74["intent"], "intent_r76": r76["intent"],
        "role_r74": r74["role"], "role_r76": r76["role"],
        "firm_r74": r74["firm"], "firm_r76": r76["firm"],
        "reference_convenio": reference["categories"].get("convenios"),
        "reference_intent": reference.get("intent"),
        "firm_blockers": resolution.get("firm_blockers") or [],
        "conflict": bool(resolution.get("conflict")),
        "conditional": bool(plan and plan.get("conditions")),
        "multipart_terms": bool(plan and (len(plan.get("amounts") or []) > 1
                                          or len(plan.get("dates") or []) > 1)),
        "later_retraction": False,
        "privacy_flags": (trace.get("privacy") or {}).get(
            "possible_disclosures") or [],
        "operational_context_present": bool(operational),
        "duration_seconds": 0,
        "normative_blockers": [],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Diagnóstico r76/r77 sin repetir entrenamiento")
    parser.add_argument("--privado", type=Path)
    parser.add_argument("--excel", type=Path,
                        help="Excel/CSV operativo del lote (se detecta solo)")
    parser.add_argument("--audios-dir", type=Path,
                        help="Carpeta del lote real de audios")
    parser.add_argument("--audios", type=int, default=20)
    parser.add_argument("--limite", type=int)
    args = parser.parse_args(argv)
    started = time.perf_counter()
    root = L.repo_root()
    private = V.find_trained_private(args.privado, root)
    print(f"Directorio privado entrenado detectado: {private}")
    V.maybe_reexec_in_venv(private)

    excel_path = args.excel or find_operational_excel(private, root)
    operational_map = (read_operational_excel(excel_path)
                       if excel_path and excel_path.is_file() else {})
    print(f"Excel operativo: {excel_path or 'no localizado'} "
          f"({len(operational_map)} claves con datos)")

    engine = V.RealEngine(private, root)
    prepared = V.prepare_references(private, "VALIDATION", engine.annotator())
    inputs, references = prepared["inputs"], prepared["references"]
    if args.limite:
        inputs, references = inputs[:args.limite], references[:args.limite]
    rows = []
    matched_excel = 0
    for index, (row, reference) in enumerate(zip(inputs, references), 1):
        operational = operational_map.get(row["key"]) or operational_map.get(
            Path(row["key"]).stem) or {}
        matched_excel += bool(operational)
        # Con datos operativos reales cuando el Excel los trae; sin ellos se
        # reproduce el validador original y la causa queda registrada.
        from app.models.transcriptions import TranscriptionModel
        transcription = TranscriptionModel(
            "audio.wav", "", row["text"], duration_seconds=0, segments=[])
        r74_out = engine._run(transcription, operational, None)
        r76_out = engine._run(transcription, operational, engine.detector)
        rows.append(project_diagnostic_row(
            row["key"], reference, r74_out, r76_out, operational))
        if index % 100 == 0:
            print(f"  diagnóstico VALIDATION: {index}/{len(inputs)}")

    if excel_path and matched_excel == 0:
        # Nunca silencioso: las claves históricas anonimizadas no son
        # identificadores del Excel. La relación real se hace por nombre
        # de audio/checkpoint en PROBAR_R77.cmd con selector manual.
        print("AVISO: el Excel localizado relacionó CERO conversaciones "
              "históricas. No se asume que las claves anonimizadas sean "
              "identificadores del Excel; use PROBAR_R77.cmd para "
              "seleccionar el lote de audios y su Excel correspondiente.")
    sample = stratified_human_sample(rows)
    sample_path = (private / "evaluation" / "r77-diagnostico"
                   / "muestra_humana_estratificada.jsonl")
    sample_path.parent.mkdir(parents=True, exist_ok=True)
    V._write_jsonl(sample_path, sample)

    whisper = find_operative_whisper(private, root)
    audios = select_audio_batch(args.audios_dir, private, args.audios) \
        if args.audios > 0 else []
    report = {
        "schema": "mrs-r76-diagnostico-1",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "training_repeated": False, "minilm_downloaded": False,
        "rules_or_weights_changed": False, "installer_generated": False,
        "reserved_test_used_for_tuning": False,
        "reported_numbers_analysis": analyze_reported_numbers(),
        "diagnosis_validation_only": summarize_diagnosis(rows),
        "operational_excel": {
            "found": bool(excel_path), "keys_with_data": len(operational_map),
            "validation_calls_matched": matched_excel,
            "separation": ("calidad de gestión, dictaminación y comprensión "
                           "conversacional se reportan por separado; sin "
                           "Excel no se califica gestión real")},
        "human_sample": {
            "size": len(sample),
            "strata": dict(Counter(s["stratum"] for s in sample)),
            "max_total": HUMAN_SAMPLE_MAX,
            "per_stratum_cap": HUMAN_SAMPLE_PER_STRATUM,
            "template_private_only": True,
            "justification": ("Estratos de error/desacuerdo de VALIDATION "
                              "con tope por estrato; no exige revisar las "
                              "1,394 conversaciones.")},
        "new_final_sample": seal_new_final_sample(
            private, "conversaciones futuras no inspeccionadas"),
        "audio_performance": measure_audio_batch(
            engine, audios, whisper, matched_excel),
        "improvement_demonstrated": False,
        "elapsed_s": round(time.perf_counter() - started, 3),
    }
    target = private / "informe_diagnostico_r76.json"
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                         encoding="utf-8")
    os.replace(temporary, target)
    print("\nDiagnóstico terminado. Informe anonimizado (compartible):")
    print(target)
    print("Comparta solo informe_diagnostico_r76.json. La plantilla humana "
          "estratificada queda en la carpeta privada.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except L.LauncherError as error:
        print(f"\nDETENIDO [{error.kind}, código {error.exit_code}]: {error}",
              file=sys.stderr)
        raise SystemExit(error.exit_code)
