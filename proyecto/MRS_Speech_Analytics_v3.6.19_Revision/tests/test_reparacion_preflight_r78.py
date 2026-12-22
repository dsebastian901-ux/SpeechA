import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PKG = ROOT / "validacion/r78-validacion-portable"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, PKG / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


loc = _load("localizar_modelos_r78")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _patch_spec(monkeypatch, contents):
    spec = {name: {"bytes": len(data), "sha256": _sha(data)}
            for name, data in contents.items()}
    monkeypatch.setattr(loc, "MINILM_SPEC", spec)
    return spec


def test_rechaza_genericos_whisper_y_localiza_privado(tmp_path, monkeypatch):
    contents = {"config.json": b'{"mini":true}',
                "tokenizer.json": b'{"tok":1}',
                "model_quint8_avx2.onnx": b"ONNX-MINI" * 100}
    _patch_spec(monkeypatch, contents)
    # Hallazgo Windows: genéricos Whisper bajo data/models/small.
    whisper = tmp_path / "data" / "models" / "small"
    whisper.mkdir(parents=True)
    (whisper / "model.bin").write_bytes(b"w")
    (whisper / "config.json").write_bytes(b"x" * 2257)
    (whisper / "tokenizer.json").write_bytes(b"y" * 2203239)
    # Privado r76 real.
    mini = tmp_path / "mrs-r76-privado" / "models" / "mini"
    mini.mkdir(parents=True)
    for name, data in contents.items():
        (mini / name).write_bytes(data)
    real = tmp_path / "mrs-r76-privado" / "models" / "incremental" / "real01"
    real.mkdir(parents=True)
    head = b"HECHOS" * 50
    monkeypatch.setattr(loc,"REAL01_SHA256",_sha(head))
    (real / "hechos.int8.onnx").write_bytes(head)
    (real / "estado.npz").write_bytes(b"npz")
    (real / "registro.json").write_text("{}", encoding="utf-8")
    rec = {"schema": "mrs-r75-reconstructed-backbone-1",
           "original_weights_reproduced": False,
           "privacy_sha256": _sha(b"privacidad")}
    (real / "reconstruction.json").write_text(json.dumps(rec),
                                              encoding="utf-8")
    (real / "privacy").mkdir()
    (real / "privacy" / "hechos.int8.onnx").write_bytes(b"privacidad")
    (real / "version.json").write_text(json.dumps({
        "contract": _sha(b"contrato"), "encoder": _sha(b"encoder"),
        "schema": loc.SCHEMA_ETIQUETAS, "previous": _sha(b"semillas"),
        "added": 3465, "corrected": 0, "skipped": 0, "total": 3475,
        "synthetic": 10, "estado.npz": _sha(b"npz"),
        "registro.json": _sha(b"{}"), "hechos.int8.onnx": _sha(head),
        "reconstruction_sha256": _sha(
            (real / "reconstruction.json").read_bytes())}), encoding="utf-8")
    (real / "learning.json").write_text(json.dumps({
        "conversations": 1541, "added": 3465, "changed": 0, "skipped": 0,
        "methods": {"RULE_ASSISTED_TEXT": 3465},
        "annotations_sha256": _sha(b"anotaciones"),
        "human_confirmations_added": 0,
        "original_weights_reproduced": False, "selected": False}),
        encoding="utf-8")

    informe = loc.locate([str(tmp_path)], amplio=False)
    for name in contents:
        assert informe["minilm"][name]["verificado"]["ruta"] == str(mini / name)
    rechazados = {Path(r["ruta"]).name: r for r in informe["rechazados"]}
    assert set(rechazados) == {"config.json", "tokenizer.json"}
    assert "Whisper" in rechazados["config.json"]["motivo"]
    assert informe["cabeza_onnx_hechos"]["verificado"]["sha256_ok"] is True

    destino = tmp_path / "modelos_reparados_r78"
    rep = loc.repair(informe, destino)
    assert (destino / "mini" / "model_quint8_avx2.onnx").read_bytes() == contents["model_quint8_avx2.onnx"]
    assert (destino / "incremental" / "real01" / "hechos.int8.onnx").exists()
    # Originales intactos, segunda pasada no sobrescribe.
    rep2 = loc.repair(informe, destino)
    assert all(list(a.values())[0]["accion"] == "ya_existia_no_sobrescrito"
               for a in rep2["acciones"])


def test_ensambla_cinco_partes_verificadas(tmp_path, monkeypatch):
    model = b"MODELO-EN-PARTES" * 64
    contents = {"config.json": b"{}", "tokenizer.json": b"{}",
                "model_quint8_avx2.onnx": model}
    _patch_spec(monkeypatch, contents)
    folder = tmp_path / "Descargas" / "minilm_manual"
    folder.mkdir(parents=True)
    (folder / "config.json").write_bytes(b"{}")
    (folder / "tokenizer.json").write_bytes(b"{}")
    chunk = len(model) // 5
    for i in range(5):
        part = model[i * chunk:(i + 1) * chunk] if i < 4 else model[4 * chunk:]
        (folder / f"model_quint8_avx2.onnx.part{i:03d}").write_bytes(part)
    informe = loc.locate([str(tmp_path)], amplio=False)
    assert informe["minilm"]["partes"][0]["completas_5"] is True
    assert informe["minilm"]["model_quint8_avx2.onnx"]["verificado"] is None
    destino = tmp_path / "reparados"
    loc.repair(informe, destino)
    assembled = destino / "mini" / "model_quint8_avx2.onnx"
    assert assembled.read_bytes() == model
    assert loc.sha256(assembled) == _sha(model)


def test_sin_componentes_degradado_sin_inventar(tmp_path, monkeypatch):
    rep_mod = _load("reparar_preflight_r78")
    monkeypatch.setattr(rep_mod, "locate",
                        lambda extra=None, amplio=True: loc.locate([str(tmp_path)], amplio=False))
    informe = rep_mod.diagnose([str(tmp_path)], tmp_path / "dest")
    assert informe["estado_final_segundo_motor"] == "DEGRADADO"
    assert informe["inferencia"]["ok"] is False
    assert informe["descargas_realizadas"] is False
    assert informe["audios_procesados"] == 0
    assert any("hechos.int8.onnx" in f["archivo"] for f in informe["faltantes"])
    assert "Whisper" in informe["causa_raiz_sha256_ok_false"]


def test_preflight_no_toma_genericos_whisper(tmp_path, monkeypatch):
    validar = _load("validar_r78")
    whisper = tmp_path / "models" / "small"
    whisper.mkdir(parents=True)
    (whisper / "model.bin").write_bytes(b"w")
    (whisper / "config.json").write_bytes(b"x" * 2257)
    (whisper / "tokenizer.json").write_bytes(b"y" * 2203239)
    monkeypatch.chdir(tmp_path)
    pf = validar.preflight(str(tmp_path / "models"))
    assert pf["estado"] == "DEGRADADO"
    assert pf["minilm"]["config.json"]["sha256_ok"] is False
    assert pf["minilm"]["config.json"]["bytes_esperados"] == 645
    assert pf["minilm"]["tokenizer.json"]["bytes_esperados"] == 9081518
    assert pf["inferencia"]["ok"] is False
