"""Lanzador local Windows r76 para MRS Speech Analytics.

Orquesta, sin descargar MiniLM ni subir datos, las piezas ya existentes en r75:
verificar_importar.py, reconstruccion_entrenar.py, restaurar_reconstruccion.py,
evaluar_reconstruccion.py y respaldo_privado.py.

El corpus, las anotaciones, MiniLM, los pesos y los respaldos permanecen en un
directorio privado fuera del repositorio. Este archivo solo cuenta filas y
comprueba metadatos de procedencia; nunca imprime textos de conversaciones.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import platform
import shutil
import struct
import subprocess
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path

EXPECTED_CONVERSATIONS = 1541
EXPECTED_FRAGMENTS = 3475
EXPECTED_PARTITIONS = {"DEVELOPMENT": 2149, "VALIDATION": 737, "RESERVED_TEST": 657}
MINILM_FILES = ("config.json", "tokenizer.json", "model_quint8_avx2.onnx")
REQUIRED_MODULES = ("numpy", "onnxruntime", "tokenizers", "torch", "onnx",
                    "jsonschema")
# Conjuntos compatibles verificados contra PyPI (requires_python + wheel
# win_amd64 de cada pin) el 2026-12-16. El conjunto original de r75
# (onnxruntime 1.32.0, tokenizers 0.23.3, numpy 2.5.5, jsonschema 4.23.0,
# torch 2.6.0, onnx 1.19.1) solo coexiste en Python 3.12/3.13 x64:
# numpy 2.5.5 exige >=3.12 y torch 2.6.0/onnx 1.19.1 no tienen wheel
# cp314. En 3.11 numpy baja a 2.4.6 (ultima con wheel cp311); en 3.10
# onnxruntime baja a 1.23.2 (ultima con wheel cp310; es el maximo que el
# entorno de Daniela encontraba) y numpy a 2.2.6 (ultima cp310). El resto
# de pines se conserva en todos los conjuntos. Cada lista es de candidatos
# en orden: si la resolucion completa (pip --dry-run) del primero falla,
# se prueba el siguiente sin dar por buena una instalacion a medias.
DEPENDENCY_SETS: dict[tuple[int, int], list[list[str]]] = {
    (3, 12): [
        ["onnxruntime==1.32.0", "tokenizers==0.23.3", "numpy==2.5.5",
         "jsonschema==4.23.0", "torch==2.6.0", "onnx==1.19.1"],
        ["onnxruntime==1.23.2", "tokenizers==0.23.3", "numpy==2.4.6",
         "jsonschema==4.23.0", "torch==2.6.0", "onnx==1.19.1"],
    ],
    (3, 13): [
        ["onnxruntime==1.32.0", "tokenizers==0.23.3", "numpy==2.5.5",
         "jsonschema==4.23.0", "torch==2.6.0", "onnx==1.19.1"],
        ["onnxruntime==1.23.2", "tokenizers==0.23.3", "numpy==2.4.6",
         "jsonschema==4.23.0", "torch==2.6.0", "onnx==1.19.1"],
    ],
    (3, 11): [
        ["onnxruntime==1.32.0", "tokenizers==0.23.3", "numpy==2.4.6",
         "jsonschema==4.23.0", "torch==2.6.0", "onnx==1.19.1"],
        ["onnxruntime==1.23.2", "tokenizers==0.23.3", "numpy==2.2.6",
         "jsonschema==4.23.0", "torch==2.6.0", "onnx==1.19.1"],
    ],
    (3, 10): [
        ["onnxruntime==1.23.2", "tokenizers==0.23.3", "numpy==2.2.6",
         "jsonschema==4.23.0", "torch==2.6.0", "onnx==1.19.1"],
    ],
}
# Se prefiere el Python que conserva los pines originales r75.
PREFERRED_PYTHON = ((3, 12), (3, 13), (3, 11), (3, 10))
_STAGE_PYTHON = sys.executable


def stage_python() -> str:
    """Interprete del venv r76 para MiniLM/entrenamiento (tras prepararlo)."""
    return _STAGE_PYTHON
CORPUS_ZIP_NAME = "MRS_Corpus_Historico_Privado.zip"
# Códigos de salida diferenciados (el CMD solo ofrece instalar con el 3):
#   2 configuración/validación, 3 dependencias, 4 archivo faltante, 5 datos.
EXIT_CONFIG = 2
EXIT_DEPENDENCY = 3
EXIT_MISSING_FILE = 4
EXIT_DATA = 5


class LauncherError(RuntimeError):
    exit_code = EXIT_CONFIG
    kind = "configuración"


class DependencyError(LauncherError):
    """Falta Python o un paquete (numpy/onnxruntime/torch/onnx/tokenizers)."""
    exit_code = EXIT_DEPENDENCY
    kind = "dependencias"


class MissingFileError(LauncherError):
    """Falta un archivo local: ZIP del corpus, corpus, anotaciones o MiniLM."""
    exit_code = EXIT_MISSING_FILE
    kind = "archivo faltante"


class DataError(LauncherError):
    """Los archivos existen pero su contenido/conteos no son los esperados."""
    exit_code = EXIT_DATA
    kind = "datos no válidos"


def repo_root() -> Path:
    # validacion/r76-continuidad-speech/lanzador.py -> raíz del repositorio
    return Path(__file__).resolve().parents[2]


def incremental_dir(root: Path) -> Path:
    return (root / "validacion" / "r75-inteligencia-conversacional-20261213"
            / "especializado" / "incremental")


def is_inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def count_jsonl(path: Path) -> int:
    if not path.is_file():
        raise MissingFileError(f"Falta el archivo privado requerido: {path.name}")
    with path.open(encoding="utf-8") as stream:
        return sum(1 for line in stream if line.strip())


def validate_private_root(private: Path, root: Path,
                          expected_conversations: int = EXPECTED_CONVERSATIONS,
                          expected_fragments: int = EXPECTED_FRAGMENTS,
                          expected_partitions: dict | None = None) -> dict:
    """Valida conteos y separación de anotaciones sin exponer textos."""
    private = private.resolve()
    if is_inside(private, root):
        raise LauncherError(
            "El directorio privado está dentro del repositorio. "
            "Muévalo fuera de Git antes de continuar; no se entrenará ahí.")
    if not private.is_dir():
        raise MissingFileError(f"No existe el directorio privado: {private}")

    partitions = {}
    for name, expected in (expected_partitions or EXPECTED_PARTITIONS).items():
        found = count_jsonl(private / "corpus" / f"{name}.jsonl")
        partitions[name] = found
        if found != expected:
            raise DataError(
                f"Partición {name}: se esperaban {expected} conversaciones "
                f"y se encontraron {found}. No se entrena con un corpus distinto.")

    annotations = private / "annotations" / "training.jsonl"
    if not annotations.is_file():
        # Algunas copias restauradas conservan el nombre de la etapa reforzada.
        candidates = sorted(private.glob("annotations*/training.jsonl"))
        if len(candidates) != 1:
            raise MissingFileError(
                "No se localizó annotations/training.jsonl en el respaldo privado.")
        annotations = candidates[0]

    keys: set[str] = set()
    fragments = 0
    with annotations.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            item = json.loads(line)
            fragments += 1
            if item.get("human_verified") is not False:
                raise DataError(
                    "Una anotación asistida no declara human_verified=false. "
                    "Se detiene para no mezclarla con referencias humanas.")
            if item.get("origin") not in ("RULE_ASSISTED_TEXT", "BLIND_TEXT_HYPOTHESIS"):
                raise DataError(
                    "Origen de anotación no admitido para esta etapa: "
                    f"{item.get('origin')!r}. No se mezcla con confirmaciones humanas.")
            if item.get("part") not in (None, "DEVELOPMENT"):
                raise DataError("Anotación fuera de DEVELOPMENT; posible fuga de reserva.")
            keys.add(str(item.get("key", "")))
    if fragments != expected_fragments or len(keys) != expected_conversations:
        raise DataError(
            f"Anotaciones: se esperaban {expected_fragments} fragmentos en "
            f"{expected_conversations} conversaciones y se encontraron "
            f"{fragments} en {len(keys)}. No se reconstruyen ni se sustituyen.")
    return {"private_root": str(private), "partitions": partitions,
            "annotated_conversations": len(keys), "fragments": fragments,
            "annotations": str(annotations),
            "human_verified": False, "origin": "RULE_ASSISTED_TEXT"}


def has_minilm(folder: Path) -> bool:
    if not folder.is_dir():
        return False
    if all((folder / name).is_file() for name in MINILM_FILES):
        return True
    parts = [folder / f"model_quint8_avx2.onnx.part{i:03d}" for i in range(5)]
    return ((folder / "config.json").is_file()
            and (folder / "tokenizer.json").is_file()
            and all(part.is_file() for part in parts))


def search_roots() -> list[Path]:
    home = Path.home()
    roots = [home / "Downloads", home / "Descargas", home / "Documents",
             home / "Documentos", home / "Desktop", home / "Escritorio", home]
    seen, out = set(), []
    for item in roots:
        if item.is_dir() and str(item) not in seen:
            seen.add(str(item))
            out.append(item)
    return out


def find_minilm(explicit: Path | None) -> Path:
    if explicit:
        if has_minilm(explicit):
            return explicit.resolve()
        raise MissingFileError(
            "La carpeta MiniLM indicada no contiene config.json, tokenizer.json "
            "y model_quint8_avx2.onnx (o sus cinco partes .part000-.part004).")
    env = os.environ.get("MRS_R76_MINILM")
    if env:
        return find_minilm(Path(env))
    for base in search_roots():
        for candidate in [base, *[p for p in base.iterdir() if p.is_dir()]]:
            if has_minilm(candidate):
                return candidate.resolve()
    raise MissingFileError(
        "No se localizaron los archivos MiniLM ya descargados. Indique su carpeta "
        "con --minilm \"C:\\ruta\\carpeta\" o arrástrela sobre ENTRENAR_R76.cmd. "
        "Este lanzador no descarga MiniLM.")


def looks_like_private_root(folder: Path) -> bool:
    return ((folder / "corpus" / "DEVELOPMENT.jsonl").is_file()
            and (folder / "annotations" / "training.jsonl").is_file())


def find_private_root(explicit: Path | None, root: Path) -> Path:
    if explicit:
        return explicit.resolve()
    env = os.environ.get("MRS_R76_PRIVADO")
    if env:
        return Path(env).resolve()
    names = ("mrs-r75-reconstruccion", "MRS_R75_Reconstruccion",
             "mrs-r76-privado", "MRS_Speech_Privado")
    for base in search_roots():
        for name in names:
            candidate = base / name
            if looks_like_private_root(candidate):
                return candidate.resolve()
    raise MissingFileError(
        "No se localizó el directorio privado restaurado (corpus/ + annotations/) "
        f"ni el archivo {CORPUS_ZIP_NAME} en Descargas/Documentos/Escritorio. "
        "Seleccione el ZIP directamente: ENTRENAR_R76.cmd "
        f'\"C:\\ruta\\{CORPUS_ZIP_NAME}\" \"C:\\ruta\\MiniLM\". '
        "No se crea un corpus nuevo ni sintético.")


def validate_zip_members(archive: Path) -> list[str]:
    """Rechaza ZIP con rutas absolutas, '..' o miembros repetidos (zip-slip)."""
    if not archive.is_file():
        raise MissingFileError(f"No existe el archivo ZIP indicado: {archive}")
    try:
        with zipfile.ZipFile(archive) as bundle:
            bad = bundle.testzip()
            names = bundle.namelist()
    except zipfile.BadZipFile as error:
        raise DataError(f"El archivo no es un ZIP válido: {archive.name}") from error
    if bad is not None:
        raise DataError(f"El ZIP está dañado en el miembro: {bad}")
    normalized_names = []
    for name in names:
        if name.endswith(("/", "\\")):
            continue  # entradas de directorio, sin payload
        normalized = name.replace("\\", "/")
        parts = [part for part in normalized.split("/") if part not in ("", ".")]
        if normalized.startswith("/") or ".." in parts or not parts or (
                len(normalized) > 1 and normalized[1] == ":"):
            raise DataError(
                f"El ZIP contiene una ruta no permitida ({name!r}); "
                "no se extrae nada fuera del directorio privado.")
        normalized_names.append("/".join(parts))
    if len(normalized_names) != len(set(normalized_names)):
        raise DataError(
            "El ZIP contiene miembros repetidos tras normalizar separadores "
            "Windows/POSIX; no se extrae.")
    return normalized_names


def classify_zip(archive: Path) -> str:
    """'respaldo' (con manifiesto), 'historico' (corpus real) o 'directo'."""
    names = set(validate_zip_members(archive))
    if "MANIFEST_BACKUP.json" in names:
        return "respaldo"
    if {"inventario.json", "corpus_no_verificado.jsonl"}.issubset(names):
        return "historico"
    if any(name.endswith("corpus/DEVELOPMENT.jsonl") for name in names):
        return "directo"
    raise DataError(
        f"{archive.name} no es el corpus histórico ({CORPUS_ZIP_NAME}), ni un "
        "respaldo privado con MANIFEST_BACKUP.json, ni contiene "
        "corpus/DEVELOPMENT.jsonl. Seleccione el ZIP correcto.")


def extract_zip_safely(archive: Path, destination: Path, root: Path) -> Path:
    """Extrae un ZIP directo validando cada destino (sin zip-slip)."""
    if is_inside(destination, root):
        raise LauncherError("El directorio privado debe estar fuera del repositorio.")
    names = validate_zip_members(archive)
    # Quitar una única carpeta envolvente si contiene corpus/.
    prefix = ""
    tops = {name.split("/")[0] for name in names if "/" in name}
    if len(tops) == 1:
        top = next(iter(tops))
        if f"{top}/corpus/DEVELOPMENT.jsonl" in names:
            prefix = top + "/"
    destination.mkdir(parents=True, exist_ok=True)
    base = destination.resolve()
    with zipfile.ZipFile(archive) as bundle:
        for info in bundle.infolist():
            name = info.filename.replace("\\", "/")
            if prefix and name.startswith(prefix):
                name = name[len(prefix):]
            if not name or name.endswith("/"):
                continue
            target = (base / name).resolve()
            if base not in target.parents:
                raise DataError(f"Ruta del ZIP fuera del destino: {info.filename!r}")
            if target.exists():
                continue  # idempotente: nunca sobrescribir datos del usuario
            target.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(info) as source, target.open("xb") as sink:
                shutil.copyfileobj(source, sink)
    return destination


def find_corpus_zip(explicit: Path | None) -> Path | None:
    """ZIP explícito, variable de entorno o búsqueda en rutas habituales."""
    if explicit:
        if not explicit.is_file():
            raise MissingFileError(f"No existe el ZIP indicado: {explicit}")
        return explicit.resolve()
    env = os.environ.get("MRS_R76_CORPUS_ZIP")
    if env:
        return find_corpus_zip(Path(env))
    for base in search_roots():
        candidate = base / CORPUS_ZIP_NAME
        if candidate.is_file():
            return candidate.resolve()
        try:
            children = [p for p in base.iterdir() if p.is_dir()]
        except OSError:
            continue
        for child in children:  # un nivel; no se escanea todo el disco
            candidate = child / CORPUS_ZIP_NAME
            if candidate.is_file():
                return candidate.resolve()
    return None


def prompt_for_corpus_zip() -> Path | None:
    """Pide la ruta del ZIP solo en consola interactiva (Windows)."""
    if not sys.stdin.isatty():
        return None
    print(f"\nNo se localizó {CORPUS_ZIP_NAME} en Descargas/Documentos/Escritorio.")
    print("Arrastre el archivo a esta ventana o pegue su ruta completa.")
    answer = input(f"Ruta de {CORPUS_ZIP_NAME} (Enter para cancelar): ").strip().strip('"')
    if not answer:
        return None
    return find_corpus_zip(Path(answer))


def reconstruct_annotations(private: Path, root: Path) -> None:
    """Anotaciones asistidas con los scripts existentes r75, si faltan.

    anotar_reconstruccion.py produce la base y reforzar_reconstruccion.py
    añade el complemento de privacidad/desconocimiento. Ambas salidas son
    RULE_ASSISTED_TEXT con human_verified=false; no se leen etiquetas
    históricas ni se mezclan con referencias humanas.
    """
    if (private / "annotations" / "training.jsonl").is_file():
        return
    inc = incremental_dir(root)
    corpus = private / "corpus"
    if not (corpus / "DEVELOPMENT.jsonl").is_file():
        raise MissingFileError(
            "Falta corpus/DEVELOPMENT.jsonl; seleccione primero "
            f"{CORPUS_ZIP_NAME} para reconstruir las particiones.")
    base_annotations = private / "annotations-base"
    if not (base_annotations / "training.jsonl").is_file():
        if base_annotations.exists():
            move_partial(base_annotations)
        print("Reconstruyendo anotaciones asistidas (anotar_reconstruccion.py)…")
        run([sys.executable, str(inc / "anotar_reconstruccion.py"),
             str(corpus), str(base_annotations)], cwd=inc)
    if (private / "annotations").exists():
        move_partial(private / "annotations")
    print("Reforzando anotaciones asistidas (reforzar_reconstruccion.py)…")
    run([sys.executable, str(inc / "reforzar_reconstruccion.py"),
         str(corpus), str(base_annotations / "training.jsonl"),
         str(private / "annotations")], cwd=inc)


def prepare_private(private_arg: Path | None, corpus_zip_arg: Path | None,
                    backup_arg: Path | None, destination_arg: Path | None,
                    root: Path) -> tuple[Path, dict]:
    """Deja listo corpus/ + annotations/ fuera del repo, automáticamente.

    Acepta, en este orden: directorio privado ya restaurado, directorio con
    solo corpus (reconstruye anotaciones), ZIP de respaldo con manifiesto,
    ZIP histórico MRS_Corpus_Historico_Privado.zip (reconstruye particiones
    y anotaciones con los scripts existentes) o ZIP directo con corpus/.
    Es idempotente y reanudable: lo ya preparado no se repite ni se borra.
    """
    info: dict = {"prepared_automatically": False, "source": None}
    # --privado puede apuntar directamente al ZIP.
    if private_arg and private_arg.suffix.lower() == ".zip" and not corpus_zip_arg:
        corpus_zip_arg, private_arg = private_arg, None
    archive = backup_arg or corpus_zip_arg
    private = private_arg.resolve() if private_arg else None
    if private is None and destination_arg:
        private = destination_arg.resolve()
    if private is not None and is_inside(private, root):
        raise LauncherError(
            "El directorio privado está dentro del repositorio. "
            "Muévalo fuera de Git antes de continuar; no se entrenará ahí.")

    if archive is None and private is None:
        # Directorio conocido ya restaurado o solo con corpus.
        for base in search_roots():
            for name in ("mrs-r76-privado", "mrs-r75-reconstruccion",
                         "MRS_R75_Reconstruccion", "MRS_Speech_Privado"):
                candidate = base / name
                if (candidate / "corpus" / "DEVELOPMENT.jsonl").is_file():
                    private = candidate.resolve()
                    break
            if private is not None:
                break
    if private is not None and (private / "corpus" / "DEVELOPMENT.jsonl").is_file():
        info["source"] = "directorio-privado-existente"
        info["corpus_preserved"] = True
        if (private / "annotations" / "training.jsonl").is_file():
            # Corpus y anotaciones ya reconstruidos: no se reconstruye nada.
            info["reconstruction_skipped"] = True
        if not (private / "annotations" / "training.jsonl").is_file():
            reconstruct_annotations(private, root)
            info["prepared_automatically"] = True
            info["annotations_reconstructed"] = True
        return private, info

    if archive is None:
        archive = find_corpus_zip(None) or prompt_for_corpus_zip()
    else:
        archive = find_corpus_zip(archive)
    if archive is None:
        raise MissingFileError(
            "No se localizó el directorio privado restaurado (corpus/ + "
            f"annotations/) ni el archivo {CORPUS_ZIP_NAME}. Seleccione el ZIP "
            f'directamente: ENTRENAR_R76.cmd "C:\\ruta\\{CORPUS_ZIP_NAME}" '
            '"C:\\ruta\\MiniLM". No se crea un corpus nuevo ni sintético.')
    if private is None:
        private = (Path.home() / "Documents" / "mrs-r76-privado").resolve()
        if is_inside(private, root):
            private = (root.parent / "mrs-r76-privado").resolve()
    kind = classify_zip(archive)
    info.update({"source": kind, "archive": str(archive),
                 "prepared_automatically": True})
    print(f"Preparando directorio privado en {private} desde {archive.name}…")
    if kind == "respaldo":
        if (private / "corpus" / "DEVELOPMENT.jsonl").is_file():
            pass  # ya restaurado en una corrida anterior
        elif private.exists() and any(private.iterdir()):
            raise LauncherError(
                f"El destino {private} ya existe con otros archivos; "
                "indique otro con --privado. No se sobrescribe nada.")
        else:
            restore_backup(archive, private, root)
    elif kind == "historico":
        if (private / "corpus" / "DEVELOPMENT.jsonl").is_file():
            # Ya reconstruido en una corrida anterior: se conserva tal cual.
            info["corpus_preserved"] = True
            info["reconstruction_skipped"] = True
        if not (private / "corpus" / "DEVELOPMENT.jsonl").is_file():
            if (private / "corpus").exists():
                move_partial(private / "corpus")
            private.mkdir(parents=True, exist_ok=True)
            print("Reconstruyendo particiones reales (reconstruir_corpus.py)…")
            run([sys.executable,
                 str(incremental_dir(root) / "reconstruir_corpus.py"),
                 str(archive), str(private)], cwd=incremental_dir(root))
            info["partitions_reconstructed"] = True
    else:  # directo
        extract_zip_safely(archive, private, root)
    if not (private / "annotations" / "training.jsonl").is_file():
        reconstruct_annotations(private, root)
        info["annotations_reconstructed"] = True
    return private, info


def restore_backup(archive: Path, destination: Path, root: Path) -> Path:
    """Verifica y restaura el ZIP privado usando respaldo_privado.py de r75."""
    if is_inside(destination, root):
        raise LauncherError("El destino de restauración debe estar fuera del repositorio.")
    if destination.exists() and any(destination.iterdir()):
        raise LauncherError(f"El destino ya existe y no está vacío; no se sobrescribe: {destination}")
    if destination.exists() and not any(destination.iterdir()):
        destination.rmdir()  # respaldo_privado.py crea el destino
    validate_zip_members(archive)
    with zipfile.ZipFile(archive) as bundle:
        names = set(bundle.namelist())
    required = {"MANIFEST_BACKUP.json", "corpus/DEVELOPMENT.jsonl",
                "annotations/training.jsonl"}
    if not required.issubset(names):
        raise DataError(
            "El ZIP no parece el respaldo privado r75: faltan "
            + ", ".join(sorted(required - names)))
    script = incremental_dir(root) / "respaldo_privado.py"
    run([sys.executable, str(script), "verify", str(archive),
         "--destination", str(destination)])
    return destination.resolve()


DEPENDENCY_MARKERS = ("ModuleNotFoundError", "ImportError", "No module named",
                      "DLL load failed", "onnxruntime", "torch")


def run(command: list[str], cwd: Path | None = None) -> None:
    """Ejecuta una etapa existente transmitiendo su salida.

    Si la etapa falla por un paquete ausente se clasifica como error de
    dependencias (código 3); cualquier otro fallo es de configuración/datos
    de la etapa (código 2), nunca se confunde con un archivo faltante (4),
    que el lanzador detecta antes de invocar la etapa.
    """
    print("\n> " + " ".join(f'"{part}"' if " " in part else part for part in command),
          flush=True)
    try:
        process = subprocess.Popen(command, cwd=cwd, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True,
                                   encoding="utf-8", errors="replace")
    except FileNotFoundError as error:
        raise DependencyError(
            f"No se pudo ejecutar {command[0]}: falta Python o el intérprete "
            "indicado. Instale Python 3.11/3.12 x64 o active el entorno MRS.") from error
    tail: list[str] = []
    assert process.stdout is not None
    for line in process.stdout:
        print(line, end="", flush=True)
        tail.append(line)
        del tail[:-40]
    returncode = process.wait()
    if returncode != 0:
        output = "".join(tail)
        if any(marker in output for marker in DEPENDENCY_MARKERS) and (
                "ModuleNotFoundError" in output or "ImportError" in output
                or "No module named" in output or "DLL load failed" in output):
            raise DependencyError(
                "Una etapa existente falló por dependencias Python ausentes o "
                "incompatibles (vea el mensaje anterior). Acepte instalar solo "
                "las dependencias fijadas o use el entorno MRS existente.")
        raise LauncherError(
            f"La etapa terminó con código {returncode}. "
            "Corrija la causa y vuelva a ejecutar ENTRENAR_R76.cmd; "
            "las etapas completadas se omiten y no se repite el trabajo hecho.")


_PROBE_CODE = (
    "import json,platform,struct,sys;"
    "print(json.dumps({'version':list(sys.version_info[:3]),"
    "'machine':platform.machine(),'bits':struct.calcsize('P')*8,"
    "'executable':sys.executable}))"
)

_IMPORT_PROBE_CODE = (
    "import importlib,json,sys;"
    "mods=['numpy','onnxruntime','tokenizers','torch','onnx','jsonschema'];"
    "out={};missing=[];"
    "exec(\"for m in mods:\\n try:\\n  mod=importlib.import_module(m);"
    "out[m]=getattr(mod,'__version__','ok')\\n except Exception as e:\\n  "
    "missing.append(m+': '+type(e).__name__)\");"
    "print(json.dumps({'versions':out,'missing':missing}));"
    "sys.exit(1 if missing else 0)"
)

# Inferencia ONNX CPU de humo: modelo minimo generado en memoria, sin
# descargar MiniLM y sin datos reales. Valida importaciones nativas.
ONNX_SMOKE_CODE = """
import json
import numpy as np
import onnx
import onnxruntime as ort
import tokenizers  # noqa: F401
import torch  # noqa: F401
import jsonschema  # noqa: F401
from onnx import TensorProto, helper

graph = helper.make_graph(
    [helper.make_node("Relu", ["x"], ["y"])],
    "r76-smoke",
    [helper.make_tensor_value_info("x", TensorProto.FLOAT, [2])],
    [helper.make_tensor_value_info("y", TensorProto.FLOAT, [2])],
)
model = helper.make_model(graph, producer_name="mrs-r76-smoke",
                          opset_imports=[helper.make_opsetid("", 13)])
model.ir_version = 8
session = ort.InferenceSession(model.SerializeToString(),
                               providers=["CPUExecutionProvider"])
result = session.run(None, {"x": np.array([-1.0, 2.0], dtype=np.float32)})[0]
assert result.tolist() == [0.0, 2.0], result
print(json.dumps({"onnx_cpu_smoke": True,
                  "onnxruntime": ort.__version__,
                  "providers": session.get_providers()}))
"""


def run_capture(command: list[str], timeout: int = 1800) -> tuple[int, str]:
    """Ejecuta capturando salida (para sondas, pip y la prueba de humo)."""
    print("\n> " + " ".join(f'"{part}"' if " " in part else part
                             for part in command), flush=True)
    try:
        process = subprocess.run(command, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True,
                                 encoding="utf-8", errors="replace",
                                 timeout=timeout)
    except (FileNotFoundError, subprocess.TimeoutExpired) as error:
        return 127, str(error)
    if process.stdout:
        print(process.stdout, end="" if process.stdout.endswith("\n") else "\n",
              flush=True)
    return process.returncode, process.stdout or ""


def probe_python(command: list[str]) -> dict | None:
    """Version, arquitectura y bits de un interprete candidato."""
    try:
        process = subprocess.run([*command, "-c", _PROBE_CODE],
                                 stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, text=True,
                                 encoding="utf-8", errors="replace", timeout=30)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    if process.returncode != 0:
        return None
    try:
        info = json.loads(process.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return None
    info["command"] = command
    info["version_tuple"] = tuple(info["version"][:2])
    return info


def python_candidates() -> list[list[str]]:
    """Interpretes a considerar: MRS_PYTHON, actual, py launcher y PATH."""
    candidates: list[list[str]] = []
    env = os.environ.get("MRS_PYTHON")
    if env:
        candidates.append([env])
    candidates.append([sys.executable])
    py_launcher = shutil.which("py")
    if py_launcher:
        for version in PREFERRED_PYTHON:
            candidates.append([py_launcher, f"-{version[0]}.{version[1]}"])
    for name in ("python", "python3"):
        found = shutil.which(name)
        if found:
            candidates.append([found])
    seen, unique = set(), []
    for candidate in candidates:
        key = tuple(candidate)
        if key not in seen:
            seen.add(key)
            unique.append(candidate)
    return unique


def is_supported_python(info: dict) -> bool:
    return (info.get("version_tuple") in DEPENDENCY_SETS
            and info.get("bits") == 64
            and str(info.get("machine", "")).lower() in
            ("amd64", "x86_64", "x64"))


def select_base_python(candidates: list[list[str]] | None = None) -> dict:
    """Elige el Python x64 compatible preferido; no instala Python."""
    detected = []
    for command in (candidates if candidates is not None
                    else python_candidates()):
        info = probe_python(command)
        if info:
            detected.append(info)
    usable = [info for info in detected if is_supported_python(info)]
    if not usable:
        found = "; ".join(
            f"{'.'.join(map(str, i['version']))} {i.get('machine')} "
            f"{i.get('bits')} bits ({i.get('executable')})" for i in detected)
        raise DependencyError(
            "No se encontro un Python compatible para el entrenamiento r76 "
            "(se requiere Windows x64 con Python 3.10, 3.11, 3.12 o 3.13; "
            "se prefiere 3.12). Detectado: " + (found or "ninguno") + ". "
            "Instale Python 3.12 x64 desde python.org marcando el py launcher "
            "y vuelva a ejecutar; este lanzador no instala Python ni toca el "
            "programa operativo. El corpus reconstruido se conserva.")
    usable.sort(key=lambda i: PREFERRED_PYTHON.index(i["version_tuple"]))
    return usable[0]


def dependency_candidates(version: tuple[int, int]) -> list[list[str]]:
    try:
        return DEPENDENCY_SETS[version]
    except KeyError:
        raise DependencyError(
            f"Python {version[0]}.{version[1]} no tiene conjunto de "
            "dependencias r76 verificado para Windows x64; use 3.12 x64.") from None


def venv_dir_for(private: Path, version: tuple[int, int]) -> Path:
    """Venv independiente junto al directorio privado, fuera del programa."""
    return private.parent / f"mrs-r76-venv-py{version[0]}{version[1]}"


def venv_python_path(venv: Path) -> Path:
    if sys.platform.startswith("win"):
        return venv / "Scripts" / "python.exe"
    return venv / "bin" / "python"


def probe_imports(python_exe: str) -> tuple[bool, dict]:
    code, output = run_capture([python_exe, "-c", _IMPORT_PROBE_CODE],
                               timeout=300)
    try:
        data = json.loads(output.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return False, {"missing": list(REQUIRED_MODULES), "raw": output[-500:]}
    return code == 0 and not data.get("missing"), data


def onnx_cpu_smoke(python_exe: str) -> dict:
    code, output = run_capture([python_exe, "-c", ONNX_SMOKE_CODE],
                               timeout=300)
    if code != 0:
        raise DependencyError(
            "Las dependencias se importaron pero la inferencia ONNX CPU de "
            "humo fallo en el venv r76 (vea el mensaje anterior). No se "
            "continua al entrenamiento con un entorno no validado.")
    try:
        return json.loads(output.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"onnx_cpu_smoke": True}


def _pip_supports_dry_run(python_exe: str) -> bool:
    code, output = run_capture([python_exe, "-m", "pip", "--version"],
                               timeout=120)
    if code != 0:
        return False
    try:
        version = tuple(int(part) for part in
                        output.split()[1].split(".")[:2])
    except (IndexError, ValueError):
        return False
    return version >= (22, 2)


def ensure_training_environment(root: Path, private: Path,
                                install: bool) -> dict:
    """Venv r76 independiente con conjunto compatible verificado.

    Detecta Python/arquitectura, elige el conjunto de pines para ese
    Python en Windows x64, verifica disponibilidad real con
    `pip install --dry-run` antes de instalar, instala solo dentro del
    venv (nunca en el Python del sistema ni en el programa operativo) y
    valida importaciones + inferencia ONNX CPU de humo. Sin `install`
    no crea ni modifica nada: si falta algo, codigo 3 para que el CMD
    pida autorizacion. El corpus/anotaciones no se tocan aqui.
    """
    global _STAGE_PYTHON
    base = select_base_python()
    version = base["version_tuple"]
    candidates = dependency_candidates(version)
    venv = venv_dir_for(private, version)
    vpython = venv_python_path(venv)
    report = {
        "base_python": {"version": ".".join(map(str, base["version"])),
                        "machine": base.get("machine"),
                        "bits": base.get("bits"),
                        "executable": base.get("executable")},
        "venv": str(venv),
        "venv_reused": False,
        "corpus_touched": False,
        "operative_program_touched": False,
    }
    print(f"Python base: {report['base_python']['version']} "
          f"{base.get('machine')} {base.get('bits')} bits "
          f"({base.get('executable')})")
    print(f"Entorno virtual independiente r76: {venv}")

    if venv.exists() and not vpython.is_file():
        if not install:
            raise DependencyError(
                f"El venv r76 existe pero esta incompleto: {venv}. Vuelva a "
                "ejecutar y acepte instalar para apartarlo (sin borrarlo) y "
                "recrearlo. El corpus reconstruido se conserva.")
        move_partial(venv)
    if vpython.is_file():
        info = probe_python([str(vpython)])
        if not info or info["version_tuple"] != version:
            if not install:
                raise DependencyError(
                    f"El venv r76 no corresponde a Python "
                    f"{version[0]}.{version[1]}: {venv}. Vuelva a ejecutar y "
                    "acepte instalar para apartarlo y recrearlo.")
            move_partial(venv)
    if vpython.is_file():
        ok, imports = probe_imports(str(vpython))
        if ok:
            report["imports"] = imports
            report["smoke"] = onnx_cpu_smoke(str(vpython))
            report["venv_reused"] = True
            report["pins"] = candidates[0]
            _STAGE_PYTHON = str(vpython)
            print("Venv r76 reutilizado: importaciones e inferencia ONNX "
                  "CPU de humo correctas.")
            return report
        report["missing_before_install"] = imports.get("missing", [])
    if not install:
        raise DependencyError(
            "Faltan dependencias en el entorno independiente r76 "
            f"(Python {version[0]}.{version[1]} x64, venv {venv}). Vuelva a "
            "ejecutar y acepte instalarlas ahi; no se instalara nada en el "
            "Python del sistema ni en el programa operativo, y el corpus ya "
            "reconstruido (1,541 conversaciones, 3,475 fragmentos) se "
            "conserva sin reconstruir. No se descargo MiniLM.")

    if not vpython.is_file():
        code, _ = run_capture([base["executable"], "-m", "venv", str(venv)],
                              timeout=600)
        if code != 0 or not vpython.is_file():
            raise DependencyError(
                f"No se pudo crear el venv independiente en {venv} con "
                f"{base.get('executable')} (vea el mensaje anterior).")
    if not _pip_supports_dry_run(str(vpython)):
        print("pip del venv es anterior a 22.2; se actualiza solo dentro "
              "del venv para poder verificar disponibilidad con --dry-run.")
        run_capture([str(vpython), "-m", "pip", "install", "--upgrade",
                     "pip"], timeout=600)

    failures = []
    for pins in candidates:
        print("Verificando disponibilidad real del conjunto compatible "
              f"para Python {version[0]}.{version[1]} x64: "
              + ", ".join(pins))
        code, output = run_capture(
            [str(vpython), "-m", "pip", "install", "--dry-run",
             "--only-binary=:all:", *pins])
        if code != 0:
            failures.append({"pins": pins, "stage": "dry-run",
                             "tail": output[-800:]})
            print("Ese conjunto no resuelve en el indice; se prueba el "
                  "siguiente conjunto compatible definido.")
            continue
        code, output = run_capture(
            [str(vpython), "-m", "pip", "install",
             "--only-binary=:all:", *pins])
        if code != 0:
            failures.append({"pins": pins, "stage": "install",
                             "tail": output[-800:]})
            continue
        ok, imports = probe_imports(str(vpython))
        if not ok:
            failures.append({"pins": pins, "stage": "imports",
                             "missing": imports.get("missing", [])})
            continue
        try:
            smoke = onnx_cpu_smoke(str(vpython))
        except DependencyError as error:
            failures.append({"pins": pins, "stage": "onnx-smoke",
                             "tail": str(error)})
            continue
        report.update({"pins": pins, "imports": imports, "smoke": smoke,
                       "installed_in_venv": True,
                       "availability_verified_with_dry_run": True})
        _STAGE_PYTHON = str(vpython)
        print("Dependencias r76 instaladas y validadas en el venv "
              "independiente; continua MiniLM y entrenamiento.")
        return report
    raise DependencyError(
        "Ningun conjunto compatible r76 pudo verificarse/instalarse para "
        f"Python {version[0]}.{version[1]} x64 en el venv {venv} (vea los "
        "mensajes anteriores; puede ser red o indice). No se dejo una "
        "instalacion a medias como exito, no se toco el programa operativo "
        "y el corpus reconstruido se conserva. Detalle: "
        + json.dumps(failures, ensure_ascii=False)[:1200])


def check_dependencies(root: Path, install: bool,
                       private: Path | None = None) -> dict:
    """Compatibilidad: delega en el entorno venv independiente r76."""
    if private is None:
        private = root.parent / "mrs-r76-privado"
    return ensure_training_environment(root, private, install)


def move_partial(path: Path) -> Path | None:
    """Aparta una etapa parcial dentro del área privada; nunca la borra."""
    if not path.exists():
        return None
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = path.with_name(path.name + f"-parcial-{stamp}")
    counter = 1
    while target.exists():
        counter += 1
        target = path.with_name(path.name + f"-parcial-{stamp}-{counter}")
    shutil.move(str(path), str(target))
    print(f"Etapa parcial apartada (no borrada): {target}")
    return target


def completed_export(folder: Path) -> bool:
    """version.json presente y hashes estado/registro/int8 íntegros."""
    version = folder / "version.json"
    if not version.is_file():
        return False
    try:
        metadata = json.loads(version.read_text(encoding="utf-8"))
        return all((folder / name).is_file()
                   and sha256(folder / name) == metadata[name]
                   for name in ("estado.npz", "registro.json",
                                "hechos.int8.onnx")) \
            and (folder / "hechos.onnx").is_file()
    except Exception:
        return False


def backbone_substages(private: Path) -> dict:
    heads = private / "models" / "heads"
    records = set()
    meta = heads / "heads.json"
    if meta.is_file():
        try:
            records = {rec.get("name") for rec in
                       json.loads(meta.read_text(encoding="utf-8")).get("models", [])
                       if isinstance(rec, dict)}
        except Exception:
            records = set()
    return {name: (name in records
                   and (heads / f"{name}.pt").is_file()
                   and (heads / f"{name}.onnx").is_file()
                   and (heads / f"{name}.int8.onnx").is_file())
            for name in ("media", "secuencia", "contraste")}


def stage_state(private: Path) -> dict:
    seeds = private / "models" / "incremental" / "semillas"
    real = private / "models" / "incremental" / "real01"
    return {
        "backbone": all(backbone_substages(private).values())
                    and (private / "models" / "reconstruction.json").is_file(),
        "seeds": completed_export(seeds)
                 and (seeds / "reconstruction.json").is_file(),
        "real": completed_export(real)
                and (real / "learning.json").is_file()
                and (real / "reconstruction.json").is_file(),
    }


def recover_existing(private: Path, root: Path) -> dict:
    """Recupera/verifica pesos y estados previos y gestiona .part.

    Nunca aparta modelos parciales recuperables: solo inventaría, verifica
    contenedores/hashes y promueve o aparta .part de respaldos mediante
    respaldo_privado.py (que verifica inventario y SHA-256 antes de tocar).
    El entrenador reanuda desde la última sub-etapa verificable.
    """
    folder = private.parent / "mrs-r75-respaldos"
    part_actions = []
    if folder.is_dir() and any(folder.glob("*.part")):
        script = incremental_dir(root) / "respaldo_privado.py"
        proc = subprocess.run(
            [sys.executable, str(script), "recover-parts", str(folder)],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode == 0:
            try:
                part_actions = json.loads(proc.stdout).get("part_files", [])
            except Exception:
                part_actions = []
        else:
            part_actions = [{"action": "error-gestion-part",
                             "detail": (proc.stderr or proc.stdout)[-500:]}]
        for action in part_actions:
            print(f"Respaldo .part {action.get('file')}: {action.get('action')}"
                  + (f" -> {action.get('moved_to')}" if action.get("moved_to") else ""))
    weights = []
    heads = private / "models" / "heads"
    for name in ("media", "secuencia", "contraste"):
        for suffix in (".pt", ".onnx", ".int8.onnx"):
            path = heads / f"{name}{suffix}"
            if path.is_file():
                entry = {"file": path.relative_to(private).as_posix(),
                         "bytes": path.stat().st_size, "sha256": sha256(path)}
                if suffix == ".pt":
                    try:
                        with zipfile.ZipFile(path) as bundle:
                            entry["optimizer_rng_container"] = any(
                                item.endswith("data.pkl")
                                for item in bundle.namelist())
                    except Exception:
                        entry["optimizer_rng_container"] = False
                weights.append(entry)
    states = []
    for label in ("semillas", "real01"):
        folder_inc = private / "models" / "incremental" / label
        estado = folder_inc / "estado.npz"
        if estado.is_file():
            entry = {"file": estado.relative_to(private).as_posix(),
                     "bytes": estado.stat().st_size, "sha256": sha256(estado),
                     "export_verified": completed_export(folder_inc)}
            try:
                with zipfile.ZipFile(estado) as bundle:
                    names = set(bundle.namelist())
                entry["gram_rhs_present"] = {"gram.npy", "rhs.npy"}.issubset(names)
            except Exception:
                entry["gram_rhs_present"] = False
            states.append(entry)
    substages = backbone_substages(private)
    state = stage_state(private)
    resume_from = ("completo" if all(state.values()) else
                   "real" if state["seeds"] else
                   "seeds" if state["backbone"] else
                   "backbone:" + next((n for n, ok in substages.items() if not ok),
                                      "cierre"))
    recovery = {"part_files": part_actions, "weights": weights,
                "incremental_states": states, "backbone_substages": substages,
                "stages_verified": state, "resume_from": resume_from,
                "partial_models_aparted_by_launcher": False}
    if weights or states or part_actions:
        print(f"Recuperación previa: {len(weights)} archivos de pesos, "
              f"{len(states)} estados incrementales; reanudar desde "
              f"{resume_from} sin apartar modelos recuperables.")
    return recovery


def backups(private: Path) -> list[Path]:
    folder = private.parent / "mrs-r75-respaldos"
    return sorted(folder.glob("MRS_R75_Continuidad_*.zip")) if folder.is_dir() else []


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def evaluate_rounds(private: Path, root: Path) -> list[dict]:
    """Evalúa rondas ya selladas; no crea referencias ni reutiliza salidas."""
    evaluation = private / "evaluation"
    results = []
    if not evaluation.is_dir():
        return results
    script = incremental_dir(root) / "evaluar_reconstruccion.py"
    # evaluar_reconstruccion.py importa `resource` (Unix). En Windows se inyecta
    # un sustituto mínimo de medición; no se altera el motor ni sus reglas.
    bootstrap = (
        "import sys,types,runpy;"
        "r=types.ModuleType('resource');"
        "r.RUSAGE_SELF=0;"
        "r.getrusage=lambda who: types.SimpleNamespace(ru_maxrss=0);"
        "sys.modules.setdefault('resource',r);"
        f"sys.argv={[str(script)]!r}+sys.argv[1:];"
        f"runpy.run_path({str(script)!r},run_name='__main__')"
    )
    for round_dir in sorted(p for p in evaluation.iterdir() if p.is_dir()):
        if not ((round_dir / "references.jsonl").is_file()
                and (round_dir / "references.sha256").is_file()
                and (round_dir / "inputs.jsonl").is_file()):
            continue
        for arm, version in (("r76-r74", None),
                             ("r76-candidato",
                              private / "models" / "incremental" / "real01")):
            summary = round_dir / arm / "resumen.json"
            if not summary.is_file():
                if (round_dir / arm).exists():
                    move_partial(round_dir / arm)
                command = [stage_python(), "-c", bootstrap, str(private),
                           round_dir.name, arm]
                if version is not None:
                    command += ["--version", str(version)]
                run(command, cwd=incremental_dir(root))
            data = json.loads(summary.read_text(encoding="utf-8"))
            results.append({"round": round_dir.name, "arm": arm,
                            "calls": data.get("calls"), "counts": data.get("counts"),
                            "commitments": data.get("commitments"),
                            "privacy": data.get("privacy"),
                            "total_s": data.get("total_s"),
                            "median_s": data.get("median_s"),
                            "peak_mib": data.get("peak_mib") or None,
                            "human_reference": data.get("human_reference"),
                            "historical_independence": data.get("historical_independence"),
                            "audio_processed": data.get("audio_processed")})
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Entrenamiento local r76 sin Codex y sin descargar MiniLM")
    parser.add_argument("--privado", type=Path,
                        help="Directorio privado restaurado, fuera del repositorio")
    parser.add_argument("--minilm", type=Path,
                        help="Carpeta con MiniLM ya descargado o sus cinco partes")
    parser.add_argument("--respaldo", type=Path,
                        help="ZIP privado r75 a verificar y restaurar")
    parser.add_argument("--corpus-zip", type=Path,
                        help=f"Archivo {CORPUS_ZIP_NAME} seleccionado directamente")
    parser.add_argument("--destino-restauracion", type=Path,
                        help="Destino nuevo para --respaldo, fuera del repositorio")
    parser.add_argument("--instalar-dependencias", action="store_true",
                        help="Instala solo dependencias Python fijadas si faltan")
    parser.add_argument("--solo-verificar", action="store_true",
                        help="Valida corpus, anotaciones y MiniLM sin entrenar")
    parser.add_argument("--sin-evaluacion", action="store_true",
                        help="Omite rondas de evaluación ya selladas")
    args = parser.parse_args(argv)
    started = time.perf_counter()
    root = repo_root()
    inc = incremental_dir(root)
    if not (inc / "reconstruccion_entrenar.py").is_file():
        raise LauncherError("No se encontró el entrenador r75; ejecute desde la rama r76.")

    private, preparation = prepare_private(
        args.privado, args.corpus_zip, args.respaldo,
        args.destino_restauracion, root)

    report: dict = {"schema": "mrs-r76-launcher-1", "training_executed": False,
                    "minilm_downloaded": False, "synthetic_substitute_used": False,
                    "rules_or_weights_changed": False,
                    "audio_throughput_500_in_8h_verified": False}
    report["preparation"] = preparation
    report["corpus"] = validate_private_root(private, root)
    print(f"Corpus privado verificado: {report['corpus']['annotated_conversations']} "
          f"conversaciones anotadas, {report['corpus']['fragments']} fragmentos "
          "asistidos (human_verified=false).")
    report["dependencies"] = check_dependencies(
        root, args.instalar_dependencias, private)

    minilm_source = find_minilm(args.minilm)
    run([stage_python(), str(inc / "minilm_manual" / "verificar_importar.py"),
         str(minilm_source), str(private / "models"), "--compatibilidad"])
    report["minilm"] = {"source": str(minilm_source),
                        "installed": str(private / "models" / "mini"),
                        "integrity_and_cpu_compatibility_verified": True}
    if args.solo_verificar:
        report["mode"] = "solo-verificar"
        write_report(private, report, started)
        print("Verificación completa. No se entrenó (--solo-verificar).")
        return 0

    annotations = Path(report["corpus"]["annotations"])
    report["recovery"] = recover_existing(private, root)
    state = stage_state(private)
    trainer = inc / "reconstruccion_entrenar.py"
    if not state["backbone"]:
        # No apartar heads/head_targets: el entrenador verifica y reanuda
        # por sub-etapa con pesos, optimizador y RNG ya generados.
        run([stage_python(), str(trainer), "backbone", str(private),
             "--annotations", str(annotations)], cwd=inc)
        report["training_executed"] = True
    if not stage_state(private)["seeds"]:
        run([stage_python(), str(trainer), "seeds", str(private)], cwd=inc)
        report["training_executed"] = True
    if not stage_state(private)["real"]:
        run([stage_python(), str(trainer), "real", str(private),
             "--annotations", str(annotations),
             "--previous", str(private / "models" / "incremental" / "semillas"),
             "--name", "real01"], cwd=inc)
        report["training_executed"] = True
    report["stages"] = stage_state(private)
    if not all(report["stages"].values()):
        raise LauncherError("Alguna etapa no produjo su salida esperada; revise el registro.")

    # Restauración e inferencia de comprobación con los pesos ya generados.
    run([stage_python(), str(inc / "restaurar_reconstruccion.py"),
         "probe", str(private)], cwd=inc)
    run([stage_python(), str(inc / "restaurar_reconstruccion.py"),
         "verify", str(private)], cwd=inc)
    report["restore_probe_and_verify"] = True

    if not args.sin_evaluacion:
        report["evaluation"] = evaluate_rounds(private, root)
        if not report["evaluation"]:
            report["evaluation_note"] = (
                "No había rondas selladas en evaluation/; no se inventaron "
                "referencias ni se declara mejora frente a r74.")

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    final_backup = (private.parent / "mrs-r75-respaldos"
                    / f"MRS_R76_Final_{stamp}.zip")
    run([stage_python(), str(inc / "respaldo_privado.py"), "backup",
         str(private), str(final_backup), "r76_final"], cwd=inc)
    report["final_private_backup"] = {"file": str(final_backup),
                                      "sha256": sha256(final_backup),
                                      "bytes": final_backup.stat().st_size}
    report["stage_backups"] = [str(p) for p in backups(private)]
    write_report(private, report, started)
    print("\nR76 local terminado. Informe privado:")
    print(private / "informe_r76.json")
    print("Respaldo final privado (no subir a GitHub):")
    print(final_backup)
    return 0


def write_report(private: Path, report: dict, started: float) -> None:
    report["elapsed_s"] = round(time.perf_counter() - started, 3)
    target = private / "informe_r76.json"
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                         encoding="utf-8")
    os.replace(temporary, target)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except LauncherError as error:
        print(f"\nDETENIDO [{error.kind}, código {error.exit_code}]: {error}",
              file=sys.stderr)
        raise SystemExit(error.exit_code)
