"""Perfiles Whisper: defecto intacto, candidatos solo explícitos."""
from types import SimpleNamespace

import pytest

from app.services.whisper_profiles import (
    PROFILES, get_profile, profile_identity, supported_extra)
from app.services.whisper_service import WhisperService


def test_actual_profile_reproduces_historical_call():
    profile = get_profile("actual")
    assert profile["beam_size"] == 5
    assert profile["vad_parameters"] == {
        "min_silence_duration_ms": 700, "speech_pad_ms": 200}
    assert profile["word_timestamps"] is False
    assert profile["condition_on_previous_text"] is False
    assert profile["extra"] == {}


def test_candidates_are_distinct_and_identified():
    identities = {profile_identity(name)["sha256"] for name in PROFILES}
    assert len(identities) == len(PROFILES)
    assert get_profile("calidad")["word_timestamps"] is True
    assert get_profile("calidad")["extra"]["temperature"] == 0
    assert get_profile("rendimiento")["beam_size"] == 3
    with pytest.raises(ValueError):
        get_profile("inventado")


def test_supported_extra_filters_by_installed_api():
    class Model:
        def transcribe(self, audio, temperature=0):
            return None
    accepted, omitted = supported_extra(
        Model(), {"temperature": 0, "hallucination_silence_threshold": 2.0})
    assert accepted == {"temperature": 0}
    assert omitted == ["hallucination_silence_threshold"]


def test_primary_segments_preserve_confidence():
    segment = SimpleNamespace(
        id=0, start=0.0, end=2.0, text=" hola ", avg_logprob=-0.4,
        no_speech_prob=0.01, compression_ratio=1.2, temperature=0.0,
        words=[])
    rows = WhisperService._consume_segments([segment], include_words=False)
    assert rows[0]["avg_logprob"] == -0.4
    assert rows[0]["no_speech_prob"] == 0.01
    assert rows[0]["compression_ratio"] == 1.2
    assert rows[0]["temperature"] == 0.0


def test_run_transcription_without_profile_keeps_historical_kwargs():
    captured = {}

    class Model:
        def transcribe(self, path, **kwargs):
            captured.update(kwargs)
            return iter([]), SimpleNamespace(duration=1.0, language="es",
                                             language_probability=1.0)
    service = WhisperService()
    service._model = Model()
    service._run_transcription(path="a.wav", language="es", beam_size=5,
                               vad_filter=True, word_timestamps=False)
    assert captured["beam_size"] == 5
    assert captured["vad_parameters"] == {
        "min_silence_duration_ms": 700, "speech_pad_ms": 200}
    assert captured["condition_on_previous_text"] is False
    assert "temperature" not in captured


def test_run_transcription_with_quality_profile_passes_supported_extra():
    captured = {}

    class Model:
        def transcribe(self, path, temperature=None,
                       hallucination_silence_threshold=None, **kwargs):
            captured.update(kwargs)
            captured["temperature"] = temperature
            captured["hallucination_silence_threshold"] = (
                hallucination_silence_threshold)
            return iter([]), SimpleNamespace(duration=1.0, language="es",
                                             language_probability=1.0)
    service = WhisperService()
    service._model = Model()
    service._run_transcription(
        path="a.wav", language="es", beam_size=5, vad_filter=True,
        word_timestamps=True, profile_config=get_profile("calidad"))
    assert captured["temperature"] == 0
    assert captured["hallucination_silence_threshold"] == 2.0
    assert captured["vad_parameters"]["speech_pad_ms"] == 300
    assert captured["word_timestamps"] is True
