"""r80: segundo motor multipartes y reportes consistentes.

Fixtures sintéticos anonimizados; no son los 23 audios reservados ni
evidencia de exactitud del modelo ni de cierre operativo.
"""
from copy import deepcopy
from hashlib import sha256

import pytest
from openpyxl import load_workbook

from app.services.learned_rubric_facts import accepted_plan


def multipart_case():
    text = ("Gestor: ¿Me comunico con Juan Pérez? Titular: Sí, él habla. "
            "Gestor: Soy Ana de MRS de Bradescard por su tarjeta. "
            "Gestor: ¿Le parece $500 mañana y $500 el viernes? "
            "Titular: Sí, acepto.")
    offer = text.index("Gestor: ¿Le parece")
    reply = text.index("Titular: Sí, acepto")
    events = []
    for i, (lo, hi, actor, action) in enumerate([
            (offer, reply - 1, "GESTOR", "OFERTA"),
            (reply, len(text), "TITULAR", "COMPROMISO")]):
        events.append({
            "index": i, "evidence": {"start": lo, "end": hi, "quote": text[lo:hi]},
            "fields": {"actor": actor, "accion": action, "intencion": "NEGOCIAR",
                       "tiempo": "FUTURO",
                       "condicion": "PREGUNTA" if i == 0 else "NINGUNA",
                       "aceptacion": "NO_APLICA" if i == 0 else "SI",
                       "negacion": "NO"},
            "coherent": True})
    events[1].update(payment_response="ACCEPTANCE", response_to=0)

    def slots(literals):
        out, cursor = [], offer
        for literal in literals:
            lo = text.index(literal, cursor)
            out.append({"event": 0, "start": lo, "end": lo + len(literal),
                        "quote": literal})
            cursor = lo + len(literal)
        return out

    plan = {"state": "ACEPTADO", "actor": "TITULAR", "history": [0, 1],
            "conditions": [], "amounts": slots(["$500", "$500"]),
            "dates": slots(["mañana", "viernes"])}
    trace = {"source": sha256(text.encode()).hexdigest(), "events": events,
             "resolution": {"evidence": [0, 1], "intent": "FIRME",
                            "role": "TITULAR", "conflict": False,
                            "firm_blockers": []},
             "memory": {"active": 0, "plans": [plan]},
             "privacy": {"possible_disclosures": []}}
    segments = [{"text": text, "start": 0.0, "end": 120.0}]
    return text, segments, trace, plan


def test_multipart_plan_is_source_bound_fact_not_restructure_authorization():
    text, segments, trace, _ = multipart_case()
    plan = accepted_plan({"trace": trace}, text, segments,
                         {"confirmed": True}, {})
    assert plan and plan["multi_part"] and plan["installment_count"] == 2
    assert [i["amount_literal"] for i in plan["installments"]] == ["$500", "$500"]
    assert [i["date_literal"] for i in plan["installments"]] == ["mañana", "viernes"]
    assert plan["restructure_authorization_inferred"] is False
    assert "score" not in plan and "valid" not in plan


@pytest.mark.parametrize("change", ["unpaired", "duplicate_slot", "four_parts",
                                    "conditional", "later_refusal",
                                    "unconfirmed_contact", "current_schedule"])
def test_multipart_never_promoted_without_complete_evidence(change):
    text, segments, trace, plan = multipart_case()
    contact, active = {"confirmed": True}, {}
    if change == "unpaired":
        plan["dates"] = plan["dates"][:1]
    elif change == "duplicate_slot":
        plan["amounts"][1] = dict(plan["amounts"][0])
    elif change == "four_parts":
        plan["amounts"] = plan["amounts"] * 2
        plan["dates"] = plan["dates"] * 2
    elif change == "conditional":
        plan["conditions"] = [1]
    elif change == "later_refusal":
        event = deepcopy(trace["events"][-1])
        event["index"] = 2
        event["fields"]["accion"] = "RECHAZO"
        trace["events"].append(event)
    elif change == "unconfirmed_contact":
        contact["confirmed"] = False
    elif change == "current_schedule":
        active["kind"] = "SCHEDULE"
    assert accepted_plan({"trace": trace}, text, segments, contact, active) is None


def test_existing_rubric_consumes_multipart_and_charges_obligations():
    from app.models.transcriptions import TranscriptionModel
    from app.services.analytics_service import AnalyticsService as A

    text, segments, trace, _ = multipart_case()
    transcription = TranscriptionModel("fixture.wav", "", text,
                                       duration_seconds=120, segments=segments)
    context = {"fecha": "2026-12-01", "asignacion": "1PV",
               "vencimiento": "2026-12-10", "fecha_asignacion": "2026-12-01",
               "pago_minimo": 1000}
    after = A.analyze_transcription(transcription, context,
                                    _apply_local_learning=False,
                                    _learned_facts={"trace": trace})
    negotiation = after.metadata["negotiation_validation"]
    schedule = negotiation["accepted_schedule"]
    assert schedule["confirmed"] and schedule["amounts"] == [500.0, 500.0]
    assert schedule["total"] == 1000.0
    assert [d["date"] for d in schedule["dates"]] == ["2026-12-02", "2026-12-04"]
    assert schedule["restructure_authorization_inferred"] is False
    assert not negotiation["unresolved_accepted_plan"]["review_required"]
    assert after.metadata["convenio_payment_validation"]["applies"]
    assert after.metadata["status_validation"]["detected_status"] == "CONVENIO"
    ids = [p["id"] for p in after.metadata["penalties"]]
    assert len(ids) == len(set(ids))
    assert any("LUGAR" in i or "COMPROB" in i or "CONV" in i for i in ids)
    assert not after.metadata["shared_classification"]["aprobado"]


def test_holder_hangup_requires_attributed_announcement():
    from app.services.context_rules import holder_hangup_evidence

    assert holder_hangup_evidence(
        "Gestor: Buenos días. Titular: Soy yo. Voy a colgar.")
    for text in ("Gestor: Ahora le voy a colgar.",
                 "[El titular cuelga] Gestor: Bueno.",
                 "Voy a colgar.",
                 "Gestor: Dice que voy a colgar, pero sigo en la llamada.",
                 "Titular: ¿Voy a colgar? No, sigo escuchando."):
        assert not holder_hangup_evidence(text), text


def test_home_warning_resolved_only_by_independent_recipient_attribution():
    from app.services.conversation_evidence import assess_home_recovery_warning

    unresolved = assess_home_recovery_warning(
        "Se le cobre el monto total al domicilio.", mora="2PV")
    assert unresolved["review_required"] and not unresolved["confirmed"]
    assert unresolved["acoustic_voice_confirmed"] is False
    # El receptor lo refiere: no es advertencia del gestor.
    referred = assess_home_recovery_warning(
        "Titular: Me dijeron que se le cobre el monto total al domicilio.",
        mora="2PV")
    assert not referred["confirmed"] and not referred["review_required"]


def _report_item(mode, classification="REVISAR", manual=None, coverage=None):
    metadata = {
        "final_result": classification,
        "status_validation": {"valid": False, "review_required": False,
                              "detected_status": "CONVENIO",
                              "reasons": ["estatus no coincide"]},
        "audit_coverage": coverage or {
            "mode": mode, "coverage_pct": 62.5,
            "not_verifiable": ["validacion_financiera"],
            "review_causes": ["negociacion_ambigua"],
            "hangup": {"origin": "INDETERMINADO"}},
        "management_note_validation": {
            "state": "REQUIERE_VALIDACION", "note_text": "Convenio aceptado",
            "claims": [{"quote": "Convenio", "start": 0, "end": 8,
                        "result": "CITA_LOCALIZADA"}]},
        "penalty_reconciliation": {"state": "REEVALUATED_BY_EXISTING_RUBRIC",
                                   "score_before": 90, "score_after": 80,
                                   "penalty_ids_removed": ["PEN_X"],
                                   "penalty_ids_added": ["PEN_CONV_LUGARES"]},
        "normative_change_audit": {
            "before": {"quality": "REVISAR"}, "after": {"quality": "REVISAR"},
            "resolved_codes": ["STATUS_INVALID"], "added_codes": [],
            "rubric_reexecuted": True},
        "local_learned_runtime": {"status": "EXECUTED", "model_id": "fixture"},
    }
    item = {"file_name": "fixture.wav", "path": "fixture.wav",
            "status": "completado", "compliance_score": 80,
            "relation": {}, "result": {"texto": "Convenio aceptado por el titular."},
            "analytics_metadata": metadata,
            "classification": {"clasificacion": classification,
                               "audit_mode": mode, "modo": mode}}
    if manual:
        item["manual_context"] = manual
    return item


def _generate(tmp_path, items, name="reporte.xlsx"):
    from app.services.batch_report_service import BatchReportService

    out = tmp_path / "lote" / "audios"
    out.mkdir(parents=True)
    path = BatchReportService.generate_report(items, out, report_filename=name)
    return load_workbook(path)


def _rows(sheet):
    headers = [c.value for c in sheet[1]]
    return [dict(zip(headers, [c.value for c in row]))
            for row in sheet.iter_rows(min_row=2)]


def test_report_mode_b_no_excel_columns_no_mal_dictaminado(tmp_path):
    wb = _generate(tmp_path, [_report_item("SIN_EXCEL")])
    assert "SIN_RELACION_EXCEL" not in wb.sheetnames
    assert "RESUMEN_ARCHIVOS" in wb.sheetnames
    assert "AUDITORIAS_PARCIALES" in wb.sheetnames
    row = _rows(wb["RESULTADOS"])[0]
    assert "Gestor" not in row and "Estatus Excel" not in row
    assert row["Modalidad auditoría"] == "SIN_EXCEL"
    assert row["Tipo auditoría cobertura"] == "PARCIAL"
    assert row["Validación Dictamen"].startswith("NO APLICA")
    assert row["Dictaminación autónoma"] == "CONVENIO"
    assert row["Estado conciliación"] == "REEVALUATED_BY_EXISTING_RUBRIC"
    assert row["Score antes conciliación"] == 90
    assert row["Penalizaciones agregadas"] == "PEN_CONV_LUGARES"
    assert row["Códigos bloqueantes resueltos"] == "STATUS_INVALID"
    assert row["Nota gestor texto"] == "Convenio aceptado"
    assert row["Fragmento respaldo nota"].startswith("Convenio")
    summary = {r[0].value: r[1].value for r in wb["RESUMEN"].iter_rows(min_row=2)}
    assert summary["Modo de procesamiento"].startswith("Modo B")
    assert summary["Auditorías parciales por cobertura"] == 1
    assert summary["Denominador concluyente aprobación"] == 0
    assert summary["Causa REVISAR: negociacion_ambigua"] == 1


def test_report_mode_c_shows_manual_data_and_compares_original(tmp_path):
    manual = {"gestor": "Ana", "supervisor": "Luis",
              "estatus_grabacion": "NEGATIVA DE PAGO"}
    wb = _generate(tmp_path, [_report_item("SIN_EXCEL_MANUAL", manual=manual)])
    row = _rows(wb["RESULTADOS"])[0]
    assert row["Validación Dictamen"] == "MAL DICTAMINADO"
    summary = {r[0].value: r[1].value for r in wb["RESUMEN"].iter_rows(min_row=2)}
    assert summary["Modo de procesamiento"].startswith("Modo C")


def test_report_complete_coverage_separated_from_partial(tmp_path):
    complete = _report_item("SIN_EXCEL", classification="APROBADO", coverage={
        "mode": "SIN_EXCEL", "coverage_pct": 100.0, "not_verifiable": [],
        "review_causes": [], "hangup": {"origin": "INDETERMINADO"}})
    wb = _generate(tmp_path, [complete, _report_item("SIN_EXCEL")])
    assert len(_rows(wb["AUDITORIAS_COMPLETAS"])) == 1
    assert len(_rows(wb["AUDITORIAS_PARCIALES"])) == 1
    summary = {r[0].value: r[1].value for r in wb["RESUMEN"].iter_rows(min_row=2)}
    assert summary["Denominador concluyente aprobación"] == 1
    assert summary["% aprobación concluyente"] == 100.0


def test_note_alias_manual_nota_is_not_no_note():
    from types import SimpleNamespace

    from app.services.learned_batch_evidence import verify_note

    metadata = {}
    verify_note(metadata, SimpleNamespace(text="Convenio aceptado."),
                {"nota": "Convenio aceptado"})
    result = metadata["management_note_validation"]
    assert result["state"] == "SPECIALIST_NOT_EXECUTED"
    assert result["note_text"] == "Convenio aceptado"
    assert metadata["learned_financial_policy_route"][
        "learned_multi_part_promotion_supported"] is True
