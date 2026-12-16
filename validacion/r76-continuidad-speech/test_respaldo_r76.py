"""Pruebas r76 de respaldo privado: rutas Windows/POSIX, .part y reanudación.

Fixtures propios sin datos reales. Simula Windows con manifiestos y miembros
ZIP con separadores invertidos (PureWindowsPath) ejecutando en Linux.
"""
import hashlib
import importlib.util
import json
from pathlib import Path, PureWindowsPath
import sys
import tempfile
import unittest
import zipfile

HERE = Path(__file__).resolve().parent
INC = (HERE.parent / "r75-inteligencia-conversacional-20261213"
       / "especializado" / "incremental")
sys.path.insert(0, str(INC))
import respaldo_privado as rp  # noqa: E402

_spec = importlib.util.spec_from_file_location("lanzador_r76", HERE / "lanzador.py")
lanzador = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lanzador)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class BackupCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.root = self.base / "privado"
        (self.root / "models" / "heads").mkdir(parents=True)
        (self.root / "corpus").mkdir()
        (self.root / "SOURCE_COMMIT.txt").write_text("abc123\n")
        (self.root / "models" / "heads" / "media.pt").write_bytes(b"pesos-media")
        (self.root / "models" / "heads" / "secuencia.onnx").write_bytes(b"onnx")
        (self.root / "corpus" / "DEVELOPMENT.jsonl").write_text("{}\n")
        self._sync = rp.sync_code
        rp.sync_code = lambda root: None  # sin git/pip en fixtures

    def tearDown(self):
        rp.sync_code = self._sync
        self.tmp.cleanup()

    def make_zip(self, out, members, manifest_files, stage="etapa"):
        manifest = dict(schema="mrs-r75-private-backup-1", stage=stage,
                        original_weights_reproduced=False,
                        source_commit="abc123", files=manifest_files)
        with zipfile.ZipFile(out, "w") as z:
            for name, data in members.items():
                z.writestr(name, data)
            z.writestr("MANIFEST_BACKUP.json", json.dumps(manifest))
        return out

    def payload(self):
        return {
            "models/heads/media.pt": b"pesos-media",
            "corpus/DEVELOPMENT.jsonl": b"{}\n",
            "SOURCE_COMMIT.txt": b"abc123\n",
        }

    def manifest_for(self, payload, windows=False):
        files = {}
        for name, data in payload.items():
            key = str(PureWindowsPath(name)) if windows else name
            files[key] = dict(bytes=len(data), sha256=sha(data))
        return files

    # --- creación / verificación / restauración POSIX ---
    def test_backup_manifest_keys_are_posix_and_restores(self):
        out = self.base / "respaldos" / "MRS_R75_Continuidad_00_media.zip"
        report = rp.backup(self.root, out, "proyeccion_media")
        self.assertFalse(report["reused"])
        with zipfile.ZipFile(out) as z:
            manifest = json.loads(z.read("MANIFEST_BACKUP.json"))
            self.assertTrue(all("\\" not in k for k in manifest["files"]))
            self.assertIn("models/heads/media.pt", manifest["files"])
            self.assertTrue(all("\\" not in n for n in z.namelist()))
        spec = rp.verify(out)
        self.assertEqual(spec["stage"], "proyeccion_media")
        dest = self.base / "restaurado"
        rp.verify(out, dest)
        self.assertEqual((dest / "models" / "heads" / "media.pt").read_bytes(),
                         b"pesos-media")

    def test_old_windows_manifest_with_backslashes_recovers(self):
        # El fallo real: manifiesto Windows con '\', miembros ZIP con '/'.
        payload = self.payload()
        out = self.make_zip(self.base / "viejo.zip", payload,
                            self.manifest_for(payload, windows=True))
        spec = rp.verify(out)  # antes: Inventario del respaldo incorrecto
        self.assertIn("models/heads/media.pt", spec["files"])
        dest = self.base / "restaurado-viejo"
        rp.verify(out, dest)
        self.assertTrue((dest / "corpus" / "DEVELOPMENT.jsonl").is_file())

    def test_zip_members_with_backslashes_normalize(self):
        payload = self.payload()
        members = {name.replace("/", "\\"): data
                   for name, data in payload.items()}
        out = self.make_zip(self.base / "miembros.zip", members,
                            self.manifest_for(payload))
        rp.verify(out)
        dest = self.base / "restaurado-miembros"
        rp.verify(out, dest)
        self.assertEqual((dest / "models" / "heads" / "media.pt").read_bytes(),
                         b"pesos-media")

    def test_pure_windows_path_as_posix_matches_zip(self):
        rel = PureWindowsPath("models\\heads\\media.pt")
        self.assertEqual(str(rel), "models\\heads\\media.pt")
        self.assertEqual(rel.as_posix(), "models/heads/media.pt")
        self.assertEqual(rp.normalize_member(str(rel)), "models/heads/media.pt")

    # --- seguridad: inventario, SHA, tamaño, rutas inseguras ---
    def test_extra_or_missing_member_fails_inventory(self):
        payload = self.payload()
        extra = dict(payload, **{"extra.txt": b"x"})
        out = self.make_zip(self.base / "extra.zip", extra,
                            self.manifest_for(payload))
        with self.assertRaises(ValueError):
            rp.verify(out)
        missing = {k: v for k, v in payload.items() if "media" not in k}
        out2 = self.make_zip(self.base / "falta.zip", missing,
                             self.manifest_for(payload))
        with self.assertRaises(ValueError):
            rp.verify(out2)

    def test_altered_sha_or_size_fails(self):
        payload = self.payload()
        files = self.manifest_for(payload)
        files["models/heads/media.pt"]["sha256"] = sha(b"otro")
        out = self.make_zip(self.base / "sha.zip", payload, files)
        with self.assertRaises(ValueError):
            rp.verify(out)
        files = self.manifest_for(payload)
        files["models/heads/media.pt"]["bytes"] += 1
        out2 = self.make_zip(self.base / "size.zip", payload, files)
        with self.assertRaises(ValueError):
            rp.verify(out2)

    def test_unsafe_and_duplicate_after_normalize_fail(self):
        payload = self.payload()
        for bad_key in ("..\\evil.txt", "../evil.txt", "C:\\evil.txt",
                        "/evil.txt"):
            files = self.manifest_for(payload)
            files[bad_key] = dict(bytes=1, sha256=sha(b"x"))
            out = self.make_zip(self.base / "unsafe.zip", payload, files)
            with self.assertRaises(ValueError, msg=bad_key):
                rp.verify(out)
        files = self.manifest_for(payload)
        files["models\\heads\\media.pt"] = files["models/heads/media.pt"]
        out = self.make_zip(self.base / "dup-manifest.zip", payload, files)
        with self.assertRaises(ValueError):
            rp.verify(out)
        members = dict(payload)
        members["models\\heads\\media.pt"] = b"pesos-media"
        out2 = self.make_zip(self.base / "dup-members.zip", members,
                             self.manifest_for(payload))
        with self.assertRaises(ValueError):
            rp.verify(out2)

    # --- .part, reutilización e interrupciones ---
    def test_valid_part_promoted_invalid_part_aparted_valid_zip_kept(self):
        folder = self.base / "respaldos"
        folder.mkdir()
        payload = self.payload()
        self.make_zip(folder / "MRS_R75_Continuidad_00_media.zip.part",
                      payload, self.manifest_for(payload, windows=True),
                      stage="proyeccion_media")
        (folder / "MRS_R75_Continuidad_01_secuencia.zip.part").write_bytes(
            b"PK truncado")
        valid = folder / "MRS_R75_Continuidad_02_contraste.zip"
        self.make_zip(valid, payload, self.manifest_for(payload),
                      stage="proyeccion_contraste")
        actions = rp.recover_parts(folder)
        by_file = {a["file"]: a["action"] for a in actions}
        self.assertEqual(
            by_file["MRS_R75_Continuidad_00_media.zip.part"],
            "promovido-verificado")
        self.assertEqual(
            by_file["MRS_R75_Continuidad_01_secuencia.zip.part"],
            "apartado-invalido")
        self.assertTrue((folder / "MRS_R75_Continuidad_00_media.zip").is_file())
        self.assertTrue(valid.is_file())  # válido intacto
        self.assertTrue(any(".invalido-" in p.name for p in folder.iterdir()))
        rp.verify(folder / "MRS_R75_Continuidad_00_media.zip")

    def test_backup_reuses_valid_and_promotes_valid_part(self):
        out = self.base / "respaldos" / "etapa.zip"
        first = rp.backup(self.root, out, "proyeccion_media")
        again = rp.backup(self.root, out, "proyeccion_media")
        self.assertTrue(again["reused"])
        self.assertEqual(first["sha256"], again["sha256"])
        # Interrupción tras escribir el .part completo, antes de promover.
        out2 = self.base / "respaldos" / "etapa2.zip"
        rp.backup(self.root, out2, "proyeccion_secuencia")
        out2.replace(out2.with_suffix(".part"))
        promoted = rp.backup(self.root, out2, "proyeccion_secuencia")
        self.assertTrue(promoted["reused"])
        self.assertTrue(out2.is_file())

    def test_backup_aparts_invalid_part_and_recreates(self):
        out = self.base / "respaldos" / "etapa.zip"
        out.parent.mkdir(parents=True)
        out.with_suffix(".part").write_bytes(b"basura")
        report = rp.backup(self.root, out, "proyeccion_media")
        self.assertFalse(report["reused"])
        rp.verify(out)
        self.assertTrue(any(".invalido-" in p.name
                            for p in out.parent.iterdir()))

    def test_interrupted_stage_backup_then_resume_next_stage(self):
        folder = self.base / "mrs-r75-respaldos"
        rp.backup(self.root, folder / "MRS_R75_Continuidad_00_media.zip",
                  "proyeccion_media")
        # Nueva sub-etapa genera pesos y el respaldo se interrumpe (.part).
        (self.root / "models" / "heads" / "secuencia.pt").write_bytes(b"pt")
        (folder / "MRS_R75_Continuidad_01_secuencia.zip.part").write_bytes(b"PK")
        actions = rp.recover_parts(folder)
        self.assertEqual(actions[0]["action"], "apartado-invalido")
        report = rp.backup(
            self.root, folder / "MRS_R75_Continuidad_01_secuencia.zip",
            "proyeccion_secuencia")
        self.assertTrue(report["zip_and_hashes_verified"])
        spec = rp.verify(folder / "MRS_R75_Continuidad_01_secuencia.zip")
        self.assertIn("models/heads/secuencia.pt", spec["files"])


class LauncherRecoveryCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.private = self.base / "privado"
        heads = self.private / "models" / "heads"
        heads.mkdir(parents=True)
        with zipfile.ZipFile(heads / "media.pt", "w") as z:
            z.writestr("archive/data.pkl", b"optimizer+rng")
        (heads / "media.onnx").write_bytes(b"onnx")
        (heads / "media.int8.onnx").write_bytes(b"int8")
        (heads / "heads.json").write_text(json.dumps(
            {"models": [{"name": "media"}]}))
        self.root = HERE.parents[1]  # raíz repo (staging o repo real)

    def tearDown(self):
        self.tmp.cleanup()

    def test_recover_existing_inventories_and_resumes_next_substage(self):
        folder = self.base / "mrs-r75-respaldos"
        folder.mkdir()
        (folder / "MRS_R75_Continuidad_00_media.zip.part").write_bytes(b"PK")
        recovery = lanzador.recover_existing(self.private, self.root)
        self.assertEqual(recovery["resume_from"], "backbone:secuencia")
        self.assertTrue(recovery["backbone_substages"]["media"])
        self.assertFalse(recovery["partial_models_aparted_by_launcher"])
        pt = [w for w in recovery["weights"] if w["file"].endswith("media.pt")]
        self.assertTrue(pt and pt[0]["optimizer_rng_container"])
        # El modelo parcial recuperable sigue en su sitio, no apartado.
        self.assertTrue((self.private / "models" / "heads" / "media.pt").is_file())
        self.assertEqual(recovery["part_files"][0]["action"],
                         "apartado-invalido")

    def test_stage_state_requires_verified_export_hashes(self):
        seeds = self.private / "models" / "incremental" / "semillas"
        seeds.mkdir(parents=True)
        for name, data in (("estado.npz", b"npz"), ("registro.json", b"{}"),
                           ("hechos.int8.onnx", b"int8"),
                           ("hechos.onnx", b"onnx")):
            (seeds / name).write_bytes(data)
        meta = {name: sha((seeds / name).read_bytes())
                for name in ("estado.npz", "registro.json", "hechos.int8.onnx")}
        (seeds / "version.json").write_text(json.dumps(meta))
        (seeds / "reconstruction.json").write_text("{}")
        self.assertTrue(lanzador.stage_state(self.private)["seeds"])
        (seeds / "estado.npz").write_bytes(b"alterado")
        self.assertFalse(lanzador.stage_state(self.private)["seeds"])


if __name__ == "__main__":
    unittest.main()
