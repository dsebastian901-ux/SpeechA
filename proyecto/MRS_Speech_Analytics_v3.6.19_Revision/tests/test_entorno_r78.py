"""Entorno integral Windows r78: un solo reparador, todos los bloqueos.

Reproduce el hallazgo real bfa2961: REPARAR corría con `py -3` (sin numpy)
en vez del venv r76 validado, inferencia no ejecutada y DEGRADADO.
"""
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


ent = _load("entorno_r78")

PINS_312 = {"numpy": "2.5.5", "onnxruntime": "1.32.0", "onnx": "1.19.1",
            "tokenizers": "0.23.3", "faster-whisper": "1.2.1",
            "ctranslate2": "4.9.3", "av": "15.1.0", "openpyxl": "3.1.5",
            "jsonschema": "4.23.0", "huggingface-hub": "0.26.0"}


def _probe_data(missing=(), versions=None, version=(3, 12, 4),
                machine="AMD64", bits=64):
    versions = {**PINS_312, **(versions or {})}
    deps = {}
    for _mod, dist, _uso, _pins in ent.DEPENDENCIAS:
        if dist in missing:
            deps[dist] = {"presente": False, "version": None,
                          "error": f"ModuleNotFoundError: No module named "
                                   f"'{dist.replace('-', '_')}'"}
        else:
            deps[dist] = {"presente": True, "version": versions[dist],
                          "error": None}
    return {"executable": "x", "version": list(version), "machine": machine,
            "bits": bits, "prefix": "x", "base_prefix": "y", "es_venv": True,
            "dependencias": deps, "opcionales": {}}


def _runner(mapping):
    """Runner falso: responde la sonda según la ruta del candidato."""
    def run(cmd, input_text=None, timeout=300):
        if "-c" in cmd and "requeridas" in (input_text or ""):
            data = mapping.get(str(cmd[0]))
            if data is None:  # bootstrap actual u otro: sin numpy ni onnx
                data = _probe_data(missing=("numpy", "onnx", "onnxruntime",
                                            "faster-whisper", "ctranslate2"))
            return 0, json.dumps(data), ""
        return 0, "", ""
    return run


def _make_venv(base: Path, name="mrs-r76-venv-py312") -> Path:
    py = base / name / "Scripts" / "python.exe"
    py.parent.mkdir(parents=True)
    py.write_bytes(b"fake-python")
    return py


def test_bootstrap_sin_numpy_reporta_todos_los_faltantes_juntos():
    ev = ent.evaluar_probe(
        r"C:\Python312\python.exe",
        _probe_data(missing=("numpy", "onnx", "onnxruntime",
                             "faster-whisper", "ctranslate2", "av")))
    assert ev["completo"] is False
    texto = " | ".join(ev["bloqueos"])
    for dist in ("numpy", "onnx", "onnxruntime", "faster-whisper",
                 "ctranslate2", "av"):
        assert f"falta {dist}" in texto  # una pasada, no uno por ejecución


def test_pin_y_arquitectura_bloquean():
    ev = ent.evaluar_probe("x", _probe_data(versions={"numpy": "1.26.4"}))
    assert any("pin autorizado 2.5.5" in b for b in ev["bloqueos"])
    ev = ent.evaluar_probe("x", _probe_data(machine="ARM64", bits=64))
    assert any("arquitectura" in b for b in ev["bloqueos"])
    ev = ent.evaluar_probe("x", _probe_data(version=(3, 14, 0)))
    assert any("sin conjunto verificado" in b for b in ev["bloqueos"])


def test_selecciona_r76_py312_sobre_bootstrap_y_persiste(tmp_path):
    docs = tmp_path / "Documents"
    venv_py = _make_venv(docs)
    (docs / "mrs-r76-privado").mkdir(parents=True)
    paquete = tmp_path / "paquete"
    paquete.mkdir()
    informe = ent.resolver_entorno(
        [str(docs)], paquete, runner=_runner({str(venv_py): _probe_data()}))
    assert informe["estado_entorno"] == "COMPLETO"
    assert informe["elegido"]["ruta"] == str(venv_py)
    assert informe["elegido"]["es_venv_r76"] is True
    # El bootstrap sin numpy queda reportado con todos sus bloqueos.
    bootstrap = [c for c in informe["candidatos"]
                 if c["ruta"] != str(venv_py)]
    assert bootstrap and any("falta numpy" in b
                             for c in bootstrap for b in c["bloqueos"])
    # Persistido para que INICIAR use el mismo entorno.
    seleccion = ent.leer_seleccion(paquete)
    assert seleccion["python"] == str(venv_py)


def test_mismo_entorno_validado_para_ambos_cmd(tmp_path, monkeypatch):
    docs = tmp_path / "Documents"
    venv_py = _make_venv(docs)
    paquete = tmp_path / "paquete"
    paquete.mkdir()
    runner = _runner({str(venv_py): _probe_data()})
    ent.resolver_entorno([str(docs)], paquete, runner=runner)
    # INICIAR: asegurar_entorno revalida el persistido y reejecuta ahí.
    monkeypatch.delenv("MRS_R78_ENTORNO_REEXEC", raising=False)
    llamadas = []
    informe = ent.asegurar_entorno(
        paquete / "validar_r78.py", ["--preflight"], paquete,
        raices=[str(docs)], runner=runner,
        exec_fn=lambda exe, args: llamadas.append((exe, args)))
    assert informe["elegido"]["ruta"] == str(venv_py)
    assert llamadas and llamadas[0][0] == str(venv_py)
    assert "--preflight" in llamadas[0][1]
    # Ambos CMD comparten bootstrap y scripts que usan el mismo módulo.
    reparar_cmd = (PKG / "REPARAR_PREFLIGHT_R78.cmd").read_text("utf-8")
    iniciar_cmd = (PKG / "INICIAR_VALIDACION_R78.cmd").read_text("utf-8")
    for cmd in (reparar_cmd, iniciar_cmd):
        assert "py -3" in cmd and "BOOT" in cmd
    assert "permitir-degradado" not in iniciar_cmd
    # El CMD ya no captura rutas ni concatena argumentos (hallazgos
    # 7661dba): delega en lanzar_r78.py, donde vive la puerta DEGRADADO.
    assert "set /p" not in iniciar_cmd and "lanzar_r78.py" in iniciar_cmd
    lanzar = (PKG / "lanzar_r78.py").read_text("utf-8")
    assert "DEGRADADO" in lanzar and "permitir-degradado" not in lanzar
    assert "entorno_r78" in (PKG / "validar_r78.py").read_text("utf-8")
    assert "entorno_r78" in (PKG / "reparar_preflight_r78.py").read_text("utf-8")


def test_wheelhouse_local_y_venv_aislado_sin_descarga(tmp_path):
    ruedas = tmp_path / "wheelhouse"
    ruedas.mkdir()
    for dist, version in PINS_312.items():
        tag = "py3-none-any" if dist in ("openpyxl", "jsonschema",
                                         "huggingface-hub") \
            else "cp312-cp312-win_amd64"
        (ruedas / f"{dist.replace('-', '_')}-{version}-{tag}.whl").write_bytes(b"w")
    wh = ent.buscar_wheelhouse([str(tmp_path)], tmp_path)
    cobertura = ent.cobertura_wheelhouse(wh, 12)
    assert cobertura["completa"] is True
    assert all(w["sha256"] for w in cobertura["cubiertas"].values())

    comandos = []

    def runner(cmd, input_text=None, timeout=300):
        comandos.append(list(cmd))
        if cmd[1:3] == ["-m", "venv"]:
            py = Path(cmd[3]) / "Scripts" / "python.exe"
            py.parent.mkdir(parents=True)
            py.write_bytes(b"fake")
        return 0, "ok", ""

    destino = tmp_path / "paquete" / "entorno_r78_venv"
    destino.parent.mkdir()
    res = ent.crear_venv_aislado("base-python", destino, ruedas, 12,
                                 runner=runner)
    assert res["creado"] is True
    pip_cmd = comandos[1]
    assert "--no-index" in pip_cmd and "--find-links" in pip_cmd
    assert "numpy==2.5.5" in pip_cmd and "onnxruntime==1.32.0" in pip_cmd
    # Nunca sobrescribe un destino existente.
    res2 = ent.crear_venv_aislado("base-python", destino, ruedas, 12,
                                  runner=runner)
    assert res2["creado"] is False and "no se sobrescribe" in res2["motivo"]


def test_sin_entorno_completo_diagnostico_unico_sin_inventar(tmp_path):
    docs = tmp_path / "Documents"
    docs.mkdir()
    paquete = tmp_path / "paquete"
    paquete.mkdir()
    informe = ent.resolver_entorno([str(docs)], paquete, runner=_runner({}))
    assert informe["estado_entorno"] == "DEGRADADO"
    assert any("falta numpy" in b for b in informe["bloqueos"])
    assert "no se instala" in informe["accion_exacta"]
    assert "crear el venv" not in informe["accion_exacta"]
    assert "No se descargó" in informe["accion_exacta"]
    assert ent.leer_seleccion(paquete) is None  # nada persistido si degrada


def test_inferencia_es_puerta_de_completo(tmp_path, monkeypatch):
    reparar = _load("reparar_preflight_r78")
    docs = tmp_path / "Documents"
    venv_py = _make_venv(docs)
    paquete = tmp_path / "paquete"
    paquete.mkdir()
    # Modelos verificados simulados vía monkeypatch del localizador.
    loc = _load("localizar_modelos_r78")
    mini = tmp_path / "priv" / "models" / "mini"
    mini.mkdir(parents=True)
    for name in ("config.json", "tokenizer.json", "model_quint8_avx2.onnx"):
        (mini / name).write_bytes(b"x")
    real = tmp_path / "priv" / "models" / "incremental" / "real01"
    real.mkdir(parents=True)
    (real / "hechos.int8.onnx").write_bytes(b"h")
    (real / "version.json").write_text("{}", encoding="utf-8")
    ver = lambda p: {"ruta": str(p), "bytes": 1, "sha256_obtenido": "a",
                     "sha256_ok": True, "version_json": str(real / "version.json"),
                     "sha256_esperado": "a"}
    informe_loc = {
        "minilm": {n: {"verificado": ver(mini / n), "ruta_esperada": "x",
                       "esperado_bytes": 1, "esperado_sha256": "a",
                       "candidatos": []}
                   for n in ("config.json", "tokenizer.json",
                             "model_quint8_avx2.onnx")},
        "cabeza_onnx_hechos": {"verificado": {
                                   **ver(real / "hechos.int8.onnx"),
                                   "autorizada": True,
                                   "etapa_detectada": "real01_autorizada",
                                   "identidad": {"etapa": "real01_autorizada",
                                                 "sha256_hechos": "a"}},
                               "identidad_autorizada": {
                                   "etapa": "real01_autorizada",
                                   "sha256_hechos": "a"},
                               "solo_semillas": False, "rechazadas": [],
                               "ruta_esperada": "x", "candidatos": [],
                               "estado_npz": []},
        "respaldos_zip": [], "rechazados": [], "raices_buscadas": []}
    informe_loc["minilm"]["partes"] = []
    informe_loc["minilm"]["nombres_compatibles"] = []
    monkeypatch.setattr(reparar, "locate", lambda extra=None: informe_loc)
    whisper = {n: {"presente": True, "ruta": str(tmp_path / n),
                   "model_bin": "x", "bytes": 1}
               for n in ("small", "medium")}
    monkeypatch.setattr(reparar, "localizar_whisper",
                        lambda raices=None, paquete=None: whisper)
    runner = _runner({str(venv_py): _probe_data()})

    def runner_inferencia_ok(cmd, input_text=None, timeout=300):
        if "mini_dir" in (input_text or ""):
            return 0, json.dumps({
                "ejecutada": True, "ok": True,
                "minilm_cabeza": {"ok": True},
                "whisper": {"small": {"ok": True},
                            "medium": {"ok": True}}}), ""
        return runner(cmd, input_text, timeout)

    ok = reparar.diagnose([str(docs)], tmp_path / "dest",
                          runner=runner_inferencia_ok, paquete=paquete)
    # A mocked ok=True does not accredit these dummy bytes/manifests.
    assert ok["estado_final_segundo_motor"] == "DEGRADADO"
    assert ok["python_elegido"] == str(venv_py)
    assert ok["inferencia"]["ejecutada"] is False

    def runner_inferencia_mal(cmd, input_text=None, timeout=300):
        if "mini_dir" in (input_text or ""):
            return 0, json.dumps({"ejecutada": True, "ok": False,
                                  "error": "boom"}), ""
        return runner(cmd, input_text, timeout)

    mal = reparar.diagnose([str(docs)], tmp_path / "dest2",
                           runner=runner_inferencia_mal, paquete=paquete)
    assert mal["estado_final_segundo_motor"] == "DEGRADADO"
    assert mal["bloqueos_todos"] and mal["inferencia"]["ok"] is False


def test_existing_deployed_ctranslate2_is_supported_without_reinstallation():
    # The exact unchanged Windows lock, not an arbitrary version range.
    lock=ROOT/'packaging/windows/requirements-win64.lock'
    assert 'ctranslate2==4.8.5' in lock.read_text()
    good=ent.evaluar_probe('fixture-python',_probe_data(versions={'ctranslate2':'4.8.5'}))
    assert good['completo'] and good['dependencias']['ctranslate2']['pin_ok']
    for unsupported in ('0.0.0','4.8.3'):
        bad=ent.evaluar_probe('fixture-python',_probe_data(versions={'ctranslate2':unsupported}))
        assert not bad['completo']
