#!/usr/bin/env python3
"""Resolución integral del entorno Windows r78 (solo biblioteca estándar).

Causa raíz del DEGRADADO en Windows (bfa2961): ``REPARAR_PREFLIGHT_R78.cmd``
e ``INICIAR_VALIDACION_R78.cmd`` ejecutaban ``py -3`` (el Python del sistema,
sin numpy) en lugar del venv r76 ya validado (``mrs-r76-venv-py312``), y la
comprobación de dependencias no bloqueaba por el inventario completo, así que
cada ejecución descubría una dependencia distinta.

Este módulo corre con cualquier Python "bootstrap" sin dependencias y:

- Identifica el ejecutable bootstrap (``sys.executable``) y localiza los
  entornos virtuales previos (r76-py312 y variantes r75-r78, privado,
  Descargas/Documentos/Escritorio, ``C:\\MRS_Desarrollo\\SpeechA``, paquete),
  con búsqueda acotada, sin modificarlos.
- Prueba cada candidato en subproceso importando TODAS las dependencias de
  ambos motores en una sola pasada (numpy, onnx, onnxruntime, tokenizers,
  ctranslate2, faster-whisper, av, openpyxl, jsonschema, huggingface-hub) y
  reporta juntos todos los faltantes, errores de importación y pines que no
  coinciden con el conjunto autorizado para su Python/arquitectura.
- Prioriza reutilizar un entorno compatible previamente validado (puntúa
  completitud, pines, Python 3.12 x64 y venv r76), persiste la elección en
  ``entorno_validado_r78.json`` junto al paquete y la REVALIDA en cada
  arranque; REPARAR e INICIAR usan ese mismo entorno, sin depender del PATH.
- Si ningún candidato está completo, busca primero paquetes locales
  (wheelhouse/caché pip). Solo con ruedas locales verificadas y confirmación
  crea un venv aislado nuevo junto al paquete e instala con ``--no-index``
  (sin Internet, sin tocar instalaciones existentes). Sin ruedas locales no
  descarga nada: deja el diagnóstico completo y la acción exacta.
- Ejecuta la inferencia real (MiniLM + cabeza ONNX y Whisper small/medium
  sobre silencio generado localmente) en el entorno elegido. La presencia de
  archivos no basta para declarar COMPLETO.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import struct
import subprocess
import sys
from pathlib import Path

# Inventario según imports reales de ambos motores (prueba_r77 PRUEBA_MODULES
# + requirements-win64.txt r76). Pines autorizados por versión de Python.
# (import, distribución, uso, pines por menor de Python o pin fijo o None)
DEPENDENCIAS = [
    ("numpy", "numpy", "segundo motor e inferencia",
     {10: "2.2.6", 11: "2.4.6", 12: "2.5.5", 13: "2.5.5"}),
    ("onnxruntime", "onnxruntime", "MiniLM y cabeza ONNX",
     {10: "1.23.2", 11: "1.32.0", 12: "1.32.0", 13: "1.32.0"}),
    ("onnx", "onnx", "validación/exportación ONNX", "1.19.1"),
    ("tokenizers", "tokenizers", "tokenizador MiniLM", "0.23.3"),
    ("faster_whisper", "faster-whisper", "Whisper small/medium", "1.2.1"),
    ("ctranslate2", "ctranslate2", "motor Whisper", "4.9.3"),
    ("av", "av", "decodificación de audio", "15.1.0"),
    ("openpyxl", "openpyxl", "Excel modalidad A y reportes", "3.1.5"),
    ("jsonschema", "jsonschema", "contratos/evidencia", "4.23.0"),
    ("huggingface_hub", "huggingface-hub",
     "transitiva de faster-whisper (solo modelos locales)", None),
]
# Presentes en el programa operativo/entrenamiento; se reportan pero no
# bloquean el piloto portable (no los importan ambos motores en inferencia).
OPCIONALES = [
    ("torch", "torch"), ("customtkinter", "customtkinter"),
    ("PIL", "Pillow"), ("docx", "python-docx"), ("pptx", "python-pptx"),
    ("cryptography", "cryptography"), ("imageio_ffmpeg", "imageio-ffmpeg"),
]
PYTHON_SOPORTADO = (10, 11, 12, 13)  # 3.10-3.13, conjunto verificado win_amd64
ARCH_OK = {"amd64", "x86_64", "x64"}
VENV_NAMES = tuple(
    [f"mrs-r76-venv-py3{m}" for m in (12, 13, 11, 10)]
    + [f"mrs-r77-venv-py3{m}" for m in (12, 13, 11, 10)]
    + [f"mrs-r78-venv-py3{m}" for m in (12, 13, 11, 10)]
    + ["entorno_r78_venv", ".venv", "venv", "r76-py312"])
SELECCION_FILE = "entorno_validado_r78.json"

_PROBE_CODE = r"""
import importlib, importlib.metadata, importlib.util, json, platform, struct, sys
spec = json.loads(sys.stdin.read())
out = {"executable": sys.executable,
       "version": list(sys.version_info[:3]),
       "machine": platform.machine(), "bits": struct.calcsize("P") * 8,
       "prefix": sys.prefix, "base_prefix": getattr(sys, "base_prefix", sys.prefix),
       "es_venv": sys.prefix != getattr(sys, "base_prefix", sys.prefix),
       "dependencias": {}, "opcionales": {}}
for mod, dist in spec["requeridas"]:
    entry = {"presente": False, "version": None, "error": None}
    try:
        importlib.import_module(mod)
        entry["presente"] = True
    except Exception as exc:
        entry["error"] = f"{type(exc).__name__}: {exc}"
    try:
        entry["version"] = importlib.metadata.version(dist)
    except Exception:
        pass
    out["dependencias"][dist] = entry
for mod, dist in spec["opcionales"]:
    entry = {"presente": importlib.util.find_spec(mod) is not None,
             "version": None}
    try:
        entry["version"] = importlib.metadata.version(dist)
    except Exception:
        pass
    out["opcionales"][dist] = entry
print(json.dumps(out))
"""

_INFERENCE_CODE = r"""
import hashlib, json, struct, sys, tempfile, time, wave, socket, uuid
def sin_red(*args,**kwargs):raise RuntimeError("OPERACION_100_POR_CIENTO_LOCAL")
socket.socket.connect=sin_red
socket.socket.connect_ex=sin_red
socket.create_connection=sin_red
from pathlib import Path
spec = json.loads(sys.stdin.read())
sys.dont_write_bytecode=True
sys.pycache_prefix=str(Path(spec["guard_dir"])/(".no-cache-"+uuid.uuid4().hex))
result = {"ejecutada": False, "ok": False, "minilm_cabeza": None,
          "whisper": {}, "identidad_cabeza": None}
# Identidad al cargar: el hash de la cabeza a inferir debe ser el real01
# verificado en preflight; una copia de semillas bloquea antes de cargar.
if spec.get("real_dir") and spec.get("cabeza_sha256_esperado"):
    _head = Path(spec["real_dir"]) / "hechos.int8.onnx"
    _digest = hashlib.sha256(_head.read_bytes()).hexdigest() \
        if _head.is_file() else None
    result["identidad_cabeza"] = {
        "etapa_esperada": "real01",
        "sha256_esperado": spec["cabeza_sha256_esperado"],
        "sha256_obtenido": _digest,
        "ok": _digest == spec["cabeza_sha256_esperado"]}
    if not result["identidad_cabeza"]["ok"]:
        result["error"] = ("identidad de cabeza no coincide con real01 "
                           "verificada; inferencia bloqueada")
        print(json.dumps(result)); sys.exit(0)
try:
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer
except Exception as exc:
    result["error"] = f"dependencia ausente: {type(exc).__name__}: {exc}"
    print(json.dumps(result)); sys.exit(0)
sys.path.insert(0,spec['guard_dir'])
from identidad_real01 import instalar_guardia_onnx
sesiones=instalar_guardia_onnx()
result["ejecutada"] = True
ok = True
if spec.get("mini_dir") and spec.get("real_dir"):
    t0 = time.time()
    try:
        mini, real = Path(spec["mini_dir"]), Path(spec["real_dir"])
        tok = Tokenizer.from_file(str(mini / "tokenizer.json"))
        enc = tok.encode("Verificación local del segundo motor de cobranza.")
        ids = np.array([enc.ids], dtype=np.int64)
        data = {"input_ids": ids, "attention_mask": np.ones_like(ids),
                "token_type_ids": np.array([enc.type_ids], dtype=np.int64)}
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2; opts.inter_op_num_threads = 1
        encoder = ort.InferenceSession(str(mini / "model_quint8_avx2.onnx"),
                                       opts, providers=["CPUExecutionProvider"])
        raw = encoder.run(None, {x.name: data[x.name]
                                 for x in encoder.get_inputs()})[0]
        if raw.ndim != 3 or raw.shape[2] != 384 or not np.isfinite(raw).all():
            raise ValueError(f"salida MiniLM inesperada: {raw.shape}")
        mask = data["attention_mask"].astype(np.float32)
        vectors = (raw * mask[:, :, None]).sum(axis=1) / np.maximum(
            mask.sum(axis=1, keepdims=True), 1e-8)
        vectors = vectors / np.maximum(
            np.linalg.norm(vectors, axis=1, keepdims=True), 1e-8)
        head = ort.InferenceSession(str(real / "hechos.int8.onnx"), opts,
                                    providers=["CPUExecutionProvider"])
        logits = head.run(None, {"x": vectors.astype(np.float32)})[0]
        if not np.isfinite(logits).all() or logits.size == 0:
            raise ValueError("salida de la cabeza no finita o vacía")
        result["minilm_cabeza"] = {
            "ok": True, "forma_encoder": list(raw.shape),
            "forma_cabeza": list(logits.shape),
            "norma_embedding": float(np.linalg.norm(vectors)),
            "onnxruntime": ort.__version__,
            "segundos": round(time.time() - t0, 3)}
    except Exception as exc:
        ok = False
        result["minilm_cabeza"] = {"ok": False,
                                   "error": f"{type(exc).__name__}: {exc}"}
if spec.get("whisper"):
    try:
        from faster_whisper import WhisperModel
        with tempfile.TemporaryDirectory() as tmp:
            wav = str(Path(tmp) / "silencio.wav")
            with wave.open(wav, "wb") as fh:
                fh.setnchannels(1); fh.setsampwidth(2); fh.setframerate(16000)
                fh.writeframes(b"\x00\x00" * 8000)  # 0.5 s de silencio local
            for name, folder in spec["whisper"].items():
                t0 = time.time()
                try:
                    try:
                        model = WhisperModel(folder, device="cpu",
                                             compute_type="int8",
                                             local_files_only=True)
                    except TypeError:
                        model = WhisperModel(folder, device="cpu",
                                             compute_type="int8")
                    segments, info = model.transcribe(
                        wav, beam_size=1, vad_filter=False, language="es")
                    count = sum(1 for _ in segments)
                    result["whisper"][name] = {
                        "ok": True, "ruta": folder, "segmentos_silencio": count,
                        "segundos": round(time.time() - t0, 3)}
                    del model
                except Exception as exc:
                    ok = False
                    result["whisper"][name] = {
                        "ok": False, "ruta": folder,
                        "error": f"{type(exc).__name__}: {exc}"}
    except Exception as exc:
        ok = False
        result["whisper"] = {"error": f"{type(exc).__name__}: {exc}"}
result["sesiones_real01"]=sesiones
result["ok"] = bool(ok and sesiones and (result["minilm_cabeza"] or {}).get("ok", False)
                    and all(v.get("ok") for v in result["whisper"].values()
                            if isinstance(v, dict)))
print(json.dumps(result))
"""


def pin_para(dist: str, version_menor: int | None) -> str | None:
    for _mod, name, _uso, pins in DEPENDENCIAS:
        if name == dist:
            if isinstance(pins, dict):
                return pins.get(version_menor)
            return pins
    return None


def _run(cmd, input_text=None, timeout=300):
    proc = subprocess.run(cmd, input=input_text, capture_output=True,
                          text=True, encoding="utf-8", timeout=timeout, env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1",PYTHONUTF8="1",HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1"))
    return proc.returncode, proc.stdout or "", proc.stderr or ""


def probe_python(python: str, runner=None) -> dict:
    """Importa todo el inventario en el candidato; nunca lo modifica."""
    runner = runner or _run
    spec = {"requeridas": [[m, d] for m, d, _u, _p in DEPENDENCIAS],
            "opcionales": [list(o) for o in OPCIONALES]}
    try:
        code, stdout, stderr = runner([str(python), "-I", "-B", "-X", "utf8", "-c", _PROBE_CODE],
                                      json.dumps(spec), 240)
        data = json.loads(stdout.strip().splitlines()[-1])
    except Exception as exc:
        return {"ruta": str(python), "ejecutable": False,
                "error": f"{type(exc).__name__}: {exc}",
                "dependencias": {}, "bloqueos": [
                    f"no se pudo ejecutar el candidato: {exc}"],
                "completo": False, "puntaje": -1000}
    return evaluar_probe(str(python), data)


def evaluar_probe(ruta: str, data: dict) -> dict:
    version = data.get("version") or [0, 0, 0]
    menor = version[1] if len(version) > 1 else None
    bloqueos: list[str] = []
    if version[:1] != [3] or menor not in PYTHON_SOPORTADO:
        bloqueos.append(
            f"Python {'.'.join(map(str, version))} sin conjunto verificado "
            "win_amd64 (se requiere 3.10-3.13, preferente 3.12)")
    machine = str(data.get("machine") or "")
    if machine.lower() not in ARCH_OK or data.get("bits") != 64:
        bloqueos.append(
            f"arquitectura {machine or '?'} {data.get('bits')} bits; "
            "se requiere Windows x64 (AMD64, 64 bits)")
    deps = {}
    pin_ok_count = 0
    for mod, dist, uso, _pins in DEPENDENCIAS:
        entry = dict((data.get("dependencias") or {}).get(dist)
                     or {"presente": False, "version": None, "error": "sin datos"})
        pin = pin_para(dist, menor)
        entry.update(modulo=mod, uso=uso, pin_autorizado=pin,
                     pin_ok=(entry.get("version") == pin) if pin else None)
        if not entry["presente"]:
            bloqueos.append(
                f"falta {dist} ({mod}): {entry.get('error') or 'no importable'}")
        elif pin and entry.get("version") != pin:
            bloqueos.append(
                f"{dist} {entry.get('version')} no coincide con el pin "
                f"autorizado {pin} para Python 3.{menor}")
        elif pin:
            pin_ok_count += 1
        deps[dist] = entry
    es_r76 = "mrs-r76-venv" in ruta.replace("\\", "/").lower()
    puntaje = (10000 if not bloqueos else 0) - 100 * len(bloqueos) \
        + 10 * pin_ok_count + (50 if menor == 12 else 0) \
        + (40 if es_r76 else 0) + (5 if data.get("es_venv") else 0)
    return {"ruta": ruta, "ejecutable": True,
            "python": ".".join(map(str, version)), "version": version,
            "machine": machine, "bits": data.get("bits"),
            "prefix": data.get("prefix"), "es_venv": bool(data.get("es_venv")),
            "es_venv_r76": es_r76, "dependencias": deps,
            "opcionales": data.get("opcionales") or {},
            "bloqueos": bloqueos, "completo": not bloqueos,
            "puntaje": puntaje}


def _venv_pythons(folder: Path) -> list[Path]:
    return [folder / "Scripts" / "python.exe", folder / "bin" / "python"]


def _bases(raices, home: Path, paquete: Path) -> list[Path]:
    if raices:
        bases = [Path(r) for r in raices] + [paquete, paquete.parent]
    else:
        bases = [home / n for n in ("Documents", "Documentos", "Downloads",
                                    "Descargas", "Desktop", "Escritorio")]
        bases += [home, Path(r"C:\MRS_Desarrollo\SpeechA"),
                  Path(r"C:\MRS_Desarrollo"), paquete, paquete.parent,
                  Path.cwd()]
    seen, out = set(), []
    for base in bases:
        key = os.path.normcase(str(base))
        if key not in seen and base.is_dir() and not base.is_symlink():
            seen.add(key)
            out.append(base)
    return out


def leer_seleccion(paquete: Path) -> dict | None:
    try:
        data = json.loads((paquete / SELECCION_FILE).read_text(
            encoding="utf-8-sig"))
        return data if isinstance(data, dict) and data.get("python") else None
    except Exception:
        return None


def persistir_seleccion(paquete: Path, elegido: dict) -> dict:
    """Persiste el entorno validado; se revalida en cada arranque."""
    data = {"schema": "mrs-r78-entorno-validado-1",
            "python": elegido["ruta"], "version_python": elegido.get("python"),
            "machine": elegido.get("machine"),
            "dependencias": {d: v.get("version") for d, v in
                             elegido.get("dependencias", {}).items()},
            "nota": "Revalidado en cada arranque; REPARAR e INICIAR usan "
                    "este mismo entorno."}
    destino = paquete / SELECCION_FILE
    try:
        tmp = destino.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        os.replace(tmp, destino)
        return {"persistido": True, "ruta": str(destino), "datos": data}
    except OSError as exc:
        return {"persistido": False, "ruta": str(destino),
                "error": f"{type(exc).__name__}: {exc}", "datos": data}


def descubrir_candidatos(raices=None, paquete=None, home=None,
                         incluir_sistema=True, runner=None) -> list[dict]:
    """Candidatos acotados con su origen; no ejecuta ni modifica nada."""
    paquete = Path(paquete) if paquete else Path(__file__).resolve().parent
    home = Path(home) if home else Path.home()
    found: dict[str, dict] = {}

    def add(path, origen, persistido=False):
        if not path:
            return
        p = Path(path)
        if not p.is_file():
            return
        key = os.path.normcase(str(p))
        entry = found.setdefault(key, {"ruta": str(p), "origenes": [],
                                       "persistido": False})
        if origen not in entry["origenes"]:
            entry["origenes"].append(origen)
        entry["persistido"] = entry["persistido"] or persistido

    seleccion = leer_seleccion(paquete)
    if seleccion:
        add(seleccion["python"], "entorno_validado_r78.json (revalidar)",
            persistido=True)
    if os.environ.get("MRS_R78_PYTHON"):
        add(os.environ["MRS_R78_PYTHON"], "MRS_R78_PYTHON")
    if os.environ.get("VIRTUAL_ENV"):
        for py in _venv_pythons(Path(os.environ["VIRTUAL_ENV"])):
            add(py, "VIRTUAL_ENV activo")
    add(sys.executable, "bootstrap actual (sys.executable)")
    for base in _bases(raices, home, paquete):
        for py in _venv_pythons(base):
            add(py, f"venv en {base}")
        for name in VENV_NAMES:
            for py in _venv_pythons(base / name):
                add(py, f"venv conocido {name} en {base}")
        try:
            children = [p for p in base.iterdir()
                        if p.is_dir() and not p.is_symlink()]
        except OSError:
            children = []
        for child in children:
            low = child.name.lower()
            if "venv" in low or low.startswith(("mrs-r7", "entorno")):
                for py in _venv_pythons(child):
                    add(py, f"venv detectado {child.name} en {base}")
            # El venv r76 vive junto al privado: también un nivel dentro de
            # carpetas del proyecto/instalaciones anteriores.
            if low in ("speech", "speecha", "mrs_speech_analytics_v3.6.19_revision",
                       "proyecto", "validacion"):
                for name in VENV_NAMES:
                    for py in _venv_pythons(child / name):
                        add(py, f"venv conocido {name} en {child}")
    if incluir_sistema and not raices:
        runner = runner or _run
        for cmd in (["py", "-3.12"], ["py", "-3"], ["python"], ["python3"]):
            exe = shutil.which(cmd[0])
            if not exe:
                continue
            try:
                code, stdout, _err = runner(
                    [exe, *cmd[1:], "-c",
                     "import sys; print(sys.executable)"], None, 60)
                if code == 0 and stdout.strip():
                    add(stdout.strip().splitlines()[-1],
                        f"resuelto por {' '.join(cmd)}")
            except Exception:
                continue
    return list(found.values())


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def buscar_wheelhouse(raices=None, paquete=None, home=None) -> dict:
    """Ruedas locales verificables; nunca descarga ni instala por sí solo."""
    paquete = Path(paquete) if paquete else Path(__file__).resolve().parent
    home = Path(home) if home else Path.home()
    dirs: list[Path] = []
    for base in _bases(raices, home, paquete):
        dirs += [base, base / "wheelhouse", base / "wheels",
                 base / "paquetes", base / "dependencias"]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        dirs.append(Path(local) / "pip" / "cache")
    wheels = []
    seen = set()
    for folder in dirs:
        if not folder.is_dir() or folder.is_symlink():
            continue
        try:
            entries = list(folder.iterdir())
        except OSError:
            continue
        for entry in entries:
            candidates = [entry] if entry.is_file() else (
                list(entry.glob("*.whl")) if entry.is_dir()
                and "wheel" in entry.name.lower() else [])
            for wheel in candidates:
                if wheel.suffix.lower() != ".whl":
                    continue
                key = os.path.normcase(str(wheel))
                if key in seen:
                    continue
                seen.add(key)
                parts = wheel.name[:-4].split("-")
                if len(parts) < 5:
                    continue
                wheels.append({
                    "ruta": str(wheel), "distribucion": parts[0].replace("_", "-").lower(),
                    "version": parts[1], "python_tag": parts[-3],
                    "abi_tag": parts[-2], "platform_tag": parts[-1],
                    "bytes": wheel.stat().st_size, "sha256": _sha256(wheel)})
    return {"carpetas_revisadas": [str(d) for d in dirs if d.is_dir()],
            "ruedas": wheels}


def cobertura_wheelhouse(wheelhouse: dict, version_menor: int) -> dict:
    """Qué pines requeridos cubren las ruedas locales para ese Python."""
    cubiertas, faltantes = {}, []
    for _mod, dist, _uso, _pins in DEPENDENCIAS:
        pin = pin_para(dist, version_menor)
        matches = []
        for wheel in wheelhouse.get("ruedas", []):
            if wheel["distribucion"] != dist.lower():
                continue
            if pin and wheel["version"] != pin:
                continue
            tag = wheel["python_tag"].lower()
            plat = wheel["platform_tag"].lower()
            if tag not in (f"cp3{version_menor}", "py3", "py2.py3") \
                    and not tag.startswith(f"cp3{version_menor}"):
                continue
            if plat not in ("win_amd64", "any"):
                continue
            matches.append(wheel)
        if matches:
            cubiertas[dist] = matches[0]
        else:
            faltantes.append({"distribucion": dist, "pin_autorizado": pin})
    return {"cubiertas": cubiertas, "faltantes": faltantes,
            "completa": not faltantes}


def crear_venv_aislado(base_python: str, destino: Path, wheelhouse_dir: Path,
                       version_menor: int, runner=None) -> dict:
    """Venv nuevo junto al paquete, solo ruedas locales (--no-index).

    Nunca sobrescribe un destino existente ni toca instalaciones previas.
    """
    runner = runner or _run
    destino = Path(destino)
    if destino.exists():
        return {"creado": False,
                "motivo": f"el destino ya existe y no se sobrescribe: {destino}"}
    pins = []
    for _mod, dist, _uso, _p in DEPENDENCIAS:
        pin = pin_para(dist, version_menor)
        pins.append(f"{dist}=={pin}" if pin else dist)
    pasos = []
    code, out, err = runner([str(base_python), "-m", "venv", str(destino)],
                            None, 600)
    pasos.append({"paso": "crear venv", "codigo": code,
                   "salida": (out + err)[-1000:]})
    if code != 0:
        return {"creado": False, "pasos": pasos,
                "motivo": "no se pudo crear el venv aislado"}
    venv_python = next((str(p) for p in _venv_pythons(destino) if p.is_file()),
                       None)
    if not venv_python:
        return {"creado": False, "pasos": pasos,
                "motivo": "venv creado sin ejecutable localizable"}
    code, out, err = runner(
        [venv_python, "-m", "pip", "install", "--no-index", "--no-cache-dir",
         "--find-links", str(wheelhouse_dir), *pins], None, 1800)
    pasos.append({"paso": "pip install --no-index (sin Internet)",
                   "codigo": code, "salida": (out + err)[-3000:]})
    return {"creado": code == 0, "venv": str(destino),
            "python": venv_python, "pins": pins, "pasos": pasos,
            "motivo": None if code == 0 else
            "pip no resolvió solo con ruedas locales; ver salida (faltan "
            "ruedas/transitivas en el wheelhouse). No se descargó nada."}


def resolver_entorno(raices=None, paquete=None, home=None, runner=None,
                     ask=None, rapido=False) -> dict:
    """Un solo diagnóstico: todos los candidatos y todos los bloqueos."""
    paquete = Path(paquete) if paquete else Path(__file__).resolve().parent
    descubiertos = descubrir_candidatos(raices, paquete, home,
                                        runner=runner)
    # Persistido primero: en arranque rápido (INICIAR) basta revalidarlo;
    # el reparador prueba todos y reporta todos los bloqueos.
    descubiertos.sort(key=lambda c: not c["persistido"])
    candidatos = []
    for cand in descubiertos:
        evaluado = probe_python(cand["ruta"], runner=runner)
        evaluado["origenes"] = cand["origenes"]
        evaluado["persistido"] = cand["persistido"]
        if cand["persistido"]:
            evaluado["puntaje"] += 30
        candidatos.append(evaluado)
        if rapido and cand["persistido"] and evaluado["completo"]:
            break
    candidatos.sort(key=lambda c: c["puntaje"], reverse=True)
    elegido = candidatos[0] if candidatos else None
    wheelhouse = buscar_wheelhouse(raices, paquete, home)
    reparacion = None
    if elegido and not elegido["completo"] and ask is not None:
        menor = (elegido.get("version") or [3, 12])[1]
        # Base para un venv nuevo: Python compatible preferente 3.12 x64,
        # aunque le falten dependencias (no se modifica esa instalación).
        bases = [c for c in candidatos if c.get("ejecutable")
                 and (c.get("version") or [0, 0])[1] in PYTHON_SOPORTADO
                 and str(c.get("machine", "")).lower() in ARCH_OK
                 and c.get("bits") == 64]
        bases.sort(key=lambda c: ((c.get("version") or [0, 0])[1] == 12,
                                  not c.get("es_venv")), reverse=True)
        if bases:
            menor = bases[0]["version"][1]
            cobertura = cobertura_wheelhouse(wheelhouse, menor)
            wheelhouse["cobertura"] = cobertura
            if cobertura["completa"]:
                carpeta_ruedas = Path(
                    next(iter(cobertura["cubiertas"].values()))["ruta"]).parent
                if ask("Se localizaron ruedas locales verificadas para todas "
                       "las dependencias. ¿Crear un venv aislado nuevo junto "
                       "al paquete e instalar solo desde esas ruedas, sin "
                       "Internet y sin tocar instalaciones existentes? [S/N]: "):
                    reparacion = crear_venv_aislado(
                        bases[0]["ruta"], paquete / "entorno_r78_venv",
                        carpeta_ruedas, menor, runner=runner)
                    if reparacion.get("python"):
                        nuevo = probe_python(reparacion["python"],
                                             runner=runner)
                        nuevo["origenes"] = ["venv aislado creado por el reparador"]
                        nuevo["persistido"] = False
                        candidatos.append(nuevo)
                        candidatos.sort(key=lambda c: c["puntaje"], reverse=True)
                        elegido = candidatos[0]
    if elegido and "cobertura" not in wheelhouse:
        menor = (elegido.get("version") or [3, 12])[1]
        if menor in PYTHON_SOPORTADO:
            wheelhouse["cobertura"] = cobertura_wheelhouse(wheelhouse, menor)
    completo = bool(elegido and elegido["completo"])
    persistencia = persistir_seleccion(paquete, elegido) if completo else None
    bloqueos = list(elegido["bloqueos"]) if elegido else [
        "no se localizó ningún Python candidato"]
    return {
        "python_bootstrap": sys.executable,
        "python_bootstrap_version": platform.python_version(),
        "estado_entorno": "COMPLETO" if completo else "DEGRADADO",
        "elegido": elegido, "candidatos": candidatos,
        "bloqueos": bloqueos, "wheelhouse": wheelhouse,
        "reparacion_entorno": reparacion, "persistencia": persistencia,
        "accion_exacta": (
            "Entorno validado y persistido; REPARAR e INICIAR lo reutilizan "
            "revalidándolo en cada arranque." if completo else
            "No continuar con el piloto. En una sola ejecución ya quedaron "
            "listados todos los bloqueos por candidato. Para resolver sin "
            "descargar paquete por dependencia: (a) verificar que el venv "
            "r76 (mrs-r76-venv-py312 junto a mrs-r76-privado) siga en la "
            "computadora, o (b) aportar un wheelhouse local con las ruedas "
            "win_amd64 de los pines autorizados y reejecutar "
            "REPARAR_PREFLIGHT_R78.cmd aceptando crear el venv aislado, o "
            "(c) autorizar expresamente la descarga documentada desde PyPI "
            "de esos pines (procedencia PyPI, licencias de cada paquete, "
            "versiones en 'bloqueos'/pines) para instalarla solo en un venv "
            "aislado nuevo. No se descargó ni se instaló nada."),
    }


def asegurar_entorno(script: Path, argv: list[str], paquete=None,
                     raices=None, runner=None, exec_fn=None) -> dict:
    """Reejecuta el script en el entorno validado si el actual no lo es.

    Ambos CMD arrancan con un bootstrap mínimo y llegan aquí: la selección
    persistida se revalida y, si otro candidato completo gana, se relanza
    ahí una sola vez (guarda anti-bucle por variable de entorno).
    """
    paquete = Path(paquete) if paquete else Path(script).resolve().parent
    informe = resolver_entorno(raices, paquete, runner=runner,
                               rapido=True)
    elegido = informe.get("elegido") or {}
    actual = os.path.normcase(str(Path(sys.executable)))
    destino = os.path.normcase(str(elegido.get("ruta") or ""))
    if (elegido.get("completo") and destino != actual
            and os.environ.get("MRS_R78_ENTORNO_REEXEC") != "1"):
        os.environ["MRS_R78_ENTORNO_REEXEC"] = "1"
        print(f"Usando el entorno validado: {elegido['ruta']} "
              f"(Python {elegido.get('python')})")
        (exec_fn or os.execv)(elegido["ruta"],
                              [elegido["ruta"], "-B", "-X", "utf8", str(Path(script).resolve()),
                               *argv])
    informe["reejecutado_en_entorno_validado"] = bool(
        elegido.get("completo") and destino == actual)
    return informe


def localizar_whisper(raices=None, paquete=None, home=None) -> dict:
    """Carpetas small/medium con model.bin; líneas base sin modificar."""
    paquete = Path(paquete) if paquete else Path(__file__).resolve().parent
    home = Path(home) if home else Path.home()
    roots = []
    for key in ("MRS_MODELOS", "WHISPER_MODELS"):
        if os.environ.get(key):
            roots.append(Path(os.environ[key]))
    roots.append(Path(r"C:\MRS_Desarrollo\SpeechA\proyecto"
                      r"\MRS_Speech_Analytics_v3.6.19_Revision\data\models"))
    roots += _bases(raices, home, paquete)
    found: dict[str, dict] = {}
    seen_roots = set()
    visited = 0
    for root in roots:
        key = os.path.normcase(str(root))
        if key in seen_roots or not root.is_dir() or root.is_symlink():
            continue
        seen_roots.add(key)
        stack = [(root, 0)]
        while stack and len(found) < 2:
            folder, depth = stack.pop()
            visited += 1
            if visited > 30000:
                break
            try:
                entries = sorted(folder.iterdir(),
                                 key=lambda p: p.name.lower())
            except OSError:
                continue
            names = {e.name.lower() for e in entries if e.is_file()}
            if "model.bin" in names:
                low = str(folder).lower().replace("\\", "/")
                for name in ("small", "medium"):
                    if name in low and name not in found:
                        model_bin = folder / "model.bin"
                        found[name] = {
                            "presente": True, "ruta": str(folder),
                            "model_bin": str(model_bin),
                            "bytes": model_bin.stat().st_size}
            if depth < 6:
                for entry in entries:
                    if entry.is_dir() and not entry.is_symlink() \
                            and os.path.normcase(str(entry)) not in seen_roots \
                            and entry.name.lower() not in (
                                "site-packages", ".git", "__pycache__") \
                            and "venv" not in entry.name.lower():
                        stack.append((entry, depth + 1))
    for name in ("small", "medium"):
        found.setdefault(name, {"presente": False, "ruta": None,
                                "model_bin": None, "bytes": None})
    return found


def ejecutar_inferencias(python: str, mini_dir=None, real_dir=None,
                         whisper: dict | None = None, runner=None,
                         timeout=900, cabeza_sha256_esperado=None) -> dict:
    """Inferencia real en el entorno elegido (subproceso, sin Internet).

    ``cabeza_sha256_esperado`` es la identidad real01 verificada en
    preflight: el subproceso la contrasta antes de cargar la cabeza.
    """
    from identidad_real01 import REAL01_SHA256, inferencia_acreditada
    if cabeza_sha256_esperado!=REAL01_SHA256:
        return {'ok':False,'ejecutada':False,'error':'Identidad esperada no es la autorizada por la usuaria'}
    runner = runner or _run
    spec = {"guard_dir":str(Path(__file__).resolve().parent),"mini_dir": str(mini_dir) if mini_dir else None,
            "real_dir": str(real_dir) if real_dir else None,
            "cabeza_sha256_esperado": cabeza_sha256_esperado,
            "whisper": {k: v["ruta"] for k, v in (whisper or {}).items()
                        if v.get("presente") and v.get("ruta")}}
    try:
        code, stdout, stderr = runner([str(python), "-I", "-B", "-X", "utf8", "-c", _INFERENCE_CODE],
                                      json.dumps(spec), timeout)
        data = json.loads(stdout.strip().splitlines()[-1])
        data["python_inferencia"] = str(python)
        data["codigo_salida"] = code
        data["ok"]=bool(code==0 and inferencia_acreditada(data) and (data.get("minilm_cabeza") or {}).get("ok") is True and all((data.get("whisper",{}).get(n) or {}).get("ok") is True for n in ("small","medium")))
        return data
    except Exception as exc:
        return {"ejecutada": False, "ok": False,
                "python_inferencia": str(python),
                "error": f"{type(exc).__name__}: {exc}"}
