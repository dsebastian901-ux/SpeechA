"""Paquete de actualización r80: programa + lanzador, sin modelos ni datos.

Se construye desde el árbol de trabajo de la rama
muse/r80-segundo-motor-reportes; el manifiesto PAQUETE.json fija el
SHA-256 de cada archivo y se reconcilia con el manifiesto de publicación.
"""
from pathlib import Path
import argparse
import hashlib
import json
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[2]
PRODUCT = ROOT / "proyecto/MRS_Speech_Analytics_v3.6.19_Revision"
SUFFIXES = {".py", ".json", ".yaml", ".yml", ".png", ".ico", ".txt", ".md"}


def build(output: Path) -> dict:
    values: dict[str, bytes] = {}
    tracked = subprocess.check_output(
        ["git", "ls-files", "--",
         "proyecto/MRS_Speech_Analytics_v3.6.19_Revision/app",
         "proyecto/MRS_Speech_Analytics_v3.6.19_Revision/main.py",
         # El chequeo de arranque viaja: docx/pptx opcionales no deben
         # declarar inoperante el programa en la instalación de Danny.
         "proyecto/MRS_Speech_Analytics_v3.6.19_Revision/tools/check_startup_environment.py"],
        cwd=ROOT, text=True).splitlines()
    # Archivos nuevos aún sin commit de la rama r80 también viajan.
    untracked = subprocess.check_output(
        ["git", "ls-files", "--others", "--exclude-standard", "--",
         "proyecto/MRS_Speech_Analytics_v3.6.19_Revision/app"],
        cwd=ROOT, text=True).splitlines()
    for relative in sorted(set(tracked + untracked)):
        path = ROOT / relative
        if "/resources/models/" in relative or "__pycache__" in relative:
            continue
        if path.suffix.lower() not in SUFFIXES or not path.is_file():
            continue
        inside = relative.split("MRS_Speech_Analytics_v3.6.19_Revision/", 1)[1]
        values[f"programa/{inside}"] = path.read_bytes()
    for name in ("actualizar_r80.py", "ACTUALIZAR_R80.cmd", "LEEME.md",
                 "INFORME.md", "MATRIZ_REVISAR_TERCERA_ESCUCHA.md",
                 "laboratorio_whisper.py", "LABORATORIO_WHISPER.cmd",
                 "DICTAMEN_WHISPER.md"):
        raw = (Path(__file__).parent / name).read_bytes()
        if name.endswith(".cmd"):
            raw = raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        values[name] = raw
    branch = subprocess.check_output(
        ["git", "branch", "--show-current"], cwd=ROOT, text=True).strip()
    base = subprocess.check_output(
        ["git", "rev-parse", "68e2ac0bbd984d62ba74cc0ee8042efa652ce56d"],
        cwd=ROOT, text=True).strip()
    manifest = {
        "schema": "mrs-r80-actualizacion-1",
        "branch": branch,
        "base_commit": base,
        "package_version": "r80-segundo-motor-reportes-6-venv-validado-importacion",
        "installer": False,
        "production_authorized": False,
        "operational_closure": False,
        "models_included": False,
        "customer_data_included": False,
        "files": {name: hashlib.sha256(raw).hexdigest()
                  for name, raw in sorted(values.items())},
    }
    values["PAQUETE.json"] = json.dumps(
        manifest, ensure_ascii=False, indent=2).encode()
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "x", zipfile.ZIP_DEFLATED) as archive:
        for name, raw in sorted(values.items()):
            archive.writestr(name, raw)
    with zipfile.ZipFile(output) as archive:
        assert archive.testzip() is None
        for name, expected in manifest["files"].items():
            assert hashlib.sha256(archive.read(name)).hexdigest() == expected
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    output.with_suffix(".zip.sha256").write_text(
        f"{digest}  {output.name}\n", encoding="utf-8")
    return {"file": str(output), "bytes": output.stat().st_size,
            "sha256": digest, "files": len(values),
            "operational_closure": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.output), indent=2))
