import zipfile

import pytest

from app.services.audit_context import (
    audit_mode, coverage_evaluation, expand_audio_sources, hangup_origin,
    normalize_manual_context, review_causes)
from app.services.batch_service import BatchService


def test_modes_and_manual_aliases():
    assert audit_mode(True, {}) == "CON_EXCEL"
    assert audit_mode(False, {}) == "SIN_EXCEL"
    assert audit_mode(False, {"PV": "2", "saldo": "1000"}) == "SIN_EXCEL_MANUAL"
    ctx = normalize_manual_context(
        {"Asesor": "Ana", "estatus_original": "CONVENIO", "inventado": "x", "mora": " "})
    assert ctx == {"gestor": "Ana", "estatus_grabacion": "CONVENIO"}


def test_zip_sources_safe_and_folder(tmp_path):
    folder = tmp_path / "audios"; folder.mkdir()
    (folder / "a.wav").write_bytes(b"a")
    (folder / "nota.txt").write_text("x")
    zpath = tmp_path / "lote.zip"
    with zipfile.ZipFile(zpath, "w") as z:
        z.writestr("sub/b.mp3", b"b")
        z.writestr("c.txt", "x")
    files = expand_audio_sources([folder, zpath], tmp_path / "extraidos")
    assert [f.name for f in files] == ["a.wav", "b.mp3"]
    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as z:
        z.writestr("../fuera.wav", b"x")
    with pytest.raises(ValueError):
        expand_audio_sources([evil], tmp_path / "extraidos2")


def test_coverage_without_excel_never_penalizes_absence():
    cov = coverage_evaluation(
        "SIN_EXCEL", {}, {"contact_type": "TITULAR",
                           "status_validation": {"detected_status": "CONVENIO"}},
        {"clasificacion": "APROBADO"})
    states = {c["criterion"]: c["state"] for c in cov["criteria"]}
    assert states["relacion_excel"] == "NO_APLICA"
    assert states["dictaminacion_original"] == "NO_APLICA"
    assert states["validacion_financiera"] == "NO_VERIFICABLE"
    assert cov["external_absence_penalized"] is False
    assert 0 < cov["coverage_pct"] < 100


def test_coverage_manual_financial_and_original():
    cov = coverage_evaluation(
        "SIN_EXCEL_MANUAL",
        {"estatus_grabacion": "CONVENIO", "saldo_total": "10", "asignacion": "2"},
        {"contact_type": "TITULAR",
         "status_validation": {"detected_status": "CONVENIO"}},
        {"clasificacion": "APROBADO"})
    states = {c["criterion"]: c["state"] for c in cov["criteria"]}
    assert states["validacion_financiera"] == "CUMPLE"
    assert states["mora_pv_vigencia"] == "CUMPLE"
    assert states["dictaminacion_original"] == "CUMPLE"


def test_hangup_never_from_last_speaker():
    assert hangup_origin({"last_speaker": "TITULAR"})["origin"] == "INDETERMINADO"
    assert hangup_origin({"explicit_holder_hangup": True})["origin"] == "TITULAR"
    assert hangup_origin({"explicit_agent_hangup": True})["origin"] == "GESTOR"


def test_review_causes_classified():
    causes = review_causes({"clasificacion": "REVISAR",
                            "motivo": "importe ambiguo y fecha de vencimiento dudosa"})
    assert "importe_ambiguo" in causes and "fecha_ambigua" in causes
    assert review_causes({"clasificacion": "APROBADO", "motivo": "x"}) == []


def test_batch_manual_context_mode_and_sources(tmp_path):
    audio = tmp_path / "uno.wav"; audio.write_bytes(b"x")
    batch = BatchService()
    files = batch.add_audio_sources([audio], tmp_path / "ext")
    assert [f.name for f in files] == ["uno.wav"]
    assert batch.audit_mode() == "SIN_EXCEL"
    batch.set_manual_context({"supervisor": "Luis"},
                             per_audio={"uno.wav": {"PV": "1", "pago_minimo": "500"}})
    assert batch.audit_mode() == "SIN_EXCEL_MANUAL"
    ctx = batch.manual_context_for(batch.items[0])
    assert ctx["supervisor"] == "Luis" and ctx["asignacion"] == "1"
    assert batch._runtime_context()["mode"] == "SIN_EXCEL_MANUAL"
