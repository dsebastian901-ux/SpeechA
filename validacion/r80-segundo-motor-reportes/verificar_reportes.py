"""Verificación de exportaciones con datos sintéticos anonimizados.

Genera reporte de lote (modalidades B/C), consolidado e histórico desde
fixtures en memoria, abre los Excel y comprueba totales y separación
completa/parcial. No usa audios ni datos de clientes; no acredita
operación real.
"""
from pathlib import Path
import argparse
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
PRODUCT = ROOT / "proyecto/MRS_Speech_Analytics_v3.6.19_Revision"
sys.path.insert(0, str(PRODUCT))


def item(mode, classification="REVISAR", manual=None, complete=False):
    metadata = {
        "final_result": classification,
        "status_validation": {"valid": False, "review_required": False,
                              "detected_status": "CONVENIO",
                              "reasons": ["estatus no coincide"]},
        "audit_coverage": {
            "mode": mode,
            "coverage_pct": 100.0 if complete else 62.5,
            "not_verifiable": [] if complete else ["validacion_financiera"],
            "review_causes": [] if complete else ["negociacion_ambigua"],
            "hangup": {"origin": "INDETERMINADO"}},
        "management_note_validation": {
            "state": "REQUIERE_VALIDACION", "note_text": "Convenio aceptado",
            "claims": [{"quote": "Convenio", "start": 0, "end": 8,
                        "result": "CITA_LOCALIZADA"}]},
        "penalty_reconciliation": {"state": "REEVALUATED_BY_EXISTING_RUBRIC",
                                   "score_before": 90, "score_after": 80,
                                   "penalty_ids_removed": [],
                                   "penalty_ids_added": ["PEN_CONV_LUGARES"]},
        "normative_change_audit": {
            "before": {"quality": "REVISAR"}, "after": {"quality": "REVISAR"},
            "resolved_codes": ["STATUS_INVALID"], "added_codes": [],
            "rubric_reexecuted": True},
        "local_learned_runtime": {"status": "EXECUTED", "model_id": "fixture"},
    }
    data = {"file_name": "fixture.wav", "path": "fixture.wav",
            "status": "completado", "compliance_score": 80,
            "relation": {}, "result": {"texto": "Convenio aceptado por el titular."},
            "analytics_metadata": metadata,
            "classification": {"clasificacion": classification,
                               "audit_mode": mode, "modo": mode}}
    if manual:
        data["manual_context"] = manual
    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    from openpyxl import load_workbook

    from app.services.batch_report_service import BatchReportService
    from app.services.consolidated_report_service import _record, _call_row, CALL_HEADERS
    from app.services.historical_report_service import metrics

    checks = {}
    # Lote B: completa + parcial, sin hoja SIN_RELACION_EXCEL.
    batch_dir = args.output / "lote" / "audios"
    batch_dir.mkdir(parents=True)
    path = BatchReportService.generate_report(
        [item("SIN_EXCEL", "APROBADO", complete=True), item("SIN_EXCEL")],
        batch_dir, report_filename="Reporte_Sintetico_B.xlsx")
    wb = load_workbook(path)
    checks["lote_b_sin_hoja_sin_relacion"] = "SIN_RELACION_EXCEL" not in wb.sheetnames
    checks["lote_b_completas"] = wb["AUDITORIAS_COMPLETAS"].max_row - 1
    checks["lote_b_parciales"] = wb["AUDITORIAS_PARCIALES"].max_row - 1
    summary = {r[0].value: r[1].value for r in wb["RESUMEN"].iter_rows(min_row=2)}
    checks["lote_b_denominador_concluyente"] = summary["Denominador concluyente aprobación"]
    checks["lote_b_causa_revisar"] = summary.get("Causa REVISAR: negociacion_ambigua")
    wb.close()
    # Lote C con estatus manual: sí compara contra el original.
    path_c = BatchReportService.generate_report(
        [item("SIN_EXCEL_MANUAL",
              manual={"gestor": "Ana", "estatus_grabacion": "NEGATIVA DE PAGO"})],
        batch_dir, report_filename="Reporte_Sintetico_C.xlsx")
    wb = load_workbook(path_c)
    headers = [c.value for c in wb["RESULTADOS"][1]]
    row = dict(zip(headers, [c.value for c in wb["RESULTADOS"][2]]))
    checks["lote_c_dictamen"] = row["Validación Dictamen"]
    wb.close()
    # Consolidado: modalidad/cobertura/dictaminación en la fila.
    record = _record(item("SIN_EXCEL"),
                     {"name": "Lote fixture", "sha256": "0" * 64, "updated": None})
    call = dict(zip(CALL_HEADERS, _call_row(record)))
    checks["consolidado_modalidad"] = call["Modalidad auditoría"]
    checks["consolidado_dictaminacion"] = call["Coincidencia dictaminación"]
    checks["consolidado_fragmento_nota"] = call["Fragmento respaldo nota"]
    # Histórico: B completa no exige Excel; sin relación se cuenta aparte.
    rows = [
        {"classification": "APROBADO", "score": 90, "errors": [], "severe": False, "processing": "completado",
         "coverage": {"excel_linked": None},
         "audit_coverage": {"mode": "SIN_EXCEL", "complete_in_mode": True},
         "dictamination": {"matches": None}},
        {"classification": "SIN_RELACION_EXCEL", "score": 90, "errors": [],
         "severe": False, "processing": "completado", "coverage": {"excel_linked": False},
         "audit_coverage": {"mode": "CON_EXCEL", "complete_in_mode": False},
         "dictamination": {"matches": None}},
    ]
    result = metrics(rows)
    checks["historico_completas_en_modalidad"] = result["coverage"][
        "audit_complete_in_mode"]["available"]
    checks["historico_sin_relacion_a"] = result["without_excel_relation"]
    checks["historico_modalidad_sin_excel"] = result["no_excel_mode_calls"]

    # Criterio REVISAR 2026-12-28: hoja propia con evidencia de tercera
    # escucha y no verificables separados, fuera del denominador.
    revisar = item("CON_EXCEL")
    revisar["classification"].update({
        "decision_findings": [
            {"code": "UNCERTAIN_DISCLOSURE", "severity": "REVIEW",
             "review_kind": "DUDA_AUDIO",
             "third_listening_state": "EJECUTADA_INSUFICIENTE",
             "human_decision": "Confirmar quién dijo la frase financiera.",
             "reasons": ["frase financiera sin atribución"],
             "source_field": "privacy_validation"},
            {"code": "SIN_RELACION_EXCEL", "severity": "NO_VERIFICABLE",
             "review_kind": "NO_AUDIO",
             "reasons": ["relación no verificable"],
             "source_field": "base_classification"}],
        "not_verifiable_codes": ["SIN_RELACION_EXCEL"]})
    revisar["analytics_metadata"]["context_audio_validation"] = {
        "present": True, "valid": True,
        "readings": [{"attempt": 3, "purpose": "safety", "start": 10,
                      "end": 40, "text": "su saldo es", "error": ""}]}
    path_r = BatchReportService.generate_report(
        [revisar], batch_dir, report_filename="Reporte_Sintetico_REVISAR.xlsx")
    wb = load_workbook(path_r)
    headers = [c.value for c in wb["REVISION_PENDIENTE"][1]]
    row = dict(zip(headers, [c.value for c in wb["REVISION_PENDIENTE"][2]]))
    checks["revisar_tipo_duda"] = row["Tipo de duda"]
    checks["revisar_estado_tercera"] = row["Estado tercera escucha"]
    checks["revisar_pasadas"] = "su saldo es" in row["Qué se entendió en cada pasada"]
    checks["no_verificables_filas"] = wb["NO_VERIFICABLES"].max_row - 1
    summary = {r[0].value: r[1].value for r in wb["RESUMEN"].iter_rows(min_row=2)}
    checks["revisar_denominador"] = summary["Denominador concluyente aprobación"]
    wb.close()

    expected = {
        "lote_b_sin_hoja_sin_relacion": True, "lote_b_completas": 1,
        "lote_b_parciales": 1, "lote_b_denominador_concluyente": 1,
        "lote_b_causa_revisar": 1, "lote_c_dictamen": "MAL DICTAMINADO",
        "consolidado_modalidad": "SIN_EXCEL",
        "consolidado_dictaminacion": "NO APLICA — SIN DICTAMINACIÓN ORIGINAL",
        "consolidado_fragmento_nota": "Convenio",
        "historico_completas_en_modalidad": 1, "historico_sin_relacion_a": 1,
        "historico_modalidad_sin_excel": 1,
        "revisar_tipo_duda": "DUDA_AUDIO",
        "revisar_estado_tercera": "EJECUTADA_INSUFICIENTE",
        "revisar_pasadas": True, "no_verificables_filas": 1,
        "revisar_denominador": 0,
    }
    checks["ok"] = checks == expected
    (args.output / "VERIFICACION_REPORTES.json").write_text(
        json.dumps({"checks": checks, "expected": expected,
                    "synthetic_only": True,
                    "operational_closure": False},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(checks, ensure_ascii=False, indent=2))
    return 0 if checks["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
