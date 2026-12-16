"""Pruebas r77: diagnóstico, integración efectiva, convenios y privacidad."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import diagnostico as D
import validar as V


def row(**overrides):
    base = {
        "key": "k1", "partition": "VALIDATION",
        "quality_r74": "REVISAR", "quality_r76": "REVISAR",
        "intent_r74": "INCIERTO", "intent_r76": "FIRME",
        "role_r74": "DESCONOCIDO", "role_r76": "TITULAR",
        "firm_r74": False, "firm_r76": True,
        "reference_convenio": True, "reference_intent": "FIRME",
        "firm_blockers": [], "conflict": False, "conditional": False,
        "multipart_terms": False, "later_retraction": False,
        "privacy_flags": [], "operational_context_present": False,
        "duration_seconds": 0, "normative_blockers": [],
    }
    base.update(overrides)
    return base


class ReportedNumbersTests(unittest.TestCase):
    def test_analysis_is_honest(self):
        analysis = D.analyze_reported_numbers()
        self.assertEqual(analysis["calls"], 1394)
        self.assertEqual(analysis["improved"]["intenciones_pp"], 16.3)
        self.assertEqual(
            analysis["worsened_or_unresolved"]["revisar_delta"], 0)
        self.assertFalse(analysis["reserved_test_used_for_tuning"])
        self.assertFalse(analysis["human_verified"])


class ReviewCauseTests(unittest.TestCase):
    def test_validator_and_integration_causes(self):
        causes = D.classify_review_causes(row())
        self.assertIn("ausencia_datos_excel", causes)
        self.assertIn("limitacion_validador_sin_contexto", causes)
        self.assertIn("falta_integracion_aprendizaje_calificacion", causes)

    def test_normative_blocker_and_uncertainty(self):
        causes = D.classify_review_causes(row(
            operational_context_present=True, duration_seconds=120,
            intent_r76="INCIERTO", intent_r74="INCIERTO",
            role_r76="DESCONOCIDO", firm_r76=False,
            normative_blockers=["PEN003"]))
        self.assertIn("bloqueo_normativo_legitimo", causes)
        self.assertIn("incertidumbre_conversacional", causes)
        self.assertNotIn("ausencia_datos_excel", causes)

    def test_no_review_no_causes(self):
        self.assertEqual(D.classify_review_causes(
            row(quality_r76="APROBADO")), [])

    def test_summary_counts_identical_quality(self):
        summary = D.summarize_diagnosis([row(), row(key="k2")])
        self.assertEqual(summary["revisar_r76"], 2)
        self.assertEqual(summary["quality_identical_calls"], 2)
        self.assertEqual(
            summary["learned_differs_but_quality_identical"], 2)


class ConvenioCauseTests(unittest.TestCase):
    def test_omitted_multipart_conditional(self):
        causes = D.convenio_error_causes(row(
            firm_r76=False, intent_r76="TENTATIVO", conditional=True,
            multipart_terms=True,
            firm_blockers=["CONDICIONES_PENDIENTES"]))
        self.assertIn("PARCIALIDADES_O_REESTRUCTURA_MULTIPARTE", causes)
        self.assertIn("ACEPTACION_CLASIFICADA_TENTATIVA", causes)

    def test_false_commitment(self):
        causes = D.convenio_error_causes(row(
            reference_convenio=False, conditional=True))
        self.assertIn("COMPROMISO_FALSO", causes)
        self.assertIn("CONDICION_NO_PROPAGADA", causes)


class PrivacyTests(unittest.TestCase):
    def test_pending_is_not_disclosure_alert(self):
        breakdown = D.privacy_breakdown([
            {"state": "POSIBLE_DIVULGACION_DEL_GESTOR"},
            {"state": "ATRIBUCION_PENDIENTE"},
            {"state": "RECEPTOR_PENDIENTE"}])
        self.assertEqual(breakdown["posible_divulgacion_gestor"], 1)
        self.assertEqual(breakdown["atribucion_pendiente"], 1)
        self.assertFalse(breakdown["controls_relaxed"])

    def test_projection_counts_only_real_possible_disclosure(self):
        output = {"result": {"intent": "FIRME", "quality": "REVISAR",
                             "role": "TITULAR", "firm": True},
                  "trace": {"privacy": {"possible_disclosures": [
                      {"state": "ATRIBUCION_PENDIENTE"}]},
                            "events": [], "memory": {}, "resolution": {}}}
        projected = V.project_prediction(output, "r76")
        self.assertFalse(projected["categories"]["divulgacion"])
        self.assertEqual(projected["privacy_states"],
                         {"ATRIBUCION_PENDIENTE": 1})
        output["trace"]["privacy"]["possible_disclosures"] = [
            {"state": "POSIBLE_DIVULGACION_DEL_GESTOR"}]
        projected = V.project_prediction(output, "r76")
        self.assertTrue(projected["categories"]["divulgacion"])


class HumanSampleTests(unittest.TestCase):
    def test_stratified_only_validation_and_capped(self):
        rows = [row(key=f"v{i}", firm_r76=False) for i in range(80)]
        rows += [row(key=f"r{i}", partition="RESERVED_TEST",
                     firm_r76=False) for i in range(80)]
        sample = D.stratified_human_sample(rows)
        self.assertLessEqual(len(sample), D.HUMAN_SAMPLE_PER_STRATUM)
        self.assertTrue(all(s["key"].startswith("v") for s in sample))
        self.assertTrue(all(s["human_verified"] is False for s in sample))

    def test_new_final_sample_registry(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = D.seal_new_final_sample(Path(tmp), "futuras")
            self.assertTrue(result["registry_created"])
            self.assertFalse(result["sample_present"])
            self.assertFalse(result["reserved_test_reused"])


class OperationalExcelTests(unittest.TestCase):
    def test_csv_operational_fields_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "lote.csv"
            path.write_text(
                "clave,fecha,mora,saldo_total,estatus_gestor\n"
                "audio1,2026-12-16,2,5000,CONVENIO\n", encoding="utf-8")
            mapped = D.read_operational_excel(path)
            self.assertEqual(mapped["audio1"]["mora"], "2")
            self.assertNotIn("estatus_gestor", mapped["audio1"])


class CmdTests(unittest.TestCase):
    def test_cmd_double_click_pause_and_no_training(self):
        cmd = (Path(__file__).resolve().parents[2]
               / "DIAGNOSTICAR_R76.cmd").read_text(encoding="utf-8")
        self.assertIn("diagnostico.py", cmd)
        self.assertIn("pause", cmd)
        self.assertIn("No repite el entrenamiento", cmd)
        self.assertIn("RESERVED_TEST no se usa para ajustar", cmd)


if __name__ == "__main__":
    unittest.main()
