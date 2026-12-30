"""Laboratorio Whisper comparable para la Windows de Danny.

Mismos audios, tres perfiles (actual/calidad/rendimiento), modelos
existentes sin descargar nada. Escribe en carpeta separada con identidad
por perfil; nunca toca checkpoints, resultados ni revisiones previas.
El resumen compartible no contiene texto de clientes: solo métricas.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from actualizar_r80 import (  # noqa: E402
    CORE_IMPORTS, ENV_VENV_VALIDATED, find_installations,
    format_venv_block_message, is_installation, select_validated_venv)

AUDIO_SUFFIXES = {".wav", ".mp3", ".m4a", ".ogg", ".opus", ".flac", ".aac"}
PROFILES = ("actual", "calidad", "rendimiento")


def process_memory_mb():
    try:
        import psutil
        return round(psutil.Process().memory_info().rss / 1048576, 1)
    except Exception:
        pass
    try:
        import resource
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    except Exception:
        return None


def weak_segment(segment):
    logprob = segment.get("avg_logprob")
    no_speech = segment.get("no_speech_prob")
    compression = segment.get("compression_ratio")
    return bool(
        (isinstance(logprob, (int, float)) and logprob < -1.0)
        or (isinstance(no_speech, (int, float)) and no_speech > 0.6)
        or (isinstance(compression, (int, float)) and compression > 2.4))


def numeric_tokens(text):
    return re.findall(r"\d+(?:[.,]\d+)?", text or "")


def summarize(data, wall_seconds, cpu_seconds):
    segments = data.get("segmentos") or []
    logprobs = [s["avg_logprob"] for s in segments
                if isinstance(s.get("avg_logprob"), (int, float))]
    words = [w for s in segments for w in (s.get("palabras") or [])]
    word_probs = [w["probabilidad"] for w in words
                  if isinstance(w.get("probabilidad"), (int, float))]
    duration = float(data.get("duracion_segundos") or 0)
    return {
        "wall_seconds": round(wall_seconds, 3),
        "cpu_seconds": round(cpu_seconds, 3),
        "audio_seconds": duration,
        "realtime_factor": round(wall_seconds / duration, 4) if duration else None,
        "segments": len(segments),
        "weak_segments": sum(1 for s in segments if weak_segment(s)),
        "mean_avg_logprob": (round(sum(logprobs) / len(logprobs), 4)
                             if logprobs else None),
        "words": len(words),
        "mean_word_probability": (round(sum(word_probs) / len(word_probs), 4)
                                  if word_probs else None),
        "numeric_tokens": len(numeric_tokens(data.get("texto"))),
        "text_chars": len(data.get("texto") or ""),
        "profile": data.get("perfil_whisper"),
        "model": data.get("modelo"),
        "versions": data.get("versiones_asr"),
    }


def analyze_stage(install, data, audio):
    """Motor normativo + segundo motor sobre la transcripción del perfil.

    Sin contexto Excel ni aprendizaje local forzado: compara el efecto de
    la transcripción, no acredita dictaminación operativa.
    """
    from app.models.transcriptions import TranscriptionModel
    from app.services.analytics_service import AnalyticsService
    transcription = TranscriptionModel(
        file_name=audio.name, audio_path=str(audio),
        text=data.get("texto") or "", model_name=data.get("modelo") or "",
        duration_seconds=float(data.get("duracion_segundos") or 0),
        segments=data.get("segmentos") or [],
        metadata={"laboratorio_whisper": True})
    began = time.perf_counter()
    try:
        analysis = AnalyticsService.analyze_transcription(
            transcription, _apply_local_learning=False)
    except Exception as error:  # se declara, no se finge resultado
        return {"seconds": round(time.perf_counter() - began, 3),
                "error": type(error).__name__}
    result = {"seconds": round(time.perf_counter() - began, 3)}
    for field in ("classification", "clasificacion", "final_result",
                  "score", "quality_score"):
        value = getattr(analysis, field, None)
        if isinstance(value, (str, int, float, bool)):
            result[field] = value
    metadata = getattr(analysis, "metadata", None)
    if isinstance(metadata, dict):
        for field in ("final_result", "review_causes", "causas_revision"):
            if field in metadata:
                result[field] = metadata[field]
    return result


def choose_audios(args):
    audios = []
    for value in args.audios or []:
        path = Path(value).expanduser()
        if path.is_dir():
            audios.extend(sorted(p for p in path.iterdir()
                                 if p.suffix.lower() in AUDIO_SUFFIXES))
        elif path.is_file():
            audios.append(path)
    if not audios:
        try:
            import tkinter
            from tkinter import filedialog
            root = tkinter.Tk(); root.withdraw()
            chosen = filedialog.askopenfilenames(
                title="Seleccione hasta 3 audios de muestra para comparar "
                      "perfiles Whisper (no se comparte el texto)")
            root.destroy()
            audios = [Path(p) for p in chosen]
        except Exception:
            pass
    return audios[:args.max_audios]


def _write_diagnostic(payload):
    """Diagnóstico claro junto al laboratorio, sin datos de clientes."""
    payload = {"schema": "mrs-laboratorio-whisper-diagnostico-1",
               "created_utc": datetime.now(timezone.utc).strftime(
                   "%Y%m%d_%H%M%S"),
               "customer_text_included": False, **payload}
    try:
        path = ROOT / "DIAGNOSTICO_LABORATORIO_WHISPER.json"
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                        encoding="utf-8")
        print(f"Diagnóstico guardado en: {path}")
    except OSError:
        pass


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audios", nargs="*",
                        help="Audios o carpeta de muestra")
    parser.add_argument("--destino", help="Carpeta del programa instalado")
    parser.add_argument("--max-audios", type=int, default=3)
    parser.add_argument("--salida", help="Carpeta de resultados del laboratorio")
    args = parser.parse_args(argv)

    if args.destino:
        install = Path(args.destino).expanduser().resolve()
    elif os.environ.get("MRS_LAB_INSTALL"):
        install = Path(os.environ["MRS_LAB_INSTALL"]).resolve()
    else:
        candidates = find_installations(package_root=ROOT)
        if not candidates:
            print("No se localizó la instalación en rutas conocidas. "
                  "Use --destino \"C:\\ruta\\al\\programa\".")
            return 3
        install = candidates[0]
        print(f"Instalación detectada: {install}")
        answer = input("¿Usar esta instalación? Escriba sí o no: ").strip().lower()
        if answer not in {"sí", "si", "s", "yes", "y"}:
            print("Cancelado. No se escribió nada.")
            return 3

    if not is_installation(install):
        print(f"La carpeta {install} no es el programa MRS Speech "
              "Analytics: faltan app/ o main.py. No se escribió nada.")
        return 3

    # Mismo venv validado por importación real que el actualizador:
    # existir no basta (fallo v5: Control de aplicaciones bloqueó la
    # DLL de ctranslate2 en el .venv elegido por existencia).
    if not os.environ.get("MRS_LAB_REEXEC"):
        selection = select_validated_venv(install, modules=CORE_IMPORTS)
        interpreter = selection["interpreter"]
        if interpreter is None:
            message = format_venv_block_message(selection, CORE_IMPORTS)
            print(message)
            _write_diagnostic({
                "estado": "BLOQUEADO_SIN_ENTORNO_VALIDADO",
                "install": str(install), "probes": selection["probes"],
                "mensaje": message})
            return 3
        if selection["venv_root"] is not None:
            print("Entorno virtual validado por importación real: "
                  f"{selection['venv_root']}")
        print(f"Intérprete que se usará: {interpreter}")
        if Path(sys.executable).absolute() != interpreter:
            env = dict(os.environ, MRS_LAB_REEXEC="1",
                       MRS_LAB_INSTALL=str(install))
            env[ENV_VENV_VALIDATED] = str(interpreter)
            return subprocess.run(
                [str(interpreter), str(Path(__file__).resolve()),
                 *sys.argv[1:]], env=env).returncode

    # Preflight completo antes de crear resultados: modelo local
    # existente (sin descargar) y Whisper cargado de verdad.
    sys.path.insert(0, str(install))
    os.chdir(install)
    try:
        from app.services.offline_model_service import local_model_source
        from app.services.whisper_service import WhisperService
        runtime_probe = WhisperService.get_runtime_configuration()
        model_source = local_model_source(runtime_probe["model"])
    except Exception as error:
        message = (f"Modelo Whisper local no disponible o incompleto: "
                   f"{error} No se descargó nada y no se creó carpeta "
                   "de resultados. Siguiente acción: verifique que el "
                   "modelo small ya importado siga en su ruta local "
                   "validada y vuelva a ejecutar.")
        print(message)
        _write_diagnostic({"estado": "BLOQUEADO_MODELO_LOCAL",
                           "install": str(install),
                           "interpreter": sys.executable,
                           "mensaje": message})
        return 3
    print(f"Modelo local verificado sin descargar: {model_source}")

    audios = choose_audios(args)
    if not audios:
        print("Sin audios de muestra. No se escribió nada.")
        return 3

    service = WhisperService()
    preload_began = time.perf_counter()
    try:
        service.load_model()
    except Exception as error:
        message = (f"Whisper no cargó en el entorno validado: {error} "
                   "No se creó carpeta de resultados vacía. Comparta "
                   "este mensaje y DIAGNOSTICO_LABORATORIO_WHISPER.json; "
                   "no desactive el Control de aplicaciones ni instale "
                   "paquetes sueltos.")
        print(message)
        _write_diagnostic({"estado": "BLOQUEADO_CARGA_WHISPER",
                           "install": str(install),
                           "interpreter": sys.executable,
                           "model_source": model_source,
                           "mensaje": message})
        return 3
    preload_seconds = round(time.perf_counter() - preload_began, 3)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    output = (Path(args.salida).expanduser().resolve() if args.salida
              else ROOT / f"laboratorio_whisper_{stamp}")
    output.mkdir(parents=True, exist_ok=False)
    print(f"Resultados separados en: {output}")
    runtime = service.get_runtime_configuration()
    print(f"Modelo precargado una vez ({runtime['model']}, "
          f"{runtime['device']}/{runtime['compute_type']}) en "
          f"{preload_seconds} s; se reutiliza en todos los perfiles.")

    report = {"schema": "mrs-laboratorio-whisper-1",
              "created_utc": stamp, "install": str(install),
              "interpreter": sys.executable, "runtime": runtime,
              "preload_seconds": preload_seconds,
              "memory_mb_after_preload": process_memory_mb(),
              "profiles": {}, "audios": len(audios),
              "customer_text_included": False,
              "wer": None,
              "wer_note": "Sin referencia humana no se inventa WER."}
    texts = {}
    for profile in PROFILES:
        rows = []
        for index, audio in enumerate(audios, 1):
            profile_dir = output / profile / f"audio_{index}"
            profile_dir.mkdir(parents=True, exist_ok=True)
            cpu_began, wall_began = time.process_time(), time.perf_counter()
            data = service.transcribe_audio(
                audio_path=audio, output_directory=profile_dir,
                profile=profile)
            wall = time.perf_counter() - wall_began
            row = summarize(data, wall, time.process_time() - cpu_began)
            checkpoint_began = time.perf_counter()
            (profile_dir / "resumen.json").write_text(
                json.dumps(row, ensure_ascii=False, indent=2),
                encoding="utf-8")
            row["checkpoint_write_seconds"] = round(
                time.perf_counter() - checkpoint_began, 4)
            row["analytics"] = analyze_stage(install, data, audio)
            row["memory_mb"] = process_memory_mb()
            rows.append(row)
            texts.setdefault(index, {})[profile] = data.get("texto") or ""
            print(f"[{profile}] audio {index}/{len(audios)}: "
                  f"{row['wall_seconds']} s, débiles "
                  f"{row['weak_segments']}/{row['segments']}")
        total_wall = sum(r["wall_seconds"] for r in rows)
        total_audio = sum(r["audio_seconds"] for r in rows)
        report["profiles"][profile] = {
            "audios": rows, "total_wall_seconds": round(total_wall, 3),
            "total_audio_seconds": total_audio,
            "audios_per_hour_at_this_sample": (
                round(len(rows) / total_wall * 3600, 2) if total_wall else None),
            "weak_segments": sum(r["weak_segments"] for r in rows),
            "segments": sum(r["segments"] for r in rows)}

    for index, by_profile in texts.items():
        base = by_profile.get("actual", "")
        for profile in PROFILES[1:]:
            report["profiles"][profile].setdefault("vs_actual", []).append({
                "audio": index,
                "text_similarity": round(difflib.SequenceMatcher(
                    None, base, by_profile.get(profile, "")).ratio(), 4),
                "numeric_tokens_actual": len(numeric_tokens(base)),
                "numeric_tokens_profile": len(
                    numeric_tokens(by_profile.get(profile, "")))})

    summary = output / "RESUMEN_ANONIMIZADO.json"
    summary.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                       encoding="utf-8")
    print()
    print("Comparación (misma muestra; no acredita mejora sin adjudicación):")
    for profile in PROFILES:
        item = report["profiles"][profile]
        print(f"  {profile}: {item['total_wall_seconds']} s, "
              f"~{item['audios_per_hour_at_this_sample']} audios/h en esta "
              f"muestra, segmentos débiles {item['weak_segments']}/"
              f"{item['segments']}")
    print(f"Comparta solo: {summary}")
    print("Las transcripciones locales quedan en esta carpeta; no las comparta.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
