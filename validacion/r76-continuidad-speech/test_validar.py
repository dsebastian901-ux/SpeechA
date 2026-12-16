"""Pruebas de la validación r76 con fixtures propios, sin datos reales."""
import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import lanzador as L
import validar as V


def fragment(actor, accion, condicion="NINGUNA"):
    return {"fields": {"actor": actor, "intencion": "NEGOCIAR",
                       "accion": accion, "tiempo": "FUTURO",
                       "condicion": condicion,
                       "aceptacion": "SI" if accion == "COMPROMISO" else "NO",
                       "negacion": "SI" if accion == "RECHAZO" else "NO"},
            "origin": "RULE_ASSISTED_TEXT", "human_verified": False}


def fake_output(system, intent="FIRME", quality="APROBADO", firm=True):
    output = {"result": {"role": "TITULAR", "intent": intent,
                         "quality": quality, "firm": firm,
                         "disagreement": system == "r76"}}
    if system == "r76":
        output["trace"] = {
            "events": [{"coherent": True, "question": False,
                        "fields": {"accion": "COMPROMISO",
                                   "condicion": "NINGUNA"}}],
            "privacy": {"possible_disclosures": []},
            "memory": {"plans": [{"state": "ACEPTADO"}], "active": 0,
                       "financial": {"slots": 2}, "closing": "ACEPTADO"},
            "resolution": {"reason": "ACEPTACION_CON_TERMINOS"}}
    else:
        output["privacy"] = {"confirmed_disclosure": False,
                             "review_required": False}
    return output


class FakeEngine:
    model_id = "fixture"

    def annotator(self):
        return lambda text: [fragment("TITULAR", "COMPROMISO")]

    def predict_both(self, text):
        return (fake_output("r74", intent="TENTATIVO", firm=False),
                fake_output("r76"), 0.01, 0.02)


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows),
                    encoding="utf-8")


def make_private(base: Path, validation=3, reserved=2) -> Path:
    private = base / "mrs-r76-privado"
    for name, count in (("DEVELOPMENT", 2), ("VALIDATION", validation),
                        ("RESERVED_TEST", reserved)):
        write_jsonl(private / "corpus" / f"{name}.jsonl", [
            {"key": f"{name}-{i}", "text": f"texto fixture {name} {i}",
             "etiqueta_gestor": "NO_DEBE_ENTRAR"} for i in range(count)])
    write_jsonl(private / "annotations" / "training.jsonl", [
        {"key": "DEVELOPMENT-0", "human_verified": False,
         "origin": "RULE_ASSISTED_TEXT", "part": "DEVELOPMENT"}])
    heads = private / "models" / "heads"
    heads.mkdir(parents=True)
    records = []
    for name in ("media", "secuencia", "contraste"):
        records.append({"name": name})
        with zipfile.ZipFile(heads / f"{name}.pt", "w") as bundle:
            bundle.writestr("archive/data.pkl", b"fixture")
        (heads / f"{name}.onnx").write_bytes(b"onnx")
        (heads / f"{name}.int8.onnx").write_bytes(b"int8")
    (heads / "heads.json").write_text(json.dumps({"models": records}))
    (private / "models" / "reconstruction.json").write_text("{}")
    (private / "models" / "mini").mkdir()
    for label in ("semillas", "real01"):
        folder = private / "models" / "incremental" / label
        folder.mkdir(parents=True)
        with zipfile.ZipFile(folder / "estado.npz", "w") as bundle:
            bundle.writestr("gram.npy", b"g")
            bundle.writestr("rhs.npy", b"r")
        (folder / "registro.json").write_text('{"aportaciones": 3}')
        (folder / "hechos.int8.onnx").write_bytes(b"int8")
        (folder / "hechos.onnx").write_bytes(b"onnx")
        (folder / "reconstruction.json").write_text("{}")
        if label == "real01":
            (folder / "learning.json").write_text('{"real": true}')
        metadata = {name: L.sha256(folder / name) for name in
                    ("estado.npz", "registro.json", "hechos.int8.onnx")}
        (folder / "version.json").write_text(json.dumps(metadata))
    return private


class ReferenceTests(unittest.TestCase):
    def test_compromiso_reference_is_assisted_not_human(self):
        reference = V.reference_from_fragments(
            [fragment("TITULAR", "COMPROMISO")])
        self.assertEqual(reference["role"], "TITULAR")
        self.assertEqual(reference["intent"], "FIRME")
        self.assertTrue(reference["categories"]["convenios"])
        self.assertIsNone(reference["categories"]["parcialidades"])
        self.assertIsNone(reference["categories"]["fallas_graves"])
        self.assertEqual(reference["origin"], "RULE_ASSISTED_TEXT")
        self.assertFalse(reference["human_verified"])

    def test_recado_y_desconocimiento(self):
        recado = V.reference_from_fragments(
            [fragment("FAMILIAR", "RECADO_ACEPTADO")])
        self.assertEqual((recado["role"], recado["intent"]),
                         ("FAMILIAR", "RECADO"))
        self.assertTrue(recado["categories"]["recados_aceptados"])
        desconoce = V.reference_from_fragments(
            [fragment("TERCERO", "DESCONOCIMIENTO")])
        self.assertEqual(desconoce["intent"], "DESCONOCE")
        self.assertTrue(desconoce["categories"]["desconocimiento_titular"])

    def test_confusion_unadjudicated_and_unsupported(self):
        metrics = V.confusion([True, False, None, True],
                              [True, True, False, None])
        self.assertEqual((metrics["tp"], metrics["fp"],
                          metrics["unadjudicated"], metrics["unsupported"]),
                         (1, 1, 1, 1))
        self.assertEqual(metrics["evaluated"], 2)


class ProjectionTests(unittest.TestCase):
    def test_project_r76_categories_and_integration(self):
        projected = V.project_prediction(fake_output("r76"), "r76")
        self.assertTrue(projected["categories"]["convenios"])
        self.assertTrue(projected["categories"]["aprobado"])
        self.assertFalse(projected["categories"]["divulgacion"])
        self.assertIsNone(projected["categories"]["parcialidades"])
        self.assertTrue(projected["integration"]["financial_memory_present"])
        self.assertTrue(projected["integration"]["resolution_present"])

    def test_summarize_and_compare_derived(self):
        references = [dict(V.reference_from_fragments(
            [fragment("TITULAR", "COMPROMISO")]), key="a"),
            dict(V.reference_from_fragments(
                [fragment("TITULAR", "RECHAZO")]), key="b")]
        predictions = []
        for key, intent, firm in (("a", "TENTATIVO", False),
                                  ("b", "FIRME", True)):
            projected = V.project_prediction(
                fake_output("r76", intent=intent, firm=firm), "r76")
            projected.update(key=key, seconds=0.1)
            predictions.append(projected)
        summary = V.summarize_system(references, predictions)
        self.assertEqual(summary["derived"]["convenios_omitidos"], 1)
        self.assertEqual(summary["derived"]["compromisos_falsos"], 1)
        comparison = V.compare_systems(summary, summary)
        self.assertEqual(
            comparison["category_deltas"]["convenios"]
            ["fn_delta_r76_minus_r74"], 0)


class PrivateFixtureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.private = make_private(self.base)
        self.expected = mock.patch.dict(
            V.EXPECTED, {"VALIDATION": 3, "RESERVED_TEST": 2})
        self.expected.start()

    def tearDown(self):
        self.expected.stop()
        self.tmp.cleanup()

    def test_inventory_models_verified_without_training(self):
        inventory = V.inventory_models(self.private)
        self.assertTrue(all(inventory["stages_verified"].values()))
        self.assertTrue(inventory["incremental"]["real01"]["export_verified"])
        self.assertTrue(inventory["heads"]["media"]
                        ["optimizer_rng_container"])
        self.assertFalse(inventory["training_repeated"])

    def test_find_trained_private_and_venv_preference(self):
        with mock.patch.object(V.L, "search_roots", return_value=[self.base]):
            found = V.find_trained_private(None, self.base / "repo")
        self.assertEqual(found, self.private.resolve())
        for version in ("py310", "py312"):
            python = L.venv_python_path(self.base / f"mrs-r76-venv-{version}")
            python.parent.mkdir(parents=True)
            python.write_bytes(b"")
        self.assertIn("py312", str(V.find_venv_python(self.private)))

    def test_prepare_references_sealed_reused_and_tamper_detected(self):
        annotate = FakeEngine().annotator()
        prepared = V.prepare_references(self.private, "VALIDATION", annotate)
        self.assertFalse(prepared["reused_sealed"])
        self.assertEqual(prepared["origin"], "RULE_ASSISTED_TEXT")
        inputs = V._read_jsonl(prepared["folder"] / "inputs.jsonl")
        self.assertEqual(set(inputs[0]), {"key", "alias", "text"})
        self.assertTrue((prepared["folder"]
                         / "plantilla_adjudicacion.jsonl").is_file())
        again = V.prepare_references(self.private, "VALIDATION", annotate)
        self.assertTrue(again["reused_sealed"])
        references = prepared["folder"] / "references.jsonl"
        references.write_text(references.read_text() + "{}\n")
        with self.assertRaises(L.DataError):
            V.prepare_references(self.private, "VALIDATION", annotate)

    def test_human_references_override_only_when_complete(self):
        annotate = FakeEngine().annotator()
        prepared = V.prepare_references(self.private, "RESERVED_TEST", annotate)
        rows = []
        for reference in prepared["references"]:
            row = dict(reference, origin="HUMAN_CONFIRMED",
                       human_verified=True)
            rows.append(row)
        V._write_jsonl(prepared["folder"] / "referencias_humanas.jsonl", rows)
        again = V.prepare_references(self.private, "RESERVED_TEST", annotate)
        self.assertEqual(again["origin"], "HUMAN_CONFIRMED")
        self.assertTrue(again["human_verified"])

    def test_evaluate_partition_paired_without_text_leakage(self):
        result = V.evaluate_partition(
            self.private, "VALIDATION", FakeEngine(), None, False)
        self.assertEqual(result["calls"], 3)
        self.assertFalse(result["human_verified"])
        self.assertFalse(result["historical_independence"])
        self.assertEqual(
            result["systems"]["r74"]["derived"]["convenios_omitidos"], 3)
        self.assertEqual(
            result["systems"]["r76"]["derived"]["convenios_omitidos"], 0)
        self.assertEqual(result["integration_r76"]["with_resolution"], 3)
        self.assertNotIn("texto fixture", json.dumps(result))
        self.assertNotIn("VALIDATION-0", json.dumps(result))

    def test_audio_missing_is_not_invented(self):
        result = V.measure_audio(self.private, self.base, FakeEngine(), 5)
        self.assertFalse(result["measured"])
        self.assertFalse(result["target_500_in_8h_verified"])
        projection = V.audio_extrapolation([50.0, 60.0], [120.0, 130.0])
        self.assertTrue(projection["target_500_in_8h_met_at_median"])
        self.assertAlmostEqual(
            projection["projected_hours_for_500_at_median"], 7.639, places=3)


class CmdTests(unittest.TestCase):
    def test_validar_cmd_double_click_pause_and_codes(self):
        cmd = (Path(__file__).resolve().parents[2]
               / "VALIDAR_R76.cmd").read_text(encoding="utf-8")
        self.assertIn("validar.py", cmd)
        self.assertIn("pause", cmd)
        self.assertIn("MRS_R76_SIN_PAUSA", cmd)
        for code in ('"3"', '"4"', '"5"'):
            self.assertIn(code, cmd)
        self.assertIn("NO repite el entrenamiento", cmd)


if __name__ == "__main__":
    unittest.main()
