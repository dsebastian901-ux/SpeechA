"""Actualización r80 sobre la instalación existente de MRS Speech Analytics.

No es instalador ni reinstalación: solo reemplaza archivos de programa
(app/) con respaldo verificable previo. Nunca toca modelos, checkpoints,
venv, baseline, resultados ni revisiones humanas. No descarga nada, no
crea ni extiende aprobaciones y no anuncia éxito si el preflight bloquea.

Códigos de salida: 0 actualizado y verificado; 2 uso/ruta inválida;
3 bloqueado en preflight (sin escribir); 4 actualizado con estado
degradado declarado (modelo/baseline no localizados); 5 fallo al aplicar
(con respaldo para revertir).
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import shutil
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROGRAM = ROOT / "programa"
MANIFEST = ROOT / "PAQUETE.json"
REQUIRED_IMPORTS = ("openpyxl", "docx", "pptx")
OPTIONAL_IMPORTS = ("numpy", "onnxruntime", "faster_whisper")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def clean_path(value: str) -> Path:
    raw = (value or "").strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
        raw = raw[1:-1].strip()
    if not raw or '"' in raw:
        raise ValueError("Ruta inválida: pegue solo la carpeta, sin texto adicional.")
    return Path(raw).expanduser()


def choose_destination() -> Path:
    try:
        import tkinter
        from tkinter import filedialog

        root = tkinter.Tk()
        root.withdraw()
        chosen = filedialog.askdirectory(
            title="Seleccione la carpeta del programa MRS Speech Analytics "
                  "(la que contiene app y main.py)")
        root.destroy()
        if chosen:
            return Path(chosen)
    except Exception:
        pass
    return clean_path(input(
        "Carpeta del programa (contiene app y main.py): "))


def package_files() -> dict[str, str]:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8-sig"))
    files = manifest.get("files") or {}
    for name, expected in files.items():
        path = ROOT / name
        if not path.is_file() or sha256(path) != expected:
            raise ValueError(f"Paquete alterado o incompleto: {name}")
    return manifest


def bounded_dirs(base: Path, names: set[str], max_depth: int = 3):
    found = []
    if not base.is_dir():
        return found
    queue = [(base, 0)]
    while queue:
        current, depth = queue.pop(0)
        try:
            children = list(current.iterdir())
        except OSError:
            continue
        for child in children:
            if not child.is_dir() or child.is_symlink():
                continue
            if child.name in names:
                found.append(child)
            if depth < max_depth and child.name not in {
                    "venv", ".venv", "__pycache__", "node_modules"}:
                queue.append((child, depth + 1))
    return found


def model_identity(destination: Path) -> dict:
    """real01 vs semillas por ubicación acotada; nunca presenta semillas
    como real01 ni descarga modelos."""
    real01, semillas = [], []
    for base in {destination, destination.parent}:
        for folder in bounded_dirs(base, {"real01", "semillas"}):
            target = real01 if folder.name == "real01" else semillas
            if str(folder) not in target:
                target.append(str(folder))
    if real01:
        state = "REAL01_LOCALIZADO"
    elif semillas:
        state = "DEGRADADO_SOLO_SEMILLAS"
    else:
        state = "MODELO_NO_LOCALIZADO_EN_RUTAS_ACOTADAS"
    return {"state": state, "real01": real01, "semillas": semillas,
            "semillas_presented_as_real01": False, "download_performed": False}


def baseline_state(destination: Path) -> dict:
    """Reconoce la aprobación r78 existente sin crearla ni extenderla."""
    records = []
    for base in {destination, destination.parent, destination.parent.parent}:
        for folder in bounded_dirs(base, {"REGISTROS_BASELINE"}, max_depth=2):
            for approval in sorted(folder.glob("baseline-*/approval.json")):
                try:
                    data = json.loads(approval.read_text(encoding="utf-8-sig"))
                except (OSError, ValueError):
                    records.append({"path": str(approval), "state": "ILEGIBLE"})
                    continue
                scope = data.get("scope")
                records.append({
                    "path": str(approval),
                    "scope": scope,
                    "state": ("RECONOCIDA_SOLO_ALCANCE_R78"
                              if scope == "ISOLATED_R78_PILOT_ONLY"
                              else "ALCANCE_NO_RECONOCIDO"),
                })
    recognized = any(r["state"] == "RECONOCIDA_SOLO_ALCANCE_R78" for r in records)
    return {"state": "RECONOCIDA_SOLO_ALCANCE_R78" if recognized
            else "NO_LOCALIZADA_EN_RUTAS_ACOTADAS",
            "records": records, "created": False, "extended": False}


def preflight(destination: Path) -> dict:
    report = {"destination": str(destination),
              "python": sys.version.split()[0],
              "interpreter": sys.executable}
    if sys.version_info < (3, 10):
        raise ValueError("Se requiere Python 3.10 o superior; "
                         f"detectado {report['python']}.")
    if not (destination / "app").is_dir() or not (destination / "main.py").is_file():
        raise ValueError("La carpeta destino no es el programa MRS Speech "
                         "Analytics (faltan app/ o main.py). No se escribió nada.")
    missing = [name for name in REQUIRED_IMPORTS
               if importlib.util.find_spec(name) is None]
    report["required_imports_missing"] = missing
    report["optional_imports_missing"] = [
        name for name in OPTIONAL_IMPORTS
        if importlib.util.find_spec(name) is None]
    if missing:
        raise ValueError("Dependencias faltantes en este intérprete: "
                         + ", ".join(missing)
                         + ". Use el venv ya validado; no se instaló nada.")
    report["model_identity"] = model_identity(destination)
    report["baseline"] = baseline_state(destination)
    report["preserved"] = ["modelos", "checkpoints", "venv", "baseline",
                           "resultados", "revisiones humanas"]
    return report


def apply_update(destination: Path, manifest: dict) -> dict:
    program_files = sorted(
        name for name in manifest["files"] if name.startswith("programa/"))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_dir = destination / "respaldos_r80"
    backup_dir.mkdir(exist_ok=True)
    backup = backup_dir / f"respaldo_antes_r80_{stamp}.zip"
    replaced, added = [], []
    with zipfile.ZipFile(backup, "x", zipfile.ZIP_DEFLATED) as archive:
        for name in program_files:
            relative = name[len("programa/"):]
            current = destination / relative
            if current.is_file():
                archive.writestr(relative, current.read_bytes())
                replaced.append(relative)
            else:
                added.append(relative)
        archive.writestr("RESPALDO_R80.json", json.dumps(
            {"created_utc": stamp, "replaced": replaced, "added": added,
             "restore": "Extraer sobre la carpeta del programa para revertir "
                        "los archivos reemplazados; borrar los agregados."},
            ensure_ascii=False, indent=2))
    for name in program_files:
        relative = name[len("programa/"):]
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    mismatches = [name for name in program_files
                  if sha256(destination / name[len("programa/"):])
                  != manifest["files"][name]]
    if mismatches:
        raise RuntimeError("Verificación posterior falló en: "
                           + ", ".join(mismatches)
                           + f". Respaldo para revertir: {backup}")
    return {"backup": str(backup), "replaced": len(replaced),
            "added": len(added), "verified_files": len(program_files)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destino", help="Carpeta del programa existente")
    parser.add_argument("--verificar-solo", action="store_true",
                        help="Preflight completo sin escribir")
    args = parser.parse_args(argv)
    try:
        manifest = package_files()
        destination = (clean_path(args.destino) if args.destino
                       else choose_destination()).resolve()
        report = preflight(destination)
    except (ValueError, OSError, json.JSONDecodeError) as error:
        print(f"BLOQUEADO_PREFLIGHT: {error}")
        return 3
    print(json.dumps(report, ensure_ascii=False, indent=2))
    degraded = (report["model_identity"]["state"] != "REAL01_LOCALIZADO"
                or report["baseline"]["state"] != "RECONOCIDA_SOLO_ALCANCE_R78"
                or bool(report["optional_imports_missing"]))
    if args.verificar_solo:
        print("VERIFICACION_SIN_ESCRIBIR_OK" + ("_DEGRADADO" if degraded else ""))
        return 4 if degraded else 0
    try:
        result = apply_update(destination, manifest)
    except (OSError, RuntimeError) as error:
        print(f"FALLO_AL_APLICAR: {error}")
        return 5
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if degraded:
        print("ACTUALIZADO_CON_ESTADO_DEGRADADO_DECLARADO: revise identidad "
              "de modelo/baseline antes de procesar; no se creó ni extendió "
              "ninguna aprobación.")
        return 4
    print("ACTUALIZADO_Y_VERIFICADO")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
