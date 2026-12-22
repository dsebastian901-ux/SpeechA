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
  autorización explícita a carpeta nueva). Identidad autorizada: SOLO
  ``incremental/real01``, la etapa ``real`` del entrenamiento r76
  (backbone -> semillas -> real con llamadas reales; ``real_readout``
  parte de semillas y exporta ``real01`` con ``learning.json``).
  ``incremental/semillas`` es la etapa intermedia sintética (semillas +
  diálogos, ``previous=None``, todo sintético, sin ``learning.json``):
  jamás sustituye a real01 ni se presenta como tal. La identidad se
  valida conjuntamente (ONNX + manifiesto ``version.json`` + etiquetas
  + ``learning.json`` + ``reconstruction.json`` + cadena ``previous``),
  sin hardcodear el hash privado: la fuente de identidad es el propio
  manifiesto de entrenamiento junto a la carpeta ``real01``.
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
import tempfile
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from identidad_real01 import REAL01_SHA256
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
# Identidad de la cabeza autorizada. Etapa final del entrenamiento r76:
# backbone -> semillas (sintético) -> real01 (llamadas reales). El Detector
# de validación r76/r78 carga incremental/real01; semillas nunca lo sustituye.
ETAPA_AUTORIZADA = "real01"
ETAPA_SEMILLAS = "semillas"
# Etiquetas del contrato del detector (conversation_core/sequential/
# contract.py FIELDS); version.json guarda schema=digest(FIELDS). Se
# reproduce aquí porque el paquete portable es autónomo; una prueba de
# regresión lo contrasta contra el contrato real del repositorio.
ETIQUETAS_CABEZA = {
    "actor": "GESTOR TITULAR FAMILIAR TERCERO DESCONOCIDO".split(),
    "intencion": "IDENTIFICAR NEGOCIAR INFORMAR LOCALIZAR ACLARAR CONTACTAR OTRO".split(),
    "accion": ("IDENTIDAD DESCONOCIMIENTO AUSENCIA OFERTA COMPROMISO "
               "TENTATIVA RECHAZO RETRACTACION PAGO_PREVIO PAGO_NEGADO "
               "COMPROBANTE MEDIO RECADO_PROPUESTO RECADO_ACEPTADO "
               "RECADO_RECHAZADO AVISO_GENERAL IMPORTE MORA_DETALLADA "
               "CONSENTIMIENTO TRANSFERENCIA QUEJA ARCO PRESION OTRO").split(),
    "tiempo": "PASADO PRESENTE FUTURO INCIERTO".split(),
    "condicion": "NINGUNA CONDICIONAL PREGUNTA INCIERTA".split(),
    "aceptacion": "SI NO NO_APLICA DUDOSA".split(),
    "negacion": "SI NO DUDOSA".split(),
}
SCHEMA_ETIQUETAS = hashlib.sha256(json.dumps(
    ETIQUETAS_CABEZA, ensure_ascii=False, sort_keys=True,
    separators=(",", ":")).encode()).hexdigest()
FUENTE_IDENTIDAD = (
    "manifiesto de entrenamiento junto a incremental/real01: "
    "version.json (hashes hechos/estado/registro, schema de etiquetas, "
    "encoder, previous=sha256 del version.json de semillas, conteos "
    "sintéticos/reales) + learning.json (conversaciones reales) + "
    "reconstruction.json; sin hash privado hardcodeado")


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


def _es_sha256(valor) -> bool:
    return isinstance(valor, str) and len(valor) == 64 and all(
        c in "0123456789abcdef" for c in valor.lower())


def clasificar_cabeza(path: Path) -> dict:
    """Identidad conjunta de una cabeza hechos.int8.onnx.

    Autorizada solo si es la etapa real01 del entrenamiento con llamadas
    reales y todo concuerda: carpeta real01, version.json con hashes de
    hechos/estado/registro, schema de etiquetas del contrato, encoder,
    previous (cadena desde semillas), conteos no todo sintéticos,
    learning.json de conversaciones reales y reconstruction.json íntegro.
    Una cabeza de semillas se clasifica como tal y nunca como real01.
    """
    path = Path(path)
    folder = path.parent
    bloqueos: list[str] = []
    if path.is_symlink() or any(p.is_symlink() for p in path.parents):bloqueos.append('Enlace no permitido para identidad real01')
    digest = sha256(path) if path.is_file() else None
    if digest != REAL01_SHA256:
        bloqueos.append('SHA de cabeza distinto del real01 autorizado por la usuaria')
    meta = None
    version = folder / "version.json"
    if version.is_file():
        try:
            meta = json.loads(version.read_text(encoding="utf-8-sig"))
            if not isinstance(meta, dict):
                meta = None
                bloqueos.append("version.json no es un objeto JSON")
        except Exception as exc:
            bloqueos.append(f"version.json ilegible: {type(exc).__name__}")
    else:
        bloqueos.append("sin version.json hermano (manifiesto ausente)")
    learning = None
    if (folder / "learning.json").is_file():
        try:
            learning = json.loads(
                (folder / "learning.json").read_text(encoding="utf-8-sig"))
        except Exception:
            bloqueos.append("learning.json ilegible")
    if learning is not None and not isinstance(learning,dict):
        learning=None;bloqueos.append("learning.json no es un objeto")
    if meta is not None:
        if meta.get("hechos.int8.onnx") != digest:
            bloqueos.append("hash de hechos.int8.onnx no coincide con "
                            "version.json (manifiesto cruzado o alterado)")
        for nombre in ("estado.npz", "registro.json"):
            hermano = folder / nombre
            if not hermano.is_file():
                bloqueos.append(f"falta {nombre} del paquete de la etapa")
            elif meta.get(nombre) != sha256(hermano):
                bloqueos.append(f"hash de {nombre} no coincide con "
                                "version.json (paquete mezclado)")
        if meta.get("schema") != SCHEMA_ETIQUETAS:
            bloqueos.append("schema de etiquetas no coincide con el "
                            "contrato del detector")
        if not _es_sha256(meta.get("encoder")):
            bloqueos.append("encoder ausente o inválido en version.json")
        if not _es_sha256(meta.get("previous")):
            bloqueos.append("sin cadena previous hacia semillas "
                            "(previous ausente: etapa inicial/sintética)")
        total = meta.get("total")
        sinteticos = meta.get("synthetic")
        if not isinstance(total, int) or total <= 0:
            bloqueos.append("total de entrenamiento ausente o inválido")
        elif not isinstance(sinteticos, int) or sinteticos >= total:
            bloqueos.append("entrenamiento todo sintético "
                            "(sin llamadas reales incorporadas)")
        agregados = meta.get("added")
        corregidos = meta.get("corrected")
        if not (isinstance(agregados, int) and isinstance(corregidos, int)
                and agregados + corregidos > 0):
            bloqueos.append("sin hechos reales agregados/corregidos "
                            "en version.json")
        rec = folder / "reconstruction.json"
        if not rec.is_file():
            bloqueos.append("sin reconstruction.json de la etapa real")
        else:
            if meta.get("reconstruction_sha256") != sha256(rec):
                bloqueos.append("reconstruction.json no coincide con "
                                "version.json")
            try:
                spec = json.loads(rec.read_text(encoding="utf-8-sig"))
                if spec.get("schema") != "mrs-r75-reconstructed-backbone-1" \
                        or spec.get("original_weights_reproduced") is not False:
                    bloqueos.append("reconstruction.json de origen inválido")
                privacidad = spec.get("privacy_sha256")
                if privacidad:
                    prior = folder / "privacy" / "hechos.int8.onnx"
                    if not prior.is_file() or sha256(prior) != privacidad:
                        bloqueos.append("cabeza de privacidad no coincide "
                                        "con reconstruction.json")
            except Exception:
                bloqueos.append("reconstruction.json ilegible")
    if learning is None:
        if not any("learning" in b for b in bloqueos):
            bloqueos.append("sin learning.json (no acredita etapa real "
                            "con llamadas reales)")
    elif not (isinstance(learning.get("conversations"), int)
              and learning["conversations"] > 0
              and _es_sha256(learning.get("annotations_sha256"))
              and isinstance(learning.get("methods"), dict)):
        bloqueos.append("learning.json sin conversaciones reales/"
                        "anotaciones verificables")
    nombre_carpeta = folder.name.lower()
    es_semillas = nombre_carpeta == ETAPA_SEMILLAS or (
        meta is not None and not _es_sha256(meta.get("previous"))
        and isinstance(meta.get("total"), int)
        and meta.get("synthetic") == meta.get("total")
        and learning is None)
    if nombre_carpeta != ETAPA_AUTORIZADA:
        bloqueos.append(f"carpeta de etapa '{folder.name}' no es "
                        f"'{ETAPA_AUTORIZADA}' autorizada")
    if es_semillas:
        etapa = ETAPA_SEMILLAS
    elif nombre_carpeta == ETAPA_AUTORIZADA and not bloqueos:
        etapa = "real01_autorizada"
    elif nombre_carpeta == ETAPA_AUTORIZADA:
        etapa = "real01_incompatible"
    else:
        etapa = "desconocida"
    return {
        "ruta": str(path), "bytes": path.stat().st_size if path.is_file() else None,
        "sha256_obtenido": digest,
        "sha256_esperado": meta.get("hechos.int8.onnx") if meta else None,
        "sha256_ok": bool(meta) and meta.get("hechos.int8.onnx") == digest,
        "version_json": str(version) if version.is_file() else None,
        "etapa_detectada": etapa,
        "autorizada": etapa == "real01_autorizada",
        "bloqueos_identidad": bloqueos,
        "identidad": {
            "etapa": etapa,
            "sha256_hechos": digest,
            "previous_semillas_sha256": meta.get("previous") if meta else None,
            "schema_etiquetas": meta.get("schema") if meta else None,
            "encoder": meta.get("encoder") if meta else None,
            "total": meta.get("total") if meta else None,
            "sinteticos": meta.get("synthetic") if meta else None,
            "agregados_reales": meta.get("added") if meta else None,
            "corregidos_reales": meta.get("corrected") if meta else None,
            "conversaciones_reales": (learning.get("conversations")
                                      if isinstance(learning, dict) else None),
            "fuente_identidad": FUENTE_IDENTIDAD,
        },
    }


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
    # Cabeza de hechos: SOLO real01 autorizada verifica. Semillas (etapa
    # intermedia sintética) se reporta rechazada con motivo y jamás se
    # selecciona ni se presenta como real01, aunque su manifiesto coincida.
    cabeza = {"ruta_esperada": "<privado>/models/incremental/real01/hechos.int8.onnx",
              "etapa_autorizada": ETAPA_AUTORIZADA,
              "fuente_identidad": FUENTE_IDENTIDAD,
              "candidatos": [], "verificado": None, "rechazadas": [],
              "solo_semillas": False, "estado_npz": []}
    for path in found.get("hechos.int8.onnx", []):
        # La cabeza de privacidad dentro de real01/privacy es copia de la
        # etapa anterior por diseño; no es candidata a cabeza principal.
        if path.parent.name.lower() == "privacy":
            continue
        cand = clasificar_cabeza(path)
        cabeza["candidatos"].append(cand)
        if not cand["autorizada"]:
            cabeza["rechazadas"].append({
                "ruta": cand["ruta"], "etapa_detectada": cand["etapa_detectada"],
                "sha256_obtenido": cand["sha256_obtenido"],
                "motivo": ("cabeza de semillas (etapa intermedia sintética); "
                           "no sustituye a real01 entrenada con llamadas "
                           "reales" if cand["etapa_detectada"] == ETAPA_SEMILLAS
                           else "identidad real01 no acreditada: "
                           + "; ".join(cand["bloqueos_identidad"]))})
    autorizadas = [c for c in cabeza["candidatos"] if c["autorizada"]]
    if autorizadas:
        # Original del privado antes que la copia en modelos_reparados.
        autorizadas.sort(key=lambda c: (
            "modelos_reparados_r78" in c["ruta"].replace("\\", "/"),
            c["ruta"].lower()))
        cabeza["verificado"] = autorizadas[0]
        cabeza["identidad_autorizada"] = autorizadas[0]["identidad"]
    cabeza["solo_semillas"] = bool(cabeza["candidatos"]) and all(
        c["etapa_detectada"] == ETAPA_SEMILLAS for c in cabeza["candidatos"])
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
    expected=sha256(src)
    if dest.exists():
        if dest.is_symlink() or sha256(dest)!=expected:raise ValueError('Destino existente incompatible; no sobrescrito: '+str(dest))
        return {"destino":str(dest),"accion":"ya_existia_no_sobrescrito","sha256":expected,"coincide_origen":True}
    with src.open('rb') as source, dest.open('xb') as target:shutil.copyfileobj(source,target)
    if sha256(dest)!=expected or sha256(src)!=expected:raise ValueError('Copia incompleta o fuente modificada')
    return {"destino":str(dest),"accion":"copiado_verificado","sha256":expected}


def repair(informe: dict, destino: Path) -> dict:
    """Copia/ensambla solo archivos verificados a carpeta nueva.

    Nunca sobrescribe ni mueve originales. Devuelve rutas reparadas.
    """
    destino = Path(destino)
    candidatos=[]
    for fname in ("config.json","tokenizer.json","model_quint8_avx2.onnx"):
        ver=informe['minilm'][fname]['verificado']
        if ver:candidatos.append((Path(ver['ruta']),destino/'mini'/fname))
    head=informe['cabeza_onnx_hechos']['verificado']
    if head:
        origin=Path(head['ruta']).parent
        for source in origin.rglob('*'):
            if source.is_file():candidatos.append((source,destino/'incremental/real01'/source.relative_to(origin)))
    conflict=any((destino/'mini'/n).is_file() and sha256(destino/'mini'/n)!=spec['sha256'] for n,spec in MINILM_SPEC.items())
    if conflict or any(target.exists() and sha256(source)!=sha256(target) for source,target in candidatos):
        destino.parent.mkdir(parents=True,exist_ok=True)
        destino=Path(tempfile.mkdtemp(prefix=destino.name+'-verificado-',dir=destino.parent))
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
    if ver_head and ver_head.get("autorizada"):
        actual=clasificar_cabeza(Path(ver_head["ruta"]))
        if not actual["autorizada"]:raise ValueError("La fuente real01 cambió después de localizarla")
        # Paquete completo de la etapa real01 (el Detector exige version +
        # reconstruction + privacy; la identidad exige estado/registro).
        origen = Path(ver_head["ruta"]).parent
        for nombre in ("hechos.int8.onnx", "version.json", "learning.json",
                       "reconstruction.json", "estado.npz", "registro.json"):
            fuente = origen / nombre
            if fuente.is_file():
                acciones.append({nombre: _copy_identity(
                    fuente, real_dest / nombre)})
        privacidad = origen / "privacy" / "hechos.int8.onnx"
        if privacidad.is_file():
            acciones.append({"privacy/hechos.int8.onnx": _copy_identity(
                privacidad, real_dest / "privacy" / "hechos.int8.onnx")})
    return {"carpeta_modelos_reparados": str(destino), "acciones": acciones,
            "identidad_cabeza": (ver_head.get("identidad")
                                 if ver_head else None)}


def verificar_destino(destino):
    destino=Path(destino);mini={}
    for name,spec in MINILM_SPEC.items():
        p=destino/'mini'/name
        mini[name]={'ruta':str(p),'sha256_obtenido':sha256(p) if p.is_file() and not p.is_symlink() else None}
        mini[name]['ok']=mini[name]['sha256_obtenido']==spec['sha256']
    p=destino/'incremental/real01/hechos.int8.onnx'
    head=clasificar_cabeza(p)
    return {'mini':mini,'cabeza':head,'ok':all(v['ok'] for v in mini.values()) and head['autorizada']}


def _copy_identity(src: Path, dest: Path) -> dict:
    return _copy_verified(src,dest)


def inference_probe(mini_dir: Path, real_dir: Path,
                    identidad_esperada: dict | None = None) -> dict:
    """Inferencia real MiniLM + cabeza real01. Presencia no basta.

    Antes de cargar se revalida la identidad conjunta de la cabeza en
    ``real_dir``: una copia de semillas ahí bloquea la inferencia.
    """
    clasificacion = clasificar_cabeza(Path(real_dir) / "hechos.int8.onnx") \
        if (Path(real_dir) / "hechos.int8.onnx").is_file() else None
    result = {"ejecutada": False, "ok": False,
              "identidad_cabeza": (clasificacion["identidad"]
                                   if clasificacion else None)}
    if clasificacion is None or not clasificacion["autorizada"]:
        result["error"] = ("cabeza no autorizada en la carpeta de "
                           "inferencia: " + (
                               clasificacion["etapa_detectada"] + " "
                               + "; ".join(clasificacion["bloqueos_identidad"])
                               if clasificacion else "ausente"))
        return result
    if identidad_esperada and identidad_esperada.get("sha256_hechos") \
            != clasificacion["sha256_obtenido"]:
        result["error"] = ("hash de la cabeza a inferir distinto de la "
                           "identidad real01 verificada en preflight")
        return result
    try:
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer
        from identidad_real01 import instalar_guardia_onnx
        sesiones=instalar_guardia_onnx()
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
        result["sesiones_real01"]=sesiones
        if not sesiones:raise ValueError("Falta recibo de sesión real01")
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
