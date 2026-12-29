"""Modalidades de auditoría y cobertura de evaluación (cierre r78).

No contiene reglas normativas ni ponderaciones: solo describe qué datos
externos existen, qué criterios pudieron verificarse y con qué evidencia.
La ausencia de Excel o de captura manual nunca penaliza por sí misma.
"""
from __future__ import annotations

import re
import unicodedata
import zipfile
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

MODES = ("CON_EXCEL", "SIN_EXCEL", "SIN_EXCEL_MANUAL")
STATES = ("CUMPLE", "NO_CUMPLE", "NO_APLICA", "NO_VERIFICABLE",
          "EVIDENCIA_INSUFICIENTE")

# Campo canónico -> alias aceptados en captura manual / columnas conocidas.
MANUAL_FIELDS = {
    "gestor": ("gestor", "asesor", "agente"),
    "supervisor": ("supervisor", "supervisora"),
    "estatus_grabacion": ("estatus_grabacion", "estatus_original", "estatus", "dictaminacion_original"),
    "nombre_final": ("nombre_final",),
    "mora": ("mora",),
    "asignacion": ("asignacion", "pv", "producto_vencido", "pagos_vencidos"),
    "saldo_total": ("saldo_total", "saldo"),
    "pago_minimo": ("pago_minimo", "minimo"),
    "vencimiento": ("vencimiento", "fecha_vencimiento", "fecha_limite"),
    "corte": ("corte", "fecha_corte"),
    "fecha_asignacion": ("fecha_asignacion", "inicio_asignacion"),
    "campana": ("campana", "campaña", "cartera"),
    "nota_gestion": ("nota_gestion", "nota_de_gestion", "notas_gestion", "nota_del_gestor", "nota"),
    "numero_de_tarjeta": ("numero_de_tarjeta", "tarjeta", "referencia"),
    "id_llamada": ("id_llamada", "folio"),
    "fecha": ("fecha", "fecha_gestion"),
}

AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".aac",
                    ".wma", ".mp4", ".mpeg", ".mpg", ".webm", ".opus"}


def _key(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


_ALIAS = {}
for canonical, aliases in MANUAL_FIELDS.items():
    for alias in aliases:
        _ALIAS[_key(alias)] = canonical


def normalize_manual_context(data: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """Normaliza captura manual; descarta vacíos y claves desconocidas."""
    out: Dict[str, str] = {}
    for raw_key, value in (data or {}).items():
        canonical = _ALIAS.get(_key(raw_key))
        if not canonical or value is None:
            continue
        text = str(value).strip()
        if text:
            out[canonical] = text
    return out


def audit_mode(has_excel: bool, manual_context: Optional[Dict[str, Any]]) -> str:
    if has_excel:
        return "CON_EXCEL"
    if normalize_manual_context(manual_context):
        return "SIN_EXCEL_MANUAL"
    return "SIN_EXCEL"


def expand_audio_sources(sources: Iterable[Any], extract_dir: Any) -> List[Path]:
    """Expande archivos, carpetas y ZIP de audios de forma segura.

    ZIP: rechaza rutas absolutas o con ``..`` (zip-slip) y solo extrae
    extensiones de audio conocidas, sin sobrescribir archivos existentes
    con contenido distinto (sufijo numérico trazable).
    """
    extract_dir = Path(extract_dir).expanduser()
    found: List[Path] = []
    seen = set()

    def add(path: Path):
        resolved = str(path.resolve()).lower()
        if resolved not in seen:
            seen.add(resolved)
            found.append(path)

    for source in sources or []:
        path = Path(source).expanduser()
        if path.is_dir():
            for child in sorted(path.iterdir()):
                if child.is_file() and child.suffix.lower() in AUDIO_EXTENSIONS:
                    add(child)
        elif path.is_file() and path.suffix.lower() == ".zip":
            extract_dir.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(path) as archive:
                for info in archive.infolist():
                    name = info.filename.replace("\\", "/")
                    if info.is_dir() or Path(name).suffix.lower() not in AUDIO_EXTENSIONS:
                        continue
                    parts = [p for p in name.split("/") if p not in ("", ".")]
                    if not parts or ".." in parts or name.startswith("/"):
                        raise ValueError(f"Ruta insegura en ZIP: {info.filename}")
                    target = extract_dir.joinpath(*parts)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if target.exists():
                        if target.stat().st_size == info.file_size:
                            add(target)
                            continue
                        stem, suffix, n = target.stem, target.suffix, 2
                        while target.exists():
                            target = target.with_name(f"{stem}_{n}{suffix}")
                            n += 1
                    with archive.open(info) as src, open(target, "wb") as dst:
                        while True:
                            chunk = src.read(1024 * 1024)
                            if not chunk:
                                break
                            dst.write(chunk)
                    add(target)
        elif path.is_file() and path.suffix.lower() in AUDIO_EXTENSIONS:
            add(path)
        elif not path.exists():
            raise FileNotFoundError(f"No existe la fuente de audios: {path}")
    return found


def hangup_origin(metadata: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Quién termina la llamada, solo con evidencia; nunca por último hablante."""
    meta = metadata or {}
    basic = meta.get("basic_compliance") or {}
    if meta.get("explicit_holder_hangup") or basic.get("explicit_holder_hangup"):
        origin, basis = "TITULAR", "evidencia_explicita_titular"
    elif meta.get("explicit_agent_hangup") or basic.get("explicit_agent_hangup"):
        origin, basis = "GESTOR", "evidencia_explicita_gestor"
    elif meta.get("technical_cut") or basic.get("technical_cut"):
        origin, basis = "CORTE_TECNICO", "senal_tecnica"
    elif meta.get("normal_completion") or basic.get("normal_completion"):
        origin, basis = "FINALIZACION_NORMAL", "cierre_conversacional"
    else:
        origin, basis = "INDETERMINADO", "sin_evidencia_suficiente"
    return {"origin": origin, "basis": basis,
            "last_speaker_not_used": True}


_REVIEW_CAUSES = (
    ("transcripcion", ("transcrip", "asr", "sin voz", "audio", "escucha")),
    ("interlocutor_ambiguo", ("interlocutor", "titular", "tercero", "identidad")),
    ("importe_ambiguo", ("importe", "monto", "cantidad")),
    ("fecha_ambigua", ("fecha", "vencimiento", "plazo")),
    ("negociacion_ambigua", ("negociac", "convenio", "compromiso", "propuesta")),
    ("contradiccion_motores", ("contradicc", "discrepancia entre motores")),
    ("informacion_externa_insuficiente", ("excel", "relacion", "contexto externo", "sin registro")),
    ("error_tecnico", ("error", "excepcion", "fallo tecnico")),
    ("regla_no_definida", ("regla no definida", "criterio no definido", "sin criterio")),
    ("interpretacion", ("interpret", "intencion", "motivo")),
)


_CODE_CAUSES = {
    "UNCERTAIN_DISCLOSURE": "privacidad_atribucion",
    "CONTEXT_AUDIO_PRIVACY_RISK": "privacidad_atribucion",
    "HOME_WARNING_UNATTRIBUTED": "advertencia_domicilio_atribucion",
    "CONTEXT_AUDIO_HOME_WARNING": "advertencia_domicilio_atribucion",
    "CONVENIO_OUTCOME_CONFLICT": "negociacion_ambigua",
    "NEGOTIATION_INVALID_OR_UNCERTAIN": "negociacion_ambigua",
    "PAYMENT_OUTCOME_NOT_CONFIRMED": "negociacion_ambigua",
    "STATUS_INVALID": "estatus_sin_evidencia_audio",
    "CONTEXT_AUDIO_THIRD_INSUFFICIENT": "tercera_escucha_insuficiente",
    "CONTEXT_AUDIO_THIRD_FAILED": "tercera_escucha_fallida",
    "CONTEXT_AUDIO_THIRD_REQUIRED": "tercera_escucha_pendiente",
    "CONTEXT_AUDIO_UNVERIFIED": "relectura_sin_validar",
    "CONTEXT_AUDIO_CONTRADICTION": "contradiccion_entre_escuchas",
    "CONTEXT_AUDIO_PRIMARY_CONTRADICTION": "contradiccion_entre_escuchas",
    "UNIDENTIFIED_CONTACT": "interlocutor_ambiguo",
    "CONTACT_CONTRADICTION": "interlocutor_ambiguo",
}


def review_causes(classification: Optional[Dict[str, Any]],
                  metadata: Optional[Dict[str, Any]] = None) -> List[str]:
    """Causas de REVISAR: solo dudas de audio (criterio 2026-12-28)."""
    cls = classification or {}
    if cls.get("clasificacion") != "REVISAR":
        return []
    coded = []
    for finding in cls.get("decision_findings") or []:
        if not isinstance(finding, dict):
            continue
        if finding.get("severity") not in ("REVIEW", "PENDING_ALERT"):
            continue
        if finding.get("review_kind") == "NO_AUDIO":
            continue
        cause = _CODE_CAUSES.get(str(finding.get("code") or ""))
        if cause and cause not in coded:
            coded.append(cause)
    if coded:
        return coded
    text = " ".join(str(cls.get(k) or "") for k in ("motivo", "observaciones_conservadas"))
    findings = cls.get("decision_findings") or []
    text += " " + " ".join(str(f.get("code") or "") + " " +
                           " ".join(f.get("reasons") or [])
                           for f in findings if isinstance(f, dict))
    folded = _key(text).replace("_", " ")
    causes = [name for name, needles in _REVIEW_CAUSES
              if any(_key(n).replace("_", " ") in folded for n in needles)]
    return causes or ["falta_evidencia"]


def coverage_evaluation(mode: str, context: Optional[Dict[str, Any]],
                        metadata: Optional[Dict[str, Any]],
                        classification: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Cobertura por criterio con vocabulario único; no altera el puntaje."""
    ctx = context or {}
    meta = metadata or {}
    cls = classification or {}
    has_original = bool(str(ctx.get("estatus_grabacion") or "").strip())
    has_financial = any(str(ctx.get(k) or "").strip()
                        for k in ("saldo_total", "pago_minimo", "vencimiento"))
    has_mora = any(str(ctx.get(k) or "").strip() for k in ("mora", "asignacion"))
    has_note = bool(str(ctx.get("nota_gestion") or "").strip()
                    or (meta.get("management_note_validation") or {}).get("state")
                    not in (None, "", "SIN_NOTA", "NO_NOTE", "NOT_EVALUATED"))
    detected = ((meta.get("status_validation") or {}).get("detected_status")
                or meta.get("detected_status") or "")
    criteria = [
        {"criterion": "calidad_conversacional",
         "state": "CUMPLE" if cls.get("clasificacion") not in ("REVISAR", "ERROR")
                  else "EVIDENCIA_INSUFICIENTE" if cls.get("clasificacion") == "REVISAR"
                  else "NO_VERIFICABLE"},
        {"criterion": "interlocutor",
         "state": "CUMPLE" if (meta.get("contact_type") or meta.get("interlocutor"))
                  else "EVIDENCIA_INSUFICIENTE"},
        {"criterion": "dictaminacion_autonoma",
         "state": "CUMPLE" if detected else "EVIDENCIA_INSUFICIENTE",
         "detected_status": detected or None},
        {"criterion": "dictaminacion_original",
         "state": "CUMPLE" if has_original else "NO_APLICA",
         "note": None if has_original else "Sin dictaminación original no hay MAL DICTAMINADO"},
        {"criterion": "validacion_financiera",
         "state": "CUMPLE" if has_financial else "NO_VERIFICABLE"},
        {"criterion": "mora_pv_vigencia",
         "state": "CUMPLE" if has_mora else "NO_VERIFICABLE"},
        {"criterion": "nota_gestion",
         "state": "CUMPLE" if has_note else "NO_APLICA"},
        {"criterion": "relacion_excel",
         "state": ("NO_VERIFICABLE" if cls.get("missing_excel_relation")
                   or "SIN_RELACION_EXCEL" in (cls.get("not_verifiable_codes") or [])
                   else "CUMPLE" if mode == "CON_EXCEL" else "NO_APLICA")},
    ]
    # Hallazgos no-audio degradados por el criterio REVISAR quedan
    # visibles como criterios no verificables, sin penalizar al gestor.
    for code in cls.get("not_verifiable_codes") or []:
        if code == "SIN_RELACION_EXCEL":
            continue
        criteria.append({"criterion": "no_verificable_" + str(code).lower(),
                         "state": "NO_VERIFICABLE", "code": code})
    verifiable = [c for c in criteria if c["state"] != "NO_APLICA"]
    covered = [c for c in verifiable if c["state"] == "CUMPLE"]
    return {
        "mode": mode,
        "criteria": criteria,
        "coverage_pct": round(100.0 * len(covered) / len(verifiable), 1) if verifiable else None,
        "not_verifiable": [c["criterion"] for c in criteria
                           if c["state"] in ("NO_VERIFICABLE", "EVIDENCIA_INSUFICIENTE")],
        "external_absence_penalized": False,
        "review_causes": review_causes(cls, meta),
        "hangup": hangup_origin(meta),
    }
