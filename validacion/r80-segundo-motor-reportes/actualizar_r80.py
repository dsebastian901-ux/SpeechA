"""Actualización r80 sobre la instalación existente de MRS Speech Analytics.

No es instalador ni reinstalación: solo reemplaza archivos de programa
(app/) con respaldo verificable previo. Nunca toca modelos, checkpoints,
venv, baseline, resultados ni revisiones humanas. No descarga nada, no
crea ni extiende aprobaciones y no anuncia éxito si el preflight bloquea.

La instalación existente se autolocaliza en rutas acotadas y verificadas
(contienen app/ y main.py); si hay una sola se muestra y se pide
confirmación simple, si hay varias se ofrece selector y si no hay
ninguna se pide la carpeta con selector gráfico o manual. El venv ya
validado junto a la instalación se localiza y se re-ejecuta este
actualizador con ese intérprete, en vez de quedarse con el Python del
sistema cuando el paquete se ejecuta desde otra carpeta (Descargas).

Códigos de salida: 0 actualizado y verificado; 2 cancelado por la
usuaria o uso/ruta inválida (sin escribir); 3 bloqueado en preflight
(sin escribir); 4 actualizado o verificado con estado degradado
declarado (modelo/baseline/venv no localizados o falta una dependencia
opcional de exportación Word/PowerPoint); 5 fallo al aplicar
(con respaldo para revertir).
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROGRAM = ROOT / "programa"
MANIFEST = ROOT / "PAQUETE.json"
# Clasificación por uso real: openpyxl sostiene los reportes Excel
# centrales y es requerida para actualizar. docx/pptx solo se importan
# perezosamente al exportar Word/PowerPoint: si faltan, la actualización
# procede con estado degradado declarado y ese formato queda no
# disponible, sin instalar ni descargar nada.
REQUIRED_IMPORTS = ("openpyxl",)
OPTIONAL_EXPORT_IMPORTS = {
    "docx": {"format": "Word", "package": "python-docx"},
    "pptx": {"format": "PowerPoint", "package": "python-pptx"},
}
OPTIONAL_IMPORTS = ("numpy", "onnxruntime", "faster_whisper")

# Instalación conocida de Danny y raíz acotada de búsqueda. Solo tienen
# sentido en Windows; en otros sistemas la búsqueda acotada simplemente
# no encuentra nada y se usa el selector.
KNOWN_INSTALL = Path(
    r"C:\MRS_Desarrollo\SpeechA\proyecto"
    r"\MRS_Speech_Analytics_v3.6.19_Revision")
SEARCH_ROOTS = (Path(r"C:\MRS_Desarrollo"),)
EXCLUDED_DIRS = {"venv", ".venv", "__pycache__", "node_modules", ".git",
                 "respaldos", "respaldos_r80"}
ENV_CONFIRMED = "MRS_R80_DESTINO_CONFIRMADO"
ENV_REEXEC = "MRS_R80_REEJECUTADO_CON_VENV"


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


def is_installation(path: Path) -> bool:
    return (path / "app").is_dir() and (path / "main.py").is_file()


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except (ValueError, OSError):
        return False


def find_installations(package_root: Path = ROOT,
                       known: Path = KNOWN_INSTALL,
                       search_roots=SEARCH_ROOTS,
                       max_depth: int = 4) -> list[Path]:
    """Instalaciones verificadas en rutas acotadas, sin seguir enlaces.

    Excluye venv/.venv/__pycache__/respaldos y la propia carpeta del
    paquete (que contiene programa/app y programa/main.py y nunca debe
    actualizarse a sí misma). La conocida va primero si verifica.
    """
    found: list[Path] = []

    def consider(candidate: Path) -> bool:
        if candidate.is_symlink() or not candidate.is_dir():
            return False
        if _inside(candidate, package_root):
            return False
        if not is_installation(candidate):
            return False
        resolved = candidate.resolve()
        if resolved not in found:
            found.append(resolved)
        return True

    if os.name == "nt" or known.is_absolute():
        consider(known)
    for base in search_roots:
        if not base.is_dir() or base.is_symlink():
            continue
        queue = [(base, 0)]
        while queue:
            current, depth = queue.pop(0)
            if depth > 0 and consider(current):
                continue  # no descender dentro de una instalación
            if depth >= max_depth:
                continue
            try:
                children = sorted(current.iterdir())
            except OSError:
                continue
            for child in children:
                if child.is_symlink() or not child.is_dir():
                    continue
                if child.name in EXCLUDED_DIRS:
                    continue
                if _inside(child, package_root):
                    continue
                queue.append((child, depth + 1))
    return found


def venv_candidates(destination: Path) -> list[Path]:
    """Rutas de intérprete del venv validado cerca del destino."""
    relative = (Path("Scripts") / "python.exe" if os.name == "nt"
                else Path("bin") / "python")
    checked = []
    for base in (destination, destination.parent,
                 destination.parent.parent):
        for name in ("venv", ".venv"):
            checked.append(base / name / relative)
    return checked


def find_venv_interpreter(destination: Path):
    """(intérprete, rutas revisadas); venv válido = python + pyvenv.cfg."""
    checked = venv_candidates(destination)
    for interpreter in checked:
        venv_root = interpreter.parent.parent
        if interpreter.is_file() and (venv_root / "pyvenv.cfg").is_file():
            # Sin resolve(): el python del venv puede ser enlace al del
            # sistema y resolverlo perdería la identidad del venv.
            return interpreter.absolute(), checked
    return None, checked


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


def choose_from_candidates(candidates: list[Path], input_fn=input,
                           use_gui: bool = True):
    """Selector gráfico con la lista detectada y opción manual; en
    consola, lista numerada con 0 = elegir otra carpeta manualmente."""
    if use_gui:
        try:
            import tkinter

            root = tkinter.Tk()
            root.title("Instalaciones de MRS Speech Analytics detectadas")
            tkinter.Label(
                root,
                text="Se detectó más de una instalación. Elija la que "
                     "quiere actualizar:").pack(padx=12, pady=8)
            listbox = tkinter.Listbox(root, width=100,
                                      height=min(len(candidates), 10))
            for candidate in candidates:
                listbox.insert(tkinter.END, str(candidate))
            listbox.selection_set(0)
            listbox.pack(padx=12, pady=4)
            result: dict = {}

            def pick(manual=False):
                if manual:
                    result["manual"] = True
                else:
                    selection = listbox.curselection()
                    if selection:
                        result["path"] = candidates[selection[0]]
                root.destroy()

            tkinter.Button(root, text="Actualizar la seleccionada",
                           command=pick).pack(pady=4)
            tkinter.Button(root, text="Elegir otra carpeta manualmente",
                           command=lambda: pick(manual=True)).pack(pady=4)
            root.mainloop()
            if "path" in result:
                return result["path"]
            if result.get("manual"):
                return None
        except Exception:
            pass
    print("Se detectó más de una instalación de MRS Speech Analytics:")
    for index, candidate in enumerate(candidates, 1):
        print(f"  {index}. {candidate}")
    print("  0. Elegir otra carpeta manualmente")
    while True:
        answer = input_fn("Número de la instalación a actualizar: ").strip()
        if answer == "0":
            return None
        if answer.isdigit() and 1 <= int(answer) <= len(candidates):
            return candidates[int(answer) - 1]
        print("Escriba un número de la lista, o 0 para elegir otra carpeta.")


def resolve_destination(args, input_fn=input, finder=find_installations,
                        chooser=choose_destination, use_gui: bool = True):
    """Destino confirmado o None si la usuaria cancela (sin escribir)."""
    if args.destino:
        destination = clean_path(args.destino).resolve()
        print(f"Carpeta indicada: {destination}")
        return destination
    if os.environ.get(ENV_CONFIRMED):
        return Path(os.environ[ENV_CONFIRMED]).resolve()
    candidates = finder()
    if len(candidates) == 1:
        destination = candidates[0]
        print("Instalación detectada automáticamente:")
        print(f"  {destination}")
        if args.verificar_solo:
            print("Solo se verificará; no se escribirá nada.")
            return destination
        answer = input_fn(
            "¿Actualizar esta instalación? Escriba sí o no: ").strip().lower()
        if answer in {"sí", "si", "s", "yes", "y"}:
            return destination
        print("Cancelado por usted. No se escribió nada. Si la carpeta "
              "correcta es otra, vuelva a ejecutar y elíjala con "
              "--destino \"C:\\ruta\\al\\programa\".")
        return None
    if len(candidates) > 1:
        chosen = choose_from_candidates(candidates, input_fn=input_fn,
                                        use_gui=use_gui)
        if chosen is not None:
            print(f"Instalación elegida: {chosen}")
            return chosen.resolve()
        print("Elegirá la carpeta manualmente.")
    else:
        print("No se detectó la instalación en las rutas conocidas "
              "(" + ", ".join(str(root) for root in SEARCH_ROOTS) + ").")
        print("Seleccione la carpeta del programa (la que contiene "
              "app y main.py).")
    return chooser().resolve()


def maybe_reexec_with_venv(destination: Path, argv, runner=subprocess.run):
    """Re-ejecuta con el venv validado junto al destino.

    Devuelve el código de salida del proceso hijo, o None si no hace
    falta re-ejecutar (ya estamos en ese venv o no hay venv localizado).
    """
    interpreter, checked = find_venv_interpreter(destination)
    if interpreter is None:
        print("No se encontró el entorno virtual (venv) validado junto a "
              "la instalación. Rutas revisadas:")
        for path in checked:
            print(f"  - {path}")
        print(f"Se continúa con el intérprete actual: {sys.executable}. "
              "Si faltan dependencias, la verificación lo dirá y no se "
              "instalará nada.")
        return None
    if os.environ.get(ENV_REEXEC):
        # Proceso hijo tras re-ejecutar: el padre ya anunció el venv;
        # no repetir el mensaje.
        return None
    print(f"Entorno virtual detectado: {interpreter.parent.parent}")
    print(f"Intérprete que se usará: {interpreter}")
    if Path(sys.executable).absolute() == interpreter:
        return None
    if Path(sys.prefix).absolute() == interpreter.parent.parent.absolute():
        return None
    env = dict(os.environ)
    env[ENV_REEXEC] = "1"
    env[ENV_CONFIRMED] = str(destination)
    completed = runner(
        [str(interpreter), str(Path(__file__).resolve()), *argv],
        env=env)
    return completed.returncode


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
            if depth < max_depth and child.name not in EXCLUDED_DIRS:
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
    interpreter, venv_checked = find_venv_interpreter(destination)
    report = {"destination": str(destination),
              "python": sys.version.split()[0],
              "interpreter": sys.executable,
              "venv_interpreter": str(interpreter) if interpreter else None,
              "venv_paths_checked": [str(path) for path in venv_checked]}
    if sys.version_info < (3, 10):
        raise ValueError(
            f"Se requiere Python 3.10 o superior y este intérprete "
            f"({sys.executable}) es {report['python']}. Siguiente acción: "
            "ejecute ACTUALIZAR_R80.cmd dejando que localice el venv "
            "validado junto a la instalación.")
    if _inside(destination, ROOT):
        raise ValueError(
            "La carpeta elegida es la del paquete de actualización, no la "
            "instalación. No se escribió nada. Siguiente acción: elija la "
            "carpeta del programa ya instalado (la que contiene app y "
            "main.py), fuera de la carpeta del paquete.")
    if not is_installation(destination):
        raise ValueError(
            f"La carpeta {destination} no es el programa MRS Speech "
            "Analytics: faltan app/ o main.py. No se escribió nada. "
            "Siguiente acción: elija la carpeta de la instalación "
            "existente (la que contiene app y main.py).")
    def _missing(name):
        try:
            return importlib.util.find_spec(name) is None
        except (ImportError, ValueError):
            return True

    missing = [name for name in REQUIRED_IMPORTS if _missing(name)]
    report["required_imports_missing"] = missing
    report["optional_export_imports_missing"] = [
        {"module": name, **info}
        for name, info in OPTIONAL_EXPORT_IMPORTS.items() if _missing(name)]
    report["optional_imports_missing"] = [
        name for name in OPTIONAL_IMPORTS if _missing(name)]
    if missing:
        venv_note = (
            f"El venv localizado es {interpreter}; si este mensaje "
            "persiste, ese venv está incompleto."
            if interpreter else
            "No se localizó el venv validado junto a la instalación; "
            "rutas revisadas: "
            + "; ".join(str(path) for path in venv_checked) + ".")
        raise ValueError(
            "A este intérprete (" + sys.executable + ") le faltan "
            "la dependencia necesaria para los reportes Excel: "
            + ", ".join(missing) + ". "
            + venv_note + " No se instaló nada y no se escribió nada. "
            "Siguiente acción: verifique que el venv validado esté junto "
            "a la instalación (carpeta venv o .venv) y vuelva a ejecutar.")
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


def optional_export_warnings(report) -> list[str]:
    """Avisos en español de formatos de exportación no disponibles."""
    warnings = []
    for item in report.get("optional_export_imports_missing", []):
        warnings.append(
            f"Formato {item['format']} no disponible: a este entorno le "
            f"falta {item['package']}. La actualización continúa y los "
            "reportes Excel funcionan; no se instaló ni descargó nada. "
            f"Para habilitar {item['format']} después, con su "
            "autorización, instale en el venv: "
            f'"{sys.executable}" -m pip install {item["package"]}')
    return warnings


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destino", help="Carpeta del programa existente")
    parser.add_argument("--verificar-solo", action="store_true",
                        help="Preflight completo sin escribir")
    args = parser.parse_args(argv)
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    try:
        manifest = package_files()
        destination = resolve_destination(args)
        if destination is None:
            return 2
        if not is_installation(destination) or _inside(destination, ROOT):
            # preflight dará el motivo exacto; no re-ejecutar con venv
            # de una carpeta que no es la instalación.
            report = preflight(destination)
        else:
            reexec_code = maybe_reexec_with_venv(destination, raw_argv)
            if reexec_code is not None:
                return reexec_code
            report = preflight(destination)
    except (ValueError, OSError, json.JSONDecodeError) as error:
        print(f"No se actualizó nada. Motivo: {error}")
        return 3
    print(json.dumps(report, ensure_ascii=False, indent=2))
    for warning in optional_export_warnings(report):
        print("AVISO: " + warning)
    degraded = (report["model_identity"]["state"] != "REAL01_LOCALIZADO"
                or report["baseline"]["state"] != "RECONOCIDA_SOLO_ALCANCE_R78"
                or report["venv_interpreter"] is None
                or bool(report["optional_imports_missing"])
                or bool(report["optional_export_imports_missing"]))
    if args.verificar_solo:
        print("Verificación terminada sin escribir nada."
              + (" Estado degradado declarado: revise los avisos "
                 "anteriores (modelo, baseline, venv o formatos de "
                 "exportación opcionales)." if degraded else
                 " Todo localizado."))
        return 4 if degraded else 0
    try:
        result = apply_update(destination, manifest)
    except (OSError, RuntimeError) as error:
        print(f"La actualización falló al aplicar. Motivo: {error}")
        return 5
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if degraded:
        print("Programa actualizado y verificado, con estado degradado "
              "declarado: revise los avisos anteriores (modelo, "
              "baseline, venv o formatos de exportación opcionales). "
              "No se creó ni extendió ninguna aprobación. Si el aviso "
              "es solo de un formato opcional, puede procesar y generar "
              "reportes Excel; ese formato queda no disponible hasta "
              "instalar su paquete en el venv con su autorización.")
        return 4
    print("Programa actualizado y verificado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
