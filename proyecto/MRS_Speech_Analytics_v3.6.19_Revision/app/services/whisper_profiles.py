"""Perfiles Whisper comparables, sin cambiar el comportamiento por defecto.

El perfil ``actual`` reproduce exactamente la llamada histórica. Los
candidatos solo se usan cuando se piden explícitamente (laboratorio o
configuración futura autorizada tras medir en la Windows de Danny) y su
identidad viaja en el resultado para no mezclar checkpoints.
"""
from __future__ import annotations

import hashlib
import inspect
import json

PROFILES = {
    # Llamada histórica: beam 5, VAD 700/200, sin timestamps por palabra,
    # temperatura no especificada (escalera de respaldo de faster-whisper).
    "actual": {
        "beam_size": 5,
        "vad_filter": True,
        "vad_parameters": {"min_silence_duration_ms": 700, "speech_pad_ms": 200},
        "word_timestamps": False,
        "condition_on_previous_text": False,
        "extra": {},
    },
    # Calidad: timestamps por palabra para atribución/evidencia, temperatura
    # fija 0 (sin reintentos con temperatura creciente que pueden alucinar),
    # VAD con más colchón para no recortar inicios/finales de palabra y
    # umbral de silencio anti-alucinación si la versión instalada lo soporta.
    "calidad": {
        "beam_size": 5,
        "vad_filter": True,
        "vad_parameters": {"min_silence_duration_ms": 500, "speech_pad_ms": 300},
        "word_timestamps": True,
        "condition_on_previous_text": False,
        "extra": {"temperature": 0, "hallucination_silence_threshold": 2.0},
    },
    # Rendimiento: beam 3 y temperatura fija 0 (sin escalera de respaldo).
    # Puede perder exactitud en segmentos difíciles: solo candidato a medir.
    "rendimiento": {
        "beam_size": 3,
        "vad_filter": True,
        "vad_parameters": {"min_silence_duration_ms": 700, "speech_pad_ms": 200},
        "word_timestamps": False,
        "condition_on_previous_text": False,
        "extra": {"temperature": 0},
    },
}


def get_profile(name):
    if name not in PROFILES:
        raise ValueError(f"Perfil Whisper desconocido: {name!r}. "
                         f"Disponibles: {', '.join(sorted(PROFILES))}")
    profile = dict(PROFILES[name])
    profile["extra"] = dict(profile["extra"])
    profile["vad_parameters"] = dict(profile["vad_parameters"])
    return profile


def profile_identity(name):
    """Identidad estable de la configuración para checkpoints/resultados."""
    payload = json.dumps({"profile": name, **get_profile(name)},
                         sort_keys=True, ensure_ascii=False)
    return {"profile": name,
            "sha256": hashlib.sha256(payload.encode("utf-8")).hexdigest()}


def supported_extra(model, extra):
    """Solo pasa kwargs que la versión instalada de faster-whisper acepta.

    Devuelve (kwargs, omitidos): un parámetro no soportado se declara,
    nunca rompe la transcripción ni se finge aplicado.
    """
    if not extra:
        return {}, []
    try:
        params = inspect.signature(model.transcribe).parameters
    except (TypeError, ValueError):
        return {}, sorted(extra)
    if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
        return dict(extra), []
    accepted = {k: v for k, v in extra.items() if k in params}
    omitted = sorted(k for k in extra if k not in params)
    return accepted, omitted
