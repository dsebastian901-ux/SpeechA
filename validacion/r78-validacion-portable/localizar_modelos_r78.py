#!/usr/bin/env python3
"""Localizador/reparador de modelos ONNX r78 (MiniLM + cabeza de hechos).

Causa raíz del DEGRADADO en Windows (e533300): el preflight buscaba
``config.json``/``tokenizer.json`` genéricos bajo la carpeta de modelos
Whisper y tomaba los de Whisper (2,257 y 2,203,239 bytes) como si fueran
MiniLM (645 y 9,081,518 bytes esperados); además nunca buscaba en el
directorio privado r76 (``models/mini`` + ``models/incremental/real01``).

Este módulo:
- Busca solo en raíces acotadas conocidas (privado r75/r76, Descargas,
  Documentos, Escritorio, C:\\MRS_Desarrollo\\SpeechA, carpeta del paquete),
  sin escaneo indiscriminado del disco, sin seguir enlaces simbólicos y
  saltando venv/site-packages/.git.
- Solo acepta un config/tokenizer como MiniLM si el contexto lo respalda
  (carpeta ``mini``/``minilm*``, hermano ``model_quint8_avx2.onnx`` o sus
  partes, o tamaño exacto esperado) Y el SHA-256 coincide. Los genéricos
  de Whisper se reportan como rechazados con motivo, nunca se usan.
- Localiza ``model_quint8_avx2.onnx`` o sus cinco partes ``.part000``-
  ``.part004`` (verificar_importar.py r75) y nombres compatibles, siempre
  verificando identidad por SHA-256 antes de usarlos.
- Localiza la cabeza ``hechos.int8.onnx`` + ``version.json`` (también
  dentro de ZIP de respaldo, solo listando; extracción únicamente con
  autorización explícita a carpeta nueva).
- Repara solo lo recuperable copiando archivos VERIFICADOS a una carpeta
  nueva ``modelos_reparados_r78`` (o ensamblando las partes ahí); nunca
  sobrescribe ni mueve instalaciones anteriores, nunca descarga.
- Prueba inferencia real MiniLM + cabeza; COMPLETO solo si todo verifica
  y la inferencia corre. Sin Internet.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import zipfile
from pathlib import Path

# MiniLM autorizado: sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
# revisión e8f8c211226b894fcb81acc59f3b34ba3efd5f42, Apache-2.0
# (minilm_manual/archivos.json y manifest.json del detector).
MINILM_SPEC = {
    "config.json": {"bytes": 645,
                    "sha256": "6300193cb75e01cf80c96decef7187dfb33094d97cc1490b7ead6ff134476e4e"},
    "tokenizer.json": {"bytes": 9081518,
                       "sha256": "2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8"},
    "model_quint8_avx2.onnx": {"bytes": 118453870,
                               "sha256": "98a01d88b7de996cdea58c32ca71208c09968d143798814b2ea09d3439dc334f"},
}
MINILM_ORIGEN = {
    "repositorio": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    "revision": "e8f8c211226b894fcb81acc59f3b34ba3efd5f42",
    "licencia": "Apache-2.0",
    "archivo_remoto_modelo": "onnx/model_quint8_avx2.onnx",
}
PRIVATE_NAMES = ("mrs-r76-privado", "mrs-r75-reconstruccion",
                 "MRS_R75_Reconstruccion", "MRS_Speech_Privado",
                 "mrs-r75-respaldos")
SKIP_DIRS = {"site-packages", ".git", "__pycache__", "node_modules",
             ".venv", "venv", "mrs-r76-venv-py310", "mrs-r76-venv-py311",
             "mrs-r76-venv-py312", "mrs-r76-venv-py313"}
TARGET_NAMES = {"config.json", "tokenizer.json", "model_quint8_avx2.onnx",
                "hechos.int8.onnx", "version.json", "estado.npz",
                "model.onnx", "model_quantized.onnx"}
MAX_DIRS = 30000


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def default_roots(extra: list[str] | None = None, amplio: bool = True) -> list[Path]:
    roots: list[Path] = []
    for value in (extra or []):
        roots.append(Path(value))
    for key in ("MRS_R78_RAICES",):
        for value in os.environ.get(key, "").split(os.pathsep):
            if value.strip():
                roots.append(Path(value.strip()))
    for key in ("MRS_R76_PRIVADO", "MRS_R76_MINILM", "MRS_MODELOS"):
        if os.environ.get(key):
            roots.append(Path(os.environ[key]))
    home = Path.home()
    for base in (home / "Documents", home / "Documentos", home / "Downloads",
                 home / "Descargas", home / "Desktop", home / "Escritorio", home):
        for name in PRIVATE_NAMES:
            roots.append(base / name)
        if amplio:
            roots.append(base)
    roots.append(Path(r"C:\MRS_Desarrollo\SpeechA"))
    roots.append(Path.cwd())
    roots.append(Path(__file__).resolve().parent)
    seen, out = set(), []
    for root in roots:
        try:
            key = str(root)
        except Exception:
            continue
        if key not in seen and root.is_dir() and not root.is_symlink():
            seen.add(key)
            out.append(root)
    return out


def _walk(root: Path, max_depth: int = 6):
    """Recorrido acotado: profundidad, sin symlinks, sin venv/.git."""
    visited = 0
    stack = [(root, 0)]
    while stack:
        folder, depth = stack.pop()
        visited += 1
        if visited > MAX_DIRS:
            return
        try:
            entries = sorted(folder.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            continue
        for entry in entries:
            if entry.is_symlink():
                continue
            if entry.is_dir():
                if depth < max_depth and entry.name.lower() not in SKIP_DIRS \
                        and not entry.name.lower().startswith("mrs-r76-venv"):
                    stack.append((entry, depth + 1))
            elif entry.is_file():
                yield entry


def _is_minilm_context(path: Path) -> bool:
    parent = path.parent
    if parent.name.lower() in ("mini",) or "minilm" in parent.name.lower():
        return True
    if (parent / "model_quint8_avx2.onnx").is_file():
        return True
    if any((parent / f"model_quint8_avx2.onnx.part{i:03d}").is_file()
           for i in range(5)):
        return True
    spec = MINILM_SPEC.get(path.name)
    return bool(spec and path.stat().st_size == spec["bytes"])


def _reject_reason(path: Path) -> str:
    spec = MINILM_SPEC.get(path.name)
    size = path.stat().st_size
    low = str(path).lower()
    if (path.parent / "model.bin").is_file() or "whisper" in low \
            or path.parent.name.lower() in ("small", "medium"):
        return (f"archivo genérico de Whisper ({size} bytes; MiniLM espera "
                f"{spec['bytes'] if spec else '?'}), no es MiniLM")
    return (f"sin contexto MiniLM y tamaño {size} distinto del esperado "
            f"{spec['bytes'] if spec else '?'}; no se acepta sin verificar")


def locate(extra_roots: list[str] | None = None, amplio: bool = True) -> dict:
    """Localiza candidatos sin modificar nada. Devuelve informe completo."""
    roots = default_roots(extra_roots, amplio=amplio)
    found: dict[str, list[Path]] = {name: [] for name in TARGET_NAMES}
    parts: dict[str, list[Path]] = {}
    zips: list[Path] = []
    seen_files: set[str] = set()
    for root in roots:
        for path in _walk(root):
            key = str(path)
            if key in seen_files:
                continue
            seen_files.add(key)
            name = path.name
            if name in TARGET_NAMES:
                found[name].append(path)
            elif name.startswith("model_quint8_avx2.onnx.part"):
                parts.setdefault(str(path.parent), []).append(path)
            elif path.suffix.lower() == ".zip" and (
                    "respaldo" in name.lower() or "mrs_r7" in name.lower()
                    or "corpus" in name.lower()):
                zips.append(path)

    informe: dict = {
        "raices_buscadas": [str(r) for r in roots],
        "minilm": {}, "cabeza_onnx_hechos": {}, "respaldos_zip": [],
        "rechazados": [],
    }
    # MiniLM: solo contexto válido + SHA exacto cuenta como verificado.
    for fname, spec in MINILM_SPEC.items():
        entry = {"esperado_bytes": spec["bytes"], "esperado_sha256": spec["sha256"],
                 "ruta_esperada": f"<privado>/models/mini/{fname}",
                 "candidatos": [], "verificado": None}
        for path in found.get(fname, []):
            if fname in ("config.json", "tokenizer.json") \
                    and not _is_minilm_context(path):
                informe["rechazados"].append(
                    {"ruta": str(path), "bytes": path.stat().st_size,
                     "motivo": _reject_reason(path)})
                continue
            digest = sha256(path)
            cand = {"ruta": str(path), "bytes": path.stat().st_size,
                    "sha256_obtenido": digest,
                    "sha256_ok": digest == spec["sha256"]}
            entry["candidatos"].append(cand)
            if cand["sha256_ok"] and entry["verificado"] is None:
                entry["verificado"] = cand
        informe["minilm"][fname] = entry
    # Nombres compatibles del modelo: identidad solo por SHA.
    compat = []
    for name in ("model.onnx", "model_quantized.onnx"):
        for path in found.get(name, []):
            if "mini" not in str(path.parent).lower():
                continue
            digest = sha256(path)
            compat.append({"ruta": str(path), "bytes": path.stat().st_size,
                           "sha256_obtenido": digest,
                           "es_model_quint8_avx2": digest == MINILM_SPEC["model_quint8_avx2.onnx"]["sha256"]})
    informe["minilm"]["nombres_compatibles"] = compat
    for cand in compat:
        if cand["es_model_quint8_avx2"] \
                and informe["minilm"]["model_quint8_avx2.onnx"]["verificado"] is None:
            informe["minilm"]["model_quint8_avx2.onnx"]["verificado"] = {
                "ruta": cand["ruta"], "bytes": cand["bytes"],
                "sha256_obtenido": cand["sha256_obtenido"], "sha256_ok": True,
                "nota": "nombre compatible con identidad SHA verificada"}
    # Cinco partes del modelo.
    partes_info = []
    for folder, plist in sorted(parts.items()):
        names = sorted(p.name for p in plist)
        complete = names == [f"model_quint8_avx2.onnx.part{i:03d}" for i in range(5)]
        partes_info.append({"carpeta": folder, "partes": names,
                            "completas_5": complete,
                            "bytes_total": sum(p.stat().st_size for p in plist)})
    informe["minilm"]["partes"] = partes_info
    # Cabeza de hechos + version.json hermano.
    cabeza = {"ruta_esperada": "<privado>/models/incremental/real01/hechos.int8.onnx",
              "candidatos": [], "verificado": None, "estado_npz": []}
    for path in found.get("hechos.int8.onnx", []):
        version = path.parent / "version.json"
        cand = {"ruta": str(path), "bytes": path.stat().st_size,
                "sha256_obtenido": sha256(path),
                "version_json": str(version) if version.is_file() else None,
                "sha256_esperado": None, "sha256_ok": False}
        if version.is_file():
            try:
                meta = json.loads(version.read_text(encoding="utf-8-sig"))
                cand["sha256_esperado"] = meta.get("hechos.int8.onnx")
                cand["sha256_ok"] = cand["sha256_esperado"] == cand["sha256_obtenido"]
            except Exception as exc:  # version.json ilegible: no se acepta
                cand["error_version_json"] = type(exc).__name__
        cabeza["candidatos"].append(cand)
        if cand["sha256_ok"] and cabeza["verificado"] is None:
            cabeza["verificado"] = cand
    cabeza["estado_npz"] = [str(p) for p in found.get("estado.npz", [])]
    informe["cabeza_onnx_hechos"] = cabeza
    # Respaldos ZIP: solo listar miembros relevantes, sin extraer.
    for zpath in zips[:20]:
        try:
            with zipfile.ZipFile(zpath) as zf:
                members = [m for m in zf.namelist()
                           if m.endswith(("hechos.int8.onnx", "version.json",
                                          "model_quint8_avx2.onnx", "estado.npz"))
                           or "/mini/" in m]
            if members:
                informe["respaldos_zip"].append(
                    {"ruta": str(zpath), "miembros_relevantes": members[:30]})
        except Exception:
            continue
    return informe


def _copy_verified(src: Path, dest: Path) -> dict:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        return {"destino": str(dest), "accion": "ya_existia_no_sobrescrito",
                "sha256": sha256(dest)}
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    shutil.copyfile(src, tmp)
    os.replace(tmp, dest)
    return {"destino": str(dest), "accion": "copiado_verificado",
            "sha256": sha256(dest)}


def repair(informe: dict, destino: Path) -> dict:
    """Copia/ensambla solo archivos verificados a carpeta nueva.

    Nunca sobrescribe ni mueve originales. Devuelve rutas reparadas.
    """
    destino = Path(destino)
    acciones = []
    mini_dest = destino / "mini"
    real_dest = destino / "incremental" / "real01"
    for fname in ("config.json", "tokenizer.json"):
        ver = informe["minilm"][fname]["verificado"]
        if ver:
            acciones.append({fname: _copy_verified(Path(ver["ruta"]), mini_dest / fname)})
    ver_model = informe["minilm"]["model_quint8_avx2.onnx"]["verificado"]
    if ver_model:
        acciones.append({"model_quint8_avx2.onnx": _copy_verified(
            Path(ver_model["ruta"]), mini_dest / "model_quint8_avx2.onnx")})
    else:
        for partes in informe["minilm"].get("partes", []):
            if not partes["completas_5"]:
                continue
            folder = Path(partes["carpeta"])
            target = mini_dest / "model_quint8_avx2.onnx"
            if target.exists():
                acciones.append({"model_quint8_avx2.onnx": {
                    "destino": str(target), "accion": "ya_existia_no_sobrescrito",
                    "sha256": sha256(target)}})
                break
            mini_dest.mkdir(parents=True, exist_ok=True)
            tmp = target.with_suffix(".onnx.tmp")
            with tmp.open("wb") as out:
                for i in range(5):
                    with (folder / f"model_quint8_avx2.onnx.part{i:03d}").open("rb") as fh:
                        shutil.copyfileobj(fh, out)
            digest = sha256(tmp)
            expected = MINILM_SPEC["model_quint8_avx2.onnx"]["sha256"]
            if digest != expected:
                tmp.unlink()
                acciones.append({"model_quint8_avx2.onnx": {
                    "accion": "partes_rechazadas_sha_no_coincide",
                    "sha256_obtenido": digest, "sha256_esperado": expected}})
            else:
                os.replace(tmp, target)
                acciones.append({"model_quint8_avx2.onnx": {
                    "destino": str(target), "accion": "ensamblado_5_partes_verificado",
                    "sha256": digest}})
            break
    ver_head = informe["cabeza_onnx_hechos"]["verificado"]
    if ver_head:
        acciones.append({"hechos.int8.onnx": _copy_verified(
            Path(ver_head["ruta"]), real_dest / "hechos.int8.onnx")})
        if ver_head.get("version_json"):
            acciones.append({"version.json": _copy_verified(
                Path(ver_head["version_json"]), real_dest / "version.json")})
    return {"carpeta_modelos_reparados": str(destino), "acciones": acciones}


def inference_probe(mini_dir: Path, real_dir: Path) -> dict:
    """Inferencia real MiniLM + cabeza. Presencia no basta."""
    result = {"ejecutada": False, "ok": False}
    try:
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer
    except Exception as exc:
        result["error"] = f"dependencia ausente: {type(exc).__name__}: {exc}"
        return result
    result["onnxruntime"] = ort.__version__
    try:
        tok = Tokenizer.from_file(str(mini_dir / "tokenizer.json"))
        encoded = tok.encode("Verificación local del segundo motor de cobranza.")
        ids = np.array([encoded.ids], dtype=np.int64)
        data = {"input_ids": ids, "attention_mask": np.ones_like(ids),
                "token_type_ids": np.array([encoded.type_ids], dtype=np.int64)}
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        encoder = ort.InferenceSession(str(mini_dir / "model_quint8_avx2.onnx"),
                                       opts, providers=["CPUExecutionProvider"])
        raw = encoder.run(None, {x.name: data[x.name] for x in encoder.get_inputs()})[0]
        if raw.ndim != 3 or raw.shape[2] != 384 or not np.isfinite(raw).all():
            raise ValueError(f"salida MiniLM inesperada: {raw.shape}")
        vectors = raw.sum(axis=1)
        vectors = vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-8)
        head = ort.InferenceSession(str(real_dir / "hechos.int8.onnx"),
                                    opts, providers=["CPUExecutionProvider"])
        logits = head.run(None, {"x": vectors.astype(np.float32)})[0]
        if not np.isfinite(logits).all() or logits.size == 0:
            raise ValueError("salida de la cabeza no finita o vacía")
        result.update(ejecutada=True, ok=True,
                      forma_encoder=list(raw.shape),
                      forma_cabeza=list(logits.shape),
                      norma_embedding=float(np.linalg.norm(vectors)))
    except Exception as exc:
        result.update(ejecutada=True, ok=False,
                      error=f"{type(exc).__name__}: {exc}")
    return result


def dependencies() -> dict:
    import importlib.metadata
    import importlib.util
    pins = {"onnxruntime": None, "onnx": "1.19.1", "tokenizers": "0.23.3",
            "numpy": None, "faster-whisper": "1.2.1", "ctranslate2": "4.9.3",
            "av": "15.1.0", "openpyxl": "3.1.5"}
    out = {}
    for name, pin in pins.items():
        try:
            version = importlib.metadata.version(name)
            presente = True
        except Exception:
            version = None
            presente = importlib.util.find_spec(name.replace("-", "_")) is not None
        out[name] = {"presente": presente, "version": version,
                     "pin_autorizado": pin,
                     "pin_ok": (version == pin) if pin else None,
                     "nota": ("onnxruntime autorizado: 1.32.0 (Python 3.11-3.13) "
                              "o 1.23.2 (Python 3.10), requirements-win64.txt"
                              if name == "onnxruntime" else None)}
    return out
