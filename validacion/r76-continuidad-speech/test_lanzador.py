"""Pruebas del lanzador r76. Fixtures temporales; no son corpus ni entrenamiento."""
import json
import tempfile
import unittest
from pathlib import Path

import lanzador


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.private = self.base / "privado"
        for name, count in (("DEVELOPMENT", 3), ("VALIDATION", 1), ("RESERVED_TEST", 1)):
            write_jsonl(self.private / "corpus" / f"{name}.jsonl",
                        [{"key": f"{name}-{i}"} for i in range(count)])
        write_jsonl(self.private / "annotations" / "training.jsonl", [
            {"key": "a", "origin": "RULE_ASSISTED_TEXT", "human_verified": False,
             "part": "DEVELOPMENT"},
            {"key": "a", "origin": "RULE_ASSISTED_TEXT", "human_verified": False,
             "part": "DEVELOPMENT"},
            {"key": "b", "origin": "RULE_ASSISTED_TEXT", "human_verified": False,
             "part": "DEVELOPMENT"},
        ])

    def tearDown(self):
        self.tmp.cleanup()

    def validate(self):
        return lanzador.validate_private_root(
            self.private, self.repo, expected_conversations=2, expected_fragments=3,
            expected_partitions={"DEVELOPMENT": 3, "VALIDATION": 1, "RESERVED_TEST": 1})

    def test_counts_and_assisted_separation(self):
        report = self.validate()
        self.assertEqual(report["annotated_conversations"], 2)
        self.assertEqual(report["fragments"], 3)
        self.assertFalse(report["human_verified"])

    def test_private_inside_repo_is_rejected(self):
        inside = self.repo / "privado"
        inside.mkdir()
        with self.assertRaises(lanzador.LauncherError):
            lanzador.validate_private_root(inside, self.repo)

    def test_human_verified_annotation_is_rejected(self):
        rows = [json.loads(line) for line in
                (self.private / "annotations" / "training.jsonl").read_text().splitlines()]
        rows[0]["human_verified"] = True
        write_jsonl(self.private / "annotations" / "training.jsonl", rows)
        with self.assertRaises(lanzador.LauncherError):
            self.validate()

    def test_wrong_fragment_count_is_rejected(self):
        with self.assertRaises(lanzador.LauncherError):
            lanzador.validate_private_root(
                self.private, self.repo, expected_conversations=2, expected_fragments=3475,
                expected_partitions={"DEVELOPMENT": 3, "VALIDATION": 1,
                                     "RESERVED_TEST": 1})

    def test_minilm_complete_and_five_parts(self):
        complete = self.base / "mini-completo"
        complete.mkdir()
        for name in lanzador.MINILM_FILES:
            (complete / name).write_bytes(b"x")
        self.assertTrue(lanzador.has_minilm(complete))

        parts = self.base / "mini-partes"
        parts.mkdir()
        (parts / "config.json").write_bytes(b"x")
        (parts / "tokenizer.json").write_bytes(b"x")
        for i in range(5):
            (parts / f"model_quint8_avx2.onnx.part{i:03d}").write_bytes(b"x")
        self.assertTrue(lanzador.has_minilm(parts))
        (parts / "model_quint8_avx2.onnx.part004").unlink()
        self.assertFalse(lanzador.has_minilm(parts))

    def test_stage_state_and_partial_move(self):
        self.assertEqual(lanzador.stage_state(self.private),
                         {"backbone": False, "seeds": False, "real": False})
        partial = self.private / "models" / "heads"
        partial.mkdir(parents=True)
        (partial / "parcial.txt").write_text("x", encoding="utf-8")
        moved = lanzador.move_partial(partial)
        self.assertIsNotNone(moved)
        self.assertTrue((moved / "parcial.txt").is_file())
        self.assertFalse(partial.exists())

    def test_cmd_points_to_launcher(self):
        cmd = (Path(__file__).resolve().parents[2] / "ENTRENAR_R76.cmd")
        if cmd.is_file():  # En el repositorio; en staging aislado puede no estar.
            text = cmd.read_text(encoding="utf-8")
            self.assertIn("validacion\\r76-continuidad-speech\\lanzador.py", text)
            self.assertIn("No descarga MiniLM", text)


if __name__ == "__main__":
    unittest.main()
