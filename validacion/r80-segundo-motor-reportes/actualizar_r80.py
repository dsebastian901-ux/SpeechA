"""Actualización r80 sobre la instalación existente de MRS Speech Analytics.

No es instalador ni reinstalación: solo reemplaza archivos de programa
(app/) con respaldo verificable previo. Nunca toca modelos, checkpoints,
venv, baseline, resultados ni revisiones humanas. No descarga nada, no
crea ni extiende aprobaciones y no anuncia éxito si el preflight bloquea.

La instalación existente se autolocaliza en rutas acotadas y verificadas
(contienen app/ y main.py); si hay una sola se muestra y se pide
confirmación simple, si hay varias se ofrece selector y si no hay
ninguna se pide la carpeta con selector gráfico o manual. El venv se
elige por capacidad real, no por existencia: cada candidato acotado
(junto a la instalación, padre, abuelo, C:\\MRS_Desarrollo\\SpeechA y
subcarpetas conocidas tipo r76*/venv/.venv) se prueba en subproceso
importando ctranslate2, faster_whisper y openpyxl, y se usa el primero
que realmente carga. Esto corrige el fallo real del laboratorio v5
(2026-12-29): el .venv elegido existía, pero Control de aplicaciones
bloqueó la DLL de ctranslate2 al importar. Si ningún candidato carga,
se bloquea sin escribir con el resultado exacto de cada prueba; nunca
se sugiere desactivar el Control de aplicaciones ni instalar cosas
sueltas. Actualizador y laboratorio comparten esta selección.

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
# Núcleo que un venv debe cargar de verdad para actualizar y para el
# laboratorio: sin ctranslate2/faster_whisper el programa no transcribe
# (fallo real v5: DLL bloqueada por Control de aplicaciones) y sin
# openpyxl no hay reportes Excel. Se prueba importando en subproceso,
# nunca solo con find_spec ni por la existencia de pyvenv.cfg.
CORE_IMPORTS = ("ctranslate2", "faster_whisper", "openpyxl")
PROBE_TIMEOUT_SECONDS = 90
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
KNOWN_SPEECHA_ROOT = Path(r"C:\MRS_Desarrollo\SpeechA")
EXCLUDED_DIRS = {"venv", ".venv", "__pycache__", "node_modules", ".git",
                 "respaldos", "respaldos_r80"}
ENV_CONFIRMED = "MRS_R80_DESTINO_CONFIRMADO"
ENV_REEXEC = "MRS_R80_REEJECUTADO_CON_VENV"
ENV_VENV_VALIDATED = "MRS_R80_VENV_VALIDADO_POR_IMPORTACION"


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


def _venv_interpreter_relative() -> Path:
    return (Path("Scripts") / "python.exe" if os.name == "nt"
            else Path("bin") / "python")


def _is_venv_root(path: Path) -> bool:
    return ((path / "pyvenv.cfg").is_file()
            and (path / _venv_interpreter_relative()).is_file())


def discover_venv_roots(destination: Path, package_root: Path = ROOT,
                        extra_bases=(), max_depth: int = 2,
                        limit: int = 16) -> list[Path]:
    """Raíces de venv candidatos en rutas acotadas, sin seguir enlaces.

    Orden: primero los históricos junto a destino/padre/abuelo
    (venv/.venv), después los descubiertos en esas bases y en
    C:\\MRS_Desarrollo\\SpeechA / C:\\MRS_Desarrollo con profundidad
    limitada, incluidas subcarpetas conocidas tipo r76* (p. ej. el
    entorno validado r76-py312) y cualquier carpeta con «venv» en el
    nombre que sea un venv real (pyvenv.cfg + intérprete). Nunca se
    desciende dentro de un venv candidato ni del paquete.
    """
    bases: list[Path] = []
    for base in (destination, destination.parent,
                 destination.parent.parent, KNOWN_SPEECHA_ROOT,
                 *SEARCH_ROOTS, *extra_bases):
        if base not in bases:
            bases.append(base)
    roots: list[Path] = []

    def consider(root: Path) -> bool:
        if root.is_symlink() or not root.is_dir():
            return False
        if _inside(root, package_root):
            return False
        if not _is_venv_root(root):
            return False
        absolute = root.absolute()
        if absolute not in roots and len(roots) < limit:
            roots.append(absolute)
        return True

    for base in (destination, destination.parent,
                 destination.parent.parent):
        for name in ("venv", ".venv"):
            consider(base / name)
    skip = {"__pycache__", "node_modules", ".git", "respaldos",
            "respaldos_r80", "app", "site-packages", "Lib", "lib"}
    for base in bases:
        if not base.is_dir() or base.is_symlink():
            continue
        if os.name != "nt" and not base.is_absolute():
            continue  # rutas Windows conocidas no aplican aquí
        queue = [(base, 0)]
        while queue and len(roots) < limit:
            current, depth = queue.pop(0)
            try:
                children = sorted(current.iterdir(),
                                  key=lambda p: p.name.lower())
            except OSError:
                continue
            for child in children:
                if child.is_symlink() or not child.is_dir():
                    continue
                if _inside(child, package_root):
                    continue
                name = child.name.lower()
                if name in ("venv", ".venv") or name.startswith("r76") \
                        or "venv" in name:
                    if consider(child):
                        continue  # no descender dentro del venv
                if depth < max_depth and child.name not in skip \
                        and name not in ("venv", ".venv"):
                    queue.append((child, depth + 1))
    return roots


def find_venv_interpreter(destination: Path):
    """(intérprete, rutas revisadas) del primer venv existente.

    Compatibilidad histórica: existencia no basta para elegir; la
    elección real es select_validated_venv() por importación.
    """
    checked = venv_candidates(destination)
    for interpreter in checked:
        venv_root = interpreter.parent.parent
        if interpreter.is_file() and (venv_root / "pyvenv.cfg").is_file():
            # Sin resolve(): el python del venv puede ser enlace al del
            # sistema y resolverlo perdería la identidad del venv.
            return interpreter.absolute(), checked
    return None, checked


_PROBE_CODE = (
    "import importlib, json\n"
    "result = {}\n"
    "for name in __MODULES__:\n"
    "    try:\n"
    "        module = importlib.import_module(name)\n"
    "        result[name] = {'ok': True,\n"
    "                        'version': str(getattr(module, '__version__', ''))}\n"
    "    except BaseException as error:\n"
    "        result[name] = {'ok': False, 'error_type': type(error).__name__,\n"
    "                        'error': str(error)}\n"
    "print(json.dumps(result))\n"
)

_DLL_POLICY_MARKERS = ("control de aplicaciones", "application control",
                       "dll load failed", "directiva de control",
                       "smart app control")


def _classify_probe_error(error_text: str) -> str:
    lowered = (error_text or "").lower()
    if any(marker in lowered for marker in _DLL_POLICY_MARKERS):
        return "DLL_BLOQUEADA_CONTROL_APLICACIONES"
    if "no module named" in lowered:
        return "MODULO_AUSENTE"
    return "ERROR_IMPORTACION"


def probe_interpreter(interpreter, modules=CORE_IMPORTS,
                      runner=subprocess.run,
                      timeout: int = PROBE_TIMEOUT_SECONDS) -> dict:
    """Importa de verdad cada módulo núcleo en un subproceso acotado."""
    interpreter = Path(interpreter)
    code = _PROBE_CODE.replace("__MODULES__", repr(tuple(modules)))
    try:
        completed = runner(
            [str(interpreter), "-c", code],
            capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"interpreter": str(interpreter), "ok": False,
                "modules": {}, "error_type": "TimeoutExpired",
                "error": f"La prueba de importación superó {timeout} s.",
                "classification": "TIMEOUT"}
    except OSError as error:
        return {"interpreter": str(interpreter), "ok": False,
                "modules": {}, "error_type": type(error).__name__,
                "error": str(error),
                "classification": _classify_probe_error(str(error))}
    parsed = None
    for line in reversed((completed.stdout or "").strip().splitlines()):
        try:
            parsed = json.loads(line)
            break
        except ValueError:
            continue
    if not isinstance(parsed, dict):
        detail = ((completed.stderr or "").strip().splitlines() or
                  ["sin salida de la prueba"])[-1]
        return {"interpreter": str(interpreter), "ok": False,
                "modules": {}, "error_type": "ProbeSinResultado",
                "error": detail,
                "classification": _classify_probe_error(detail)}
    failures = {name: info for name, info in parsed.items()
                if not info.get("ok")}
    first_error = ""
    classification = "OK"
    if failures:
        first = next(iter(failures.values()))
        first_error = first.get("error", "")
        classification = _classify_probe_error(first_error)
    return {"interpreter": str(interpreter), "ok": not failures,
            "modules": parsed, "error": first_error,
            "classification": classification,
            "returncode": completed.returncode}


def _probe_summary_line(probe: dict) -> str:
    if probe["ok"]:
        versions = ", ".join(
            f"{name} {info.get('version') or 'ok'}"
            for name, info in probe["modules"].items())
        return f"CARGA ({versions})"
    details = []
    for name, info in probe["modules"].items():
        if not info.get("ok"):
            details.append(f"{name}: {info.get('error_type', 'Error')}: "
                           f"{info.get('error', '')}")
    if not details:
        details.append(f"{probe.get('error_type', 'Error')}: "
                       f"{probe.get('error', '')}")
    return "NO CARGA — " + " | ".join(details)


def select_validated_venv(destination: Path, modules=CORE_IMPORTS,
                          runner=subprocess.run,
                          timeout: int = PROBE_TIMEOUT_SECONDS,
                          roots=None, include_current: bool = True,
                          print_fn=print) -> dict:
    """Primer venv candidato que realmente importa el núcleo.

    Prueba en orden cada candidato acotado y, al final, el intérprete
    actual; muestra el resultado exacto de cada prueba. Devuelve
    interpreter/venv_root elegidos (o None) y todas las pruebas.
    """
    if roots is None:
        roots = discover_venv_roots(destination)
    probes = []
    tried = set()
    for root in roots:
        interpreter = (Path(root) / _venv_interpreter_relative()).absolute()
        if str(interpreter) in tried:
            continue
        tried.add(str(interpreter))
        probe = probe_interpreter(interpreter, modules, runner, timeout)
        probe["venv_root"] = str(Path(root).absolute())
        probes.append(probe)
        print_fn(f"Entorno probado: {root} -> {_probe_summary_line(probe)}")
        if probe["ok"]:
            return {"interpreter": interpreter,
                    "venv_root": Path(root).absolute(),
                    "probes": probes,
                    "checked": [p["venv_root"] for p in probes]}
    if include_current:
        current = Path(sys.executable).absolute()
        if str(current) not in tried:
            probe = probe_interpreter(current, modules, runner, timeout)
            probe["venv_root"] = None
            probes.append(probe)
            print_fn(f"Intérprete actual probado: {current} -> "
                     f"{_probe_summary_line(probe)}")
            if probe["ok"]:
                return {"interpreter": current, "venv_root": None,
                        "probes": probes,
                        "checked": [p["venv_root"] for p in probes
                                    if p["venv_root"]]}
    return {"interpreter": None, "venv_root": None, "probes": probes,
            "checked": [p["venv_root"] for p in probes if p["venv_root"]]}


def format_venv_block_message(selection: dict,
                              modules=CORE_IMPORTS) -> str:
    """Bloqueo claro en español cuando ningún entorno carga el núcleo."""
    lines = [
        "Ningún entorno virtual probado carga los componentes núcleo "
        f"({', '.join(modules)}). No se escribió nada y no se instaló "
        "ni descargó nada.",
        "Entornos probados, con su resultado exacto:",
    ]
    if selection["probes"]:
        for probe in selection["probes"]:
            where = probe.get("venv_root") or probe["interpreter"]
            lines.append(f"  - {where}: {_probe_summary_line(probe)}")
    else:
        lines.append("  - (no se encontró ningún venv candidato en las "
                     "rutas acotadas junto a la instalación)")
    dll_blocked = any(
        probe.get("classification") == "DLL_BLOQUEADA_CONTROL_APLICACIONES"
        for probe in selection["probes"])
    if dll_blocked:
        lines.append(
            "Causa: una directiva de Control de aplicaciones de Windows "
            "bloqueó la DLL de ctranslate2 (ctranslate2._ext) al "
            "importarla en los entornos probados. No desactive el "
            "Control de aplicaciones ni Smart App Control: no es "
            "necesario ni seguro hacerlo.")
    lines.append(
        "Siguiente acción segura: si existe un entorno ya validado de "
        "MRS en otra ruta (por ejemplo el r76-py312 con el que el "
        "programa ya procesó audios), déjelo en su sitio bajo "
        "C:\\MRS_Desarrollo\\SpeechA y vuelva a ejecutar: se buscará y "
        "probará automáticamente. Si todos los entornos quedan "
        "bloqueados por la directiva, pida al administrador del equipo "
        "que autorice el archivo firmado de ctranslate2 de ese entorno "
        "validado (reputación/firma), sin desactivar la protección. "
        "Comparta este mensaje completo para decidir el siguiente paso; "
        "no instale paquetes sueltos.")
    return "\n".join(lines)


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


def maybe_reexec_with_venv(destination: Path, argv, runner=subprocess.run,
                           probe_runner=None, modules=CORE_IMPORTS):
    """Re-ejecuta con el primer venv que realmente carga el núcleo.

    Devuelve el código de salida del proceso hijo, o None si ya estamos
    en el entorno validado. Si ningún candidato carga, levanta
    ValueError con el resultado exacto de cada prueba y no se escribe
    nada (el llamador lo convierte en bloqueo de preflight).
    """
    if os.environ.get(ENV_REEXEC):
        # Proceso hijo tras re-ejecutar: el padre ya probó y anunció el
        # venv validado por importación; no repetir pruebas ni mensaje.
        return None
    selection = select_validated_venv(
        destination, modules=modules,
        runner=probe_runner or subprocess.run)
    interpreter = selection["interpreter"]
    if interpreter is None:
        raise ValueError(format_venv_block_message(selection, modules))
    venv_root = selection["venv_root"]
    if venv_root is not None:
        print(f"Entorno virtual validado por importación real: {venv_root}")
    else:
        print("Sin venv candidato que cargue; el intérprete actual sí "
              "carga el núcleo y se usa ese, declarado.")
    print(f"Intérprete que se usará: {interpreter}")
    if Path(sys.executable).absolute() == interpreter:
        return None
    if venv_root is not None and \
            Path(sys.prefix).absolute() == venv_root.absolute():
        return None
    env = dict(os.environ)
    env[ENV_REEXEC] = "1"
    env[ENV_CONFIRMED] = str(destination)
    env[ENV_VENV_VALIDATED] = str(interpreter)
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


def preflight(destination: Path, probe_runner=None,
              modules=CORE_IMPORTS) -> dict:
    interpreter, venv_checked = find_venv_interpreter(destination)
    report = {"destination": str(destination),
              "python": sys.version.split()[0],
              "interpreter": sys.executable,
              "venv_interpreter": str(interpreter) if interpreter else None,
              "venv_paths_checked": [str(path) for path in venv_checked],
              "venv_candidates_discovered": [
                  str(root) for root in discover_venv_roots(destination)]}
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
    # Importación real del núcleo en este intérprete (no find_spec): un
    # venv puede existir y aun así no cargar la DLL de ctranslate2 por
    # Control de aplicaciones, como en el fallo real del laboratorio v5.
    if os.environ.get(ENV_VENV_VALIDATED) == str(
            Path(sys.executable).absolute()):
        report["core_imports_probe"] = {
            "interpreter": sys.executable, "ok": True,
            "validated_by": "proceso padre, por importación real"}
    else:
        probe = probe_interpreter(
            Path(sys.executable).absolute(), modules,
            probe_runner or subprocess.run)
        report["core_imports_probe"] = probe
        if not probe["ok"]:
            selection = {"probes": [dict(
                probe, venv_root=str(
                    Path(sys.executable).absolute().parent.parent))]}
            raise ValueError(format_venv_block_message(selection, modules))
    if _is_venv_root(Path(sys.prefix)):
        report["venv_interpreter"] = str(Path(sys.executable).absolute())
    else:
        # El núcleo carga en el intérprete actual sin venv: se declara,
        # no se presenta un venv existente pero no usado como validado.
        report["venv_interpreter"] = None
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
