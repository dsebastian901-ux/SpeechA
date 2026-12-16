"""Pruebas del lanzador r76. Fixtures temporales; no son corpus ni entrenamiento."""
import importlib.util
import json
import sys
import tempfile
import unittest
import zipfile
from unittest import mock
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



class PreparationTests(unittest.TestCase):
    """Corrección r76: partir del ZIP histórico sin directorio restaurado."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.private = self.base / "privado"

    def tearDown(self):
        self.tmp.cleanup()

    def make_zip(self, name, members):
        archive = self.base / name
        with zipfile.ZipFile(archive, "w") as bundle:
            for member, content in members.items():
                bundle.writestr(member, content)
        return archive

    def fake_existing_scripts(self, command, cwd=None):
        script = Path(command[1]).name
        if script == "reconstruir_corpus.py":
            root = Path(command[-1])
            write_jsonl(root / "corpus" / "DEVELOPMENT.jsonl", [{"key": "a"}])
        elif script in ("anotar_reconstruccion.py", "reforzar_reconstruccion.py"):
            write_jsonl(Path(command[-1]) / "training.jsonl", [
                {"key": "a", "origin": "RULE_ASSISTED_TEXT",
                 "human_verified": False, "part": "DEVELOPMENT"}])

    def test_historical_zip_classification_and_zip_slip_rejected(self):
        archive = self.make_zip(lanzador.CORPUS_ZIP_NAME, {
            "inventario.json": "[]", "corpus_no_verificado.jsonl": "{}\n",
            "confirmaciones_candidatas.jsonl": ""})
        self.assertEqual(lanzador.classify_zip(archive), "historico")
        evil = self.make_zip("evil.zip", {"../fuera.txt": "x",
                                          "corpus/DEVELOPMENT.jsonl": "{}\n"})
        with self.assertRaises(lanzador.DataError):
            lanzador.classify_zip(evil)
        self.assertFalse((self.base / "fuera.txt").exists())

    def test_prepare_from_historical_zip_reconstructs_everything(self):
        archive = self.make_zip(lanzador.CORPUS_ZIP_NAME, {
            "inventario.json": "[]", "corpus_no_verificado.jsonl": "{}\n",
            "confirmaciones_candidatas.jsonl": ""})
        with mock.patch.object(lanzador, "run",
                               side_effect=self.fake_existing_scripts) as run:
            private, info = lanzador.prepare_private(
                None, archive, None, self.private, self.repo)
        scripts = [Path(call.args[0][1]).name for call in run.call_args_list]
        self.assertEqual(scripts, ["reconstruir_corpus.py",
                                   "anotar_reconstruccion.py",
                                   "reforzar_reconstruccion.py"])
        self.assertTrue((private / "corpus" / "DEVELOPMENT.jsonl").is_file())
        self.assertTrue((private / "annotations" / "training.jsonl").is_file())
        self.assertTrue(info["partitions_reconstructed"])
        self.assertTrue(info["annotations_reconstructed"])
        # Idempotente: segunda corrida no invoca scripts.
        with mock.patch.object(lanzador, "run") as run2:
            lanzador.prepare_private(self.private, None, None, None, self.repo)
        run2.assert_not_called()

    def test_corpus_only_directory_reconstructs_annotations(self):
        write_jsonl(self.private / "corpus" / "DEVELOPMENT.jsonl", [{"key": "a"}])
        with mock.patch.object(lanzador, "run",
                               side_effect=self.fake_existing_scripts) as run:
            _, info = lanzador.prepare_private(
                self.private, None, None, None, self.repo)
        scripts = [Path(call.args[0][1]).name for call in run.call_args_list]
        self.assertEqual(scripts, ["anotar_reconstruccion.py",
                                   "reforzar_reconstruccion.py"])
        self.assertTrue(info["annotations_reconstructed"])

    def test_direct_zip_extracted_safely_and_annotations_rebuilt(self):
        archive = self.make_zip("directo.zip", {
            "envoltura/corpus/DEVELOPMENT.jsonl": '{"key": "a"}\n'})
        with mock.patch.object(lanzador, "run",
                               side_effect=self.fake_existing_scripts):
            private, info = lanzador.prepare_private(
                None, archive, None, self.private, self.repo)
        self.assertEqual(info["source"], "directo")
        self.assertTrue((private / "corpus" / "DEVELOPMENT.jsonl").is_file())
        self.assertTrue((private / "annotations" / "training.jsonl").is_file())

    def test_zip_found_in_usual_locations_and_missing_zip_code(self):
        downloads = self.base / "Downloads"
        downloads.mkdir()
        archive = downloads / lanzador.CORPUS_ZIP_NAME
        archive.write_bytes(b"zip")
        with mock.patch.object(lanzador, "search_roots", return_value=[downloads]):
            self.assertEqual(lanzador.find_corpus_zip(None), archive.resolve())
        with self.assertRaises(lanzador.MissingFileError) as ctx:
            lanzador.find_corpus_zip(self.base / "no-existe.zip")
        self.assertEqual(ctx.exception.exit_code, 4)

    def test_dependency_vs_missing_file_vs_data_codes(self):
        base = {"version": [3, 10, 11], "version_tuple": (3, 10),
                "machine": "AMD64", "bits": 64,
                "executable": "C:\\Python310\\python.exe"}
        with mock.patch.object(lanzador, "select_base_python",
                               return_value=base):
            with self.assertRaises(lanzador.DependencyError) as ctx:
                lanzador.ensure_training_environment(
                    self.repo, self.private, install=False)
        self.assertEqual(ctx.exception.exit_code, 3)
        # Sin autorizacion no se crea el venv ni se toca el corpus.
        self.assertFalse(lanzador.venv_dir_for(self.private, (3, 10)).exists())
        with self.assertRaises(lanzador.MissingFileError) as ctx:
            lanzador.find_minilm(self.base / "sin-minilm")
        self.assertEqual(ctx.exception.exit_code, 4)
        write_jsonl(self.private / "corpus" / "DEVELOPMENT.jsonl", [{"key": "a"}])
        write_jsonl(self.private / "corpus" / "VALIDATION.jsonl", [{"key": "b"}])
        write_jsonl(self.private / "corpus" / "RESERVED_TEST.jsonl", [{"key": "c"}])
        write_jsonl(self.private / "annotations" / "training.jsonl", [
            {"key": "a", "origin": "RULE_ASSISTED_TEXT",
             "human_verified": False, "part": "DEVELOPMENT"}])
        with self.assertRaises(lanzador.DataError) as ctx:
            lanzador.validate_private_root(
                self.private, self.repo, expected_conversations=2,
                expected_fragments=3,
                expected_partitions={"DEVELOPMENT": 1, "VALIDATION": 1,
                                     "RESERVED_TEST": 1})
        self.assertEqual(ctx.exception.exit_code, 5)

    def test_cmd_zip_argument_pause_and_no_answer(self):
        cmd = (Path(__file__).resolve().parents[2] / "ENTRENAR_R76.cmd")
        if not cmd.is_file():
            self.skipTest("CMD no presente en staging aislado")
        text = cmd.read_text(encoding="utf-8")
        self.assertIn("--corpus-zip", text)
        self.assertIn('"%~x1"==".zip"', text)
        # Solo el código 3 ofrece instalar; N y cualquier error pausan.
        self.assertIn('if not "%CODE%"=="3" goto :done', text)
        self.assertIn("goto :pause_exit", text)
        self.assertIn("pause", text)
        self.assertNotIn("goto :fail", text)

    def test_automatic_flow_after_preparation(self):
        self.private.mkdir(parents=True)
        commands = []

        def fake_run(command, cwd=None):
            commands.append(command)
            if "respaldo_privado.py" in command[1] and "backup" in command:
                target = Path(command[-2])
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b"respaldo")

        minilm = self.base / "minilm"
        minilm.mkdir()
        with mock.patch.object(lanzador, "repo_root", return_value=self.repo), \
             mock.patch.object(lanzador, "incremental_dir",
                               return_value=self.repo), \
             mock.patch.object(lanzador, "prepare_private",
                               return_value=(self.private, {"source": "historico"})), \
             mock.patch.object(lanzador, "validate_private_root", return_value={
                 "annotated_conversations": 1541, "fragments": 3475,
                 "annotations": str(self.private / "annotations" / "training.jsonl")}), \
             mock.patch.object(lanzador, "check_dependencies",
                               return_value={"python": "3.12", "missing": []}), \
             mock.patch.object(lanzador, "find_minilm", return_value=minilm), \
             mock.patch.object(lanzador, "stage_state", return_value={
                 "backbone": True, "seeds": True, "real": True}), \
             mock.patch.object(lanzador, "run", side_effect=fake_run):
            # El entrenador existente debe "existir" para la comprobación.
            (self.repo / "reconstruccion_entrenar.py").write_text("", encoding="utf-8")
            code = lanzador.main(["--corpus-zip", str(self.base / "x.zip"),
                                  "--minilm", str(minilm), "--sin-evaluacion"])
        self.assertEqual(code, 0)
        scripts = [Path(command[1]).name for command in commands]
        self.assertEqual(scripts[0], "verificar_importar.py")
        self.assertIn("restaurar_reconstruccion.py", scripts)
        self.assertTrue((self.private / "informe_r76.json").is_file())


class DependencyEnvironmentTests(unittest.TestCase):
    """Correccion r76: compatibilidad integral de dependencias Windows x64."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.private = self.base / "privado"
        write_jsonl(self.private / "corpus" / "DEVELOPMENT.jsonl",
                    [{"key": "a"}])
        write_jsonl(self.private / "annotations" / "training.jsonl", [
            {"key": "a", "origin": "RULE_ASSISTED_TEXT",
             "human_verified": False, "part": "DEVELOPMENT"}])

    def tearDown(self):
        self.tmp.cleanup()

    def base_info(self, version=(3, 10), machine="AMD64", bits=64):
        return {"version": [*version, 11], "version_tuple": version,
                "machine": machine, "bits": bits,
                "executable": f"C:\\Python{version[0]}{version[1]}\\python.exe",
                "command": ["python"]}

    def make_venv_python(self, version=(3, 10)):
        venv = lanzador.venv_dir_for(self.private, version)
        vpython = lanzador.venv_python_path(venv)
        vpython.parent.mkdir(parents=True, exist_ok=True)
        vpython.write_text("", encoding="utf-8")
        return venv, vpython

    def test_dependency_sets_per_python(self):
        original = {"onnxruntime==1.32.0", "tokenizers==0.23.3",
                    "numpy==2.5.5", "jsonschema==4.23.0", "torch==2.6.0",
                    "onnx==1.19.1"}
        self.assertEqual(set(lanzador.DEPENDENCY_SETS), {(3, 10), (3, 11),
                                                         (3, 12), (3, 13)})
        # 3.12/3.13 conservan el conjunto original r75 completo.
        self.assertEqual(set(lanzador.dependency_candidates((3, 12))[0]),
                         original)
        self.assertEqual(set(lanzador.dependency_candidates((3, 13))[0]),
                         original)
        # 3.11: solo cambia numpy; 3.10: onnxruntime y numpy.
        py311 = set(lanzador.dependency_candidates((3, 11))[0])
        self.assertIn("numpy==2.4.6", py311)
        self.assertIn("onnxruntime==1.32.0", py311)
        py310 = set(lanzador.dependency_candidates((3, 10))[0])
        self.assertIn("onnxruntime==1.23.2", py310)
        self.assertIn("numpy==2.2.6", py310)
        for pins in (py311, py310):
            self.assertTrue({"tokenizers==0.23.3", "jsonschema==4.23.0",
                             "torch==2.6.0", "onnx==1.19.1"} <= pins)
        with self.assertRaises(lanzador.DependencyError):
            lanzador.dependency_candidates((3, 14))
        req = Path(__file__).with_name("requirements-win64.txt")
        if req.is_file():
            text = req.read_text(encoding="utf-8")
            for pin in ("onnxruntime==1.23.2", "numpy==2.2.6",
                        "numpy==2.4.6", "numpy==2.5.5", "torch==2.6.0"):
                self.assertIn(pin, text)
            self.assertIn('platform_machine == "AMD64"', text)

    def test_select_base_python_prefers_312_x64(self):
        infos = {("py310",): self.base_info((3, 10)),
                 ("py312",): self.base_info((3, 12)),
                 ("py311",): self.base_info((3, 11))}
        with mock.patch.object(lanzador, "probe_python",
                               side_effect=lambda cmd: infos.get(tuple(cmd))):
            chosen = lanzador.select_base_python(
                [["py310"], ["py311"], ["py312"]])
        self.assertEqual(chosen["version_tuple"], (3, 12))

    def test_select_base_python_rejects_32bit_and_314(self):
        infos = {("a",): self.base_info((3, 12), machine="x86", bits=32),
                 ("b",): self.base_info((3, 14))}
        with mock.patch.object(lanzador, "probe_python",
                               side_effect=lambda cmd: infos.get(tuple(cmd))):
            with self.assertRaises(lanzador.DependencyError) as ctx:
                lanzador.select_base_python([["a"], ["b"]])
        self.assertEqual(ctx.exception.exit_code, 3)
        self.assertIn("3.12 x64", str(ctx.exception))

    def test_venv_is_independent_and_versioned(self):
        venv = lanzador.venv_dir_for(self.private, (3, 10))
        self.assertEqual(venv.name, "mrs-r76-venv-py310")
        self.assertEqual(venv.parent, self.private.parent)
        self.assertFalse(lanzador.is_inside(venv, self.repo))
        self.assertFalse(lanzador.is_inside(venv, self.private))

    def test_corpus_preserved_without_reconstruction(self):
        with mock.patch.object(lanzador, "run") as run:
            _, info = lanzador.prepare_private(
                self.private, None, None, None, self.repo)
        run.assert_not_called()
        self.assertTrue(info["corpus_preserved"])
        self.assertTrue(info["reconstruction_skipped"])

    def test_dry_run_before_install_with_fallback_set(self):
        venv, vpython = self.make_venv_python((3, 12))
        commands = []

        def fake_capture(command, timeout=1800):
            commands.append(command)
            if "--dry-run" in command and "onnxruntime==1.32.0" in command:
                return 1, "ERROR: No matching distribution found"
            return 0, "ok"

        with mock.patch.object(lanzador, "select_base_python",
                               return_value=self.base_info((3, 12))), \
             mock.patch.object(lanzador, "probe_python",
                               return_value=self.base_info((3, 12))), \
             mock.patch.object(lanzador, "probe_imports",
                               side_effect=[(False, {"missing": ["torch"]}),
                                            (True, {"versions": {}})]), \
             mock.patch.object(lanzador, "_pip_supports_dry_run",
                               return_value=True), \
             mock.patch.object(lanzador, "onnx_cpu_smoke",
                               return_value={"onnx_cpu_smoke": True}), \
             mock.patch.object(lanzador, "run_capture",
                               side_effect=fake_capture):
            report = lanzador.ensure_training_environment(
                self.repo, self.private, install=True)
        kinds = ["dry-run" if "--dry-run" in c else "install"
                 for c in commands]
        self.assertEqual(kinds, ["dry-run", "dry-run", "install"])
        # El conjunto que resolvio es el de respaldo definido para 3.12.
        self.assertIn("onnxruntime==1.23.2", report["pins"])
        self.assertTrue(report["availability_verified_with_dry_run"])
        self.assertEqual(lanzador.stage_python(), str(vpython))

    def test_valid_venv_reused_without_installing(self):
        venv, vpython = self.make_venv_python((3, 10))
        with mock.patch.object(lanzador, "select_base_python",
                               return_value=self.base_info((3, 10))), \
             mock.patch.object(lanzador, "probe_python",
                               return_value=self.base_info((3, 10))), \
             mock.patch.object(lanzador, "probe_imports",
                               return_value=(True, {"versions": {}})), \
             mock.patch.object(lanzador, "onnx_cpu_smoke",
                               return_value={"onnx_cpu_smoke": True}), \
             mock.patch.object(lanzador, "run_capture") as capture:
            report = lanzador.ensure_training_environment(
                self.repo, self.private, install=False)
        capture.assert_not_called()
        self.assertTrue(report["venv_reused"])
        self.assertEqual(lanzador.stage_python(), str(vpython))

    def test_corrupt_venv_moved_aside_not_deleted(self):
        venv = lanzador.venv_dir_for(self.private, (3, 10))
        venv.mkdir(parents=True)
        (venv / "roto.txt").write_text("x", encoding="utf-8")

        def fake_capture(command, timeout=1800):
            if "venv" in command:
                vpython = lanzador.venv_python_path(Path(command[-1]))
                vpython.parent.mkdir(parents=True, exist_ok=True)
                vpython.write_text("", encoding="utf-8")
            return 0, "ok"

        with mock.patch.object(lanzador, "select_base_python",
                               return_value=self.base_info((3, 10))), \
             mock.patch.object(lanzador, "probe_imports",
                               return_value=(True, {"versions": {}})), \
             mock.patch.object(lanzador, "_pip_supports_dry_run",
                               return_value=True), \
             mock.patch.object(lanzador, "onnx_cpu_smoke",
                               return_value={"onnx_cpu_smoke": True}), \
             mock.patch.object(lanzador, "run_capture",
                               side_effect=fake_capture):
            lanzador.ensure_training_environment(
                self.repo, self.private, install=True)
        partials = list(self.base.glob("mrs-r76-venv-py310-parcial-*"))
        self.assertEqual(len(partials), 1)
        self.assertTrue((partials[0] / "roto.txt").is_file())
        # El corpus reconstruido sigue intacto.
        self.assertTrue((self.private / "corpus" / "DEVELOPMENT.jsonl").is_file())
        self.assertTrue(
            (self.private / "annotations" / "training.jsonl").is_file())

    def test_onnx_smoke_code_is_cpu_and_local(self):
        code = lanzador.ONNX_SMOKE_CODE
        self.assertIn("CPUExecutionProvider", code)
        self.assertIn("InferenceSession", code)
        self.assertNotIn("http", code)
        self.assertNotIn("download", code.lower())

    @unittest.skipUnless(
        all(importlib.util.find_spec(m) for m in
            ("numpy", "onnx", "onnxruntime", "tokenizers", "torch",
             "jsonschema")),
        "onnxruntime/torch no estan en este entorno; la inferencia real "
        "corre en el venv Windows de Daniela")
    def test_onnx_cpu_smoke_real(self):
        result = lanzador.onnx_cpu_smoke(sys.executable)
        self.assertTrue(result["onnx_cpu_smoke"])

    def test_cmd_mentions_independent_venv_and_pause(self):
        cmd = (Path(__file__).resolve().parents[2] / "ENTRENAR_R76.cmd")
        if not cmd.is_file():
            self.skipTest("CMD no presente en staging aislado")
        text = cmd.read_text(encoding="utf-8")
        self.assertIn("mrs-r76-venv-pyXX", text)
        self.assertIn("venv independiente r76", text)
        self.assertIn("pause", text)
        self.assertIn('if /i not "%ANSWER%"=="S"', text)


if __name__ == "__main__":
    unittest.main()
