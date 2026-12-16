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
import shutil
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
REQUIRED_MODULES = ("numpy", "onnxruntime", "tokenizers", "torch", "onnx")


class LauncherError(RuntimeError):
    pass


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
        raise LauncherError(f"Falta el archivo privado requerido: {path.name}")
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
        raise LauncherError(f"No existe el directorio privado: {private}")

    partitions = {}
    for name, expected in (expected_partitions or EXPECTED_PARTITIONS).items():
        found = count_jsonl(private / "corpus" / f"{name}.jsonl")
        partitions[name] = found
        if found != expected:
            raise LauncherError(
                f"Partición {name}: se esperaban {expected} conversaciones "
                f"y se encontraron {found}. No se entrena con un corpus distinto.")

    annotations = private / "annotations" / "training.jsonl"
    if not annotations.is_file():
        # Algunas copias restauradas conservan el nombre de la etapa reforzada.
        candidates = sorted(private.glob("annotations*/training.jsonl"))
        if len(candidates) != 1:
            raise LauncherError(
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
                raise LauncherError(
                    "Una anotación asistida no declara human_verified=false. "
                    "Se detiene para no mezclarla con referencias humanas.")
            if item.get("origin") not in ("RULE_ASSISTED_TEXT", "BLIND_TEXT_HYPOTHESIS"):
                raise LauncherError(
                    "Origen de anotación no admitido para esta etapa: "
                    f"{item.get('origin')!r}. No se mezcla con confirmaciones humanas.")
            if item.get("part") not in (None, "DEVELOPMENT"):
                raise LauncherError("Anotación fuera de DEVELOPMENT; posible fuga de reserva.")
            keys.add(str(item.get("key", "")))
    if fragments != expected_fragments or len(keys) != expected_conversations:
        raise LauncherError(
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
        raise LauncherError(
            "La carpeta MiniLM indicada no contiene config.json, tokenizer.json "
            "y model_quint8_avx2.onnx (o sus cinco partes .part000-.part004).")
    env = os.environ.get("MRS_R76_MINILM")
    if env:
        return find_minilm(Path(env))
    for base in search_roots():
        for candidate in [base, *[p for p in base.iterdir() if p.is_dir()]]:
            if has_minilm(candidate):
                return candidate.resolve()
    raise LauncherError(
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
    raise LauncherError(
        "No se localizó el directorio privado restaurado (corpus/ + annotations/). "
        "Indíquelo con --privado \"C:\\ruta\\privada\" o restaure primero el ZIP "
        "privado con --respaldo. No se crea un corpus nuevo ni sintético.")


def restore_backup(archive: Path, destination: Path, root: Path) -> Path:
    """Verifica y restaura el ZIP privado usando respaldo_privado.py de r75."""
    if is_inside(destination, root):
        raise LauncherError("El destino de restauración debe estar fuera del repositorio.")
    if destination.exists():
        raise LauncherError(f"El destino ya existe; no se sobrescribe: {destination}")
    with zipfile.ZipFile(archive) as bundle:
        names = set(bundle.namelist())
    required = {"MANIFEST_BACKUP.json", "corpus/DEVELOPMENT.jsonl",
                "annotations/training.jsonl"}
    if not required.issubset(names):
        raise LauncherError(
            "El ZIP no parece el respaldo privado r75: faltan "
            + ", ".join(sorted(required - names)))
    script = incremental_dir(root) / "respaldo_privado.py"
    run([sys.executable, str(script), "verify", str(archive),
         "--destination", str(destination)])
    return destination.resolve()


def run(command: list[str], cwd: Path | None = None) -> None:
    print("\n> " + " ".join(f'"{part}"' if " " in part else part for part in command),
          flush=True)
    completed = subprocess.run(command, cwd=cwd)
    if completed.returncode != 0:
        raise LauncherError(
            f"La etapa terminó con código {completed.returncode}. "
            "Corrija la causa y vuelva a ejecutar ENTRENAR_R76.cmd; "
            "las etapas completadas se omiten y no se repite el entrenamiento hecho.")


def check_dependencies(root: Path, install: bool) -> dict:
    missing = [name for name in REQUIRED_MODULES
               if importlib.util.find_spec(name) is None]
    report = {"python": sys.version.split()[0], "missing": missing}
    if not missing:
        return report
    if not install:
        raise LauncherError(
            "Faltan dependencias en este Python: " + ", ".join(missing) + ". "
            "Vuelva a ejecutar y acepte instalarlas, o use el entorno MRS existente. "
            "No se descargó MiniLM.")
    app = root / "proyecto" / "MRS_Speech_Analytics_v3.6.19_Revision"
    train_req = (root / "validacion" / "r75-inteligencia-conversacional-20261213"
                 / "especializado" / "requirements-train.txt")
    run([sys.executable, "-m", "pip", "install",
         "-r", str(app / "requirements-hybrid.txt"), "-r", str(train_req)])
    still = [name for name in REQUIRED_MODULES if importlib.util.find_spec(name) is None]
    if still:
        raise LauncherError("Siguen faltando dependencias tras instalar: " + ", ".join(still))
    report["installed"] = True
    return report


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


def stage_state(private: Path) -> dict:
    heads = private / "models" / "heads"
    seeds = private / "models" / "incremental" / "semillas"
    real = private / "models" / "incremental" / "real01"
    return {
        "backbone": (heads / "secuencia.onnx").is_file()
                    and (private / "models" / "reconstruction.json").is_file(),
        "seeds": (seeds / "version.json").is_file(),
        "real": (real / "learning.json").is_file(),
    }


def backups(private: Path) -> list[Path]:
    folder = private.parent / "mrs-r75-respaldos"
    return sorted(folder.glob("MRS_R75_Continuidad_*.zip")) if folder.is_dir() else []


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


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
                command = [sys.executable, "-c", bootstrap, str(private),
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

    if args.respaldo:
        destination = args.destino_restauracion or (
            Path.home() / "Documents" / "mrs-r75-reconstruccion")
        private = restore_backup(args.respaldo.resolve(), destination.resolve(), root)
    else:
        private = find_private_root(args.privado, root)

    report: dict = {"schema": "mrs-r76-launcher-1", "training_executed": False,
                    "minilm_downloaded": False, "synthetic_substitute_used": False,
                    "rules_or_weights_changed": False,
                    "audio_throughput_500_in_8h_verified": False}
    report["corpus"] = validate_private_root(private, root)
    print(f"Corpus privado verificado: {report['corpus']['annotated_conversations']} "
          f"conversaciones anotadas, {report['corpus']['fragments']} fragmentos "
          "asistidos (human_verified=false).")
    report["dependencies"] = check_dependencies(root, args.instalar_dependencias)

    minilm_source = find_minilm(args.minilm)
    run([sys.executable, str(inc / "minilm_manual" / "verificar_importar.py"),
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
    state = stage_state(private)
    trainer = inc / "reconstruccion_entrenar.py"
    if not state["backbone"]:
        move_partial(private / "models" / "heads")
        move_partial(private / "annotations" / "head_targets.jsonl")
        run([sys.executable, str(trainer), "backbone", str(private),
             "--annotations", str(annotations)], cwd=inc)
        report["training_executed"] = True
    if not stage_state(private)["seeds"]:
        move_partial(private / "models" / "incremental" / "semillas")
        run([sys.executable, str(trainer), "seeds", str(private)], cwd=inc)
        report["training_executed"] = True
    if not stage_state(private)["real"]:
        move_partial(private / "models" / "incremental" / "real01")
        run([sys.executable, str(trainer), "real", str(private),
             "--annotations", str(annotations),
             "--previous", str(private / "models" / "incremental" / "semillas"),
             "--name", "real01"], cwd=inc)
        report["training_executed"] = True
    report["stages"] = stage_state(private)
    if not all(report["stages"].values()):
        raise LauncherError("Alguna etapa no produjo su salida esperada; revise el registro.")

    # Restauración e inferencia de comprobación con los pesos ya generados.
    run([sys.executable, str(inc / "restaurar_reconstruccion.py"),
         "probe", str(private)], cwd=inc)
    run([sys.executable, str(inc / "restaurar_reconstruccion.py"),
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
    run([sys.executable, str(inc / "respaldo_privado.py"), "backup",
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
        print(f"\nDETENIDO: {error}", file=sys.stderr)
        raise SystemExit(2)
