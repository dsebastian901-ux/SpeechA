"""Ablación segundo motor + recuperación REVISAR (r78, casos sintéticos)."""
import pytest

from app.services.ablation_review import (
    CASES, CONFIGS, RECOVERY_MECHANISMS, classify_negotiation, compare_note,
    hangup, recover_review, run_ablation, run_case, run_conversational,
)

BY_ID = {c["id"]: c for c in CASES}


@pytest.fixture(scope="module")
def ablation():
    return run_ablation()


def test_ablation_covers_required_cases_and_configs(ablation):
    assert set(ablation["metrics"]) == set(CONFIGS)
    for required in ("convenio_aceptado", "contrapropuesta_cantidad",
                     "contrapropuesta_fecha", "negativa", "recado_aceptado",
                     "titular_cuelga", "gestor_cuelga", "cuelga_indeterminado",
                     "importe_eliptico_contexto", "fecha_complementaria_contexto",
                     "importe_ambiguo_sin_contexto", "contradiccion_motores",
                     "convenio_fuera_de_plazo"):
        assert required in BY_ID
    assert ablation["fragment_evidence_simulated"] is True
    assert ablation["detector_onnx_executed"] is False


def test_ablation_no_false_approvals_and_integration_improves(ablation):
    m = ablation["metrics"]
    for config in CONFIGS:
        assert m[config]["cases"] == len(CASES)
        assert m[config]["false_approvals"] == 0
        assert m[config]["ms_per_case"] > 0
    # La integración determina más resultados que cada motor por separado y
    # el fragmento (simulado) solo resuelve lo que C dejó en REVISAR.
    assert m["C_INTEGRACION"]["outcome_matches"] > \
        m["A_NORMATIVO"]["outcome_matches"]
    assert m["C_INTEGRACION"]["outcome_matches"] >= \
        m["B_CONVERSACIONAL"]["outcome_matches"]
    assert m["D_INTEGRACION_FRAGMENTO_SIMULADO"]["revisar"] < \
        m["C_INTEGRACION"]["revisar"]


def test_counterproposal_is_not_rejection():
    for case_id in ("contrapropuesta_cantidad", "contrapropuesta_fecha"):
        case = BY_ID[case_id]
        assert classify_negotiation(case["events"])["state"] == "CONTRAPROPUESTA"
        assert run_conversational(case)["outcome"] == "CONTRAPROPUESTA"


def test_negotiation_sequence_states():
    assert classify_negotiation(BY_ID["convenio_aceptado"]["events"])["state"] \
        == "COMPROMISO"
    assert classify_negotiation(BY_ID["negativa"]["events"])["state"] == "RECHAZO"
    steps = [s["step"] for s in
             classify_negotiation(BY_ID["convenio_aceptado"]["events"])["sequence"]]
    assert steps == ["PROPUESTA", "ACEPTACION_Y_COMPROMISO"]


def test_contradiction_stays_revisar_until_fragment():
    results = run_case(BY_ID["contradiccion_motores"])
    assert results["A_NORMATIVO"]["outcome"] == "NEGATIVA"
    assert results["B_CONVERSACIONAL"]["outcome"] == "CONVENIO"
    assert results["C_INTEGRACION"]["revisar"] is True
    assert results["C_INTEGRACION"]["approved"] is False
    d = results["D_INTEGRACION_FRAGMENTO_SIMULADO"]
    assert d["outcome"] == "NEGATIVA" and d["fragment_simulated"] is True


def test_ambiguous_amount_needs_fragment():
    results = run_case(BY_ID["importe_ambiguo_sin_contexto"])
    assert results["B_CONVERSACIONAL"]["revisar"] is True
    assert results["C_INTEGRACION"]["revisar"] is True
    assert results["D_INTEGRACION_FRAGMENTO_SIMULADO"]["outcome"] == "CONVENIO"


def test_out_of_window_agreement_keeps_dictamination_grave_failure():
    c = run_case(BY_ID["convenio_fuera_de_plazo"])["C_INTEGRACION"]
    assert c["outcome"] == "CONVENIO"          # dictaminación conservada
    assert c["quality"] == "FALLA_GRAVE"       # falla grave, no aprobación
    assert c["approved"] is False and c["revisar"] is False
    assert c["detail"]["grave"]["code"] == "AGREEMENT_AFTER_DUE_DATE"


@pytest.mark.parametrize("meta,outcome", [
    ({"explicit_holder_hangup": True}, "TITULAR_CUELGA"),
    ({"explicit_agent_hangup": True}, "GESTOR_CUELGA"),
    ({"technical_cut": True}, "CORTE_TECNICO"),
    ({"normal_completion": True}, "FINALIZACION_NORMAL"),
    ({}, "INDETERMINADO"),
    ({"last_speaker": "TITULAR"}, "INDETERMINADO"),  # nunca último hablante
])
def test_hangup_only_with_evidence(meta, outcome):
    result = hangup(meta)
    assert result["outcome"] == outcome
    assert result["last_speaker_not_used"] is True


def test_indeterminate_hangup_stays_revisar():
    c = run_case(BY_ID["cuelga_indeterminado"])["C_INTEGRACION"]
    assert c["outcome"] == "INDETERMINADO" and c["revisar"] is True


def test_note_absent_not_penalized_and_discrepancy_documented():
    absent = compare_note(None, "CONVENIO", "CONVENIO")
    assert absent["state"] == "SIN NOTA DISPONIBLE"
    assert absent["penalized"] is False and absent["discrepancy"] is False
    assert compare_note("  ", "NEGATIVA")["state"] == "SIN NOTA DISPONIBLE"
    clash = compare_note("Cliente aceptó convenio de pago", "NEGATIVA",
                         "NEGATIVA DE PAGO")
    assert clash["discrepancy"] is True and clash["evidence"]
    assert clash["classification_authority"] is False
    agree = compare_note("Se dejó recado con familiar", "RECADO",
                         "MENSAJE CON FAMILIAR")
    assert agree["discrepancy"] is False


@pytest.mark.parametrize("cause", sorted(RECOVERY_MECHANISMS))
def test_recovery_without_evidence_stays_revisar(cause):
    result = recover_review(cause, {})
    assert result["state"] == "REVISAR"
    assert result["missing"] and result["rules_relaxed"] is False
    assert result["mechanism"] and result["cost"]


def test_recovery_with_sufficient_evidence():
    ok = recover_review("convenio", {
        "amount_unique": True, "date_unique": True, "acceptance_bound": True,
        "no_conditions": True, "no_contradictions": True})
    assert ok["state"] == "RESUELTO" and ok["automatic"] is True
    # Motivo supuesto sin sondeo no se recupera.
    assert recover_review("motivo", {"motive_answered_by_holder": True})["state"] \
        == "REVISAR"
    # Contradicción y finalización nunca son automáticas sin fragmento/evidencia.
    assert recover_review("contradiccion", {})["automatic"] is False
    frag = recover_review("importe", {"focal_fragment_reevaluated": True,
                                      "fragment_supports_single_outcome": True})
    assert frag["state"] == "RESUELTO"
    assert recover_review("causa_inventada", {})["state"] == "REVISAR"
