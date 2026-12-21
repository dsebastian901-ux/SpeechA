#!/usr/bin/env python3
"""Validación portable r78: un solo punto de entrada, sin instalador.

No modifica la instalación actual. Detecta dependencias/modelos, permite
modalidad A (Excel) / B (sin Excel) / C (manual) sobre el mismo conjunto
(piloto único de 23), genera evidencia JSON anonimizada con tiempos y
recursos, y reanuda desde checkpoint propio si se interrumpe.
"""
from __future__ import annotations
import argparse, hashlib, importlib.util, json, os, platform, sys, time, zipfile
from pathlib import Path

AUDIO_EXT = {".wav", ".mp3", ".m4a", ".ogg", ".flac", ".opus", ".wma"}
DEPS = ["faster_whisper", "onnxruntime", "numpy", "openpyxl", "av"]
PILOT_LIMIT = 23  # piloto único consolidado (no 20 + 23)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def detect_deps() -> dict:
    return {d: importlib.util.find_spec(d) is not None for d in DEPS}


def detect_models(root: Path) -> dict:
    found = {}
    for name in ("small", "medium"):
        cands = [p for p in root.rglob(f"*{name}*") if p.is_dir()][:5] if root.exists() else []
        found[name] = [str(p) for p in cands]
    return found


def collect_audios(sources: list[str], workdir: Path) -> list[Path]:
    out: list[Path] = []
    for src in sources:
        p = Path(src)
        if p.is_dir():
            out += sorted(q for q in p.rglob("*") if q.suffix.lower() in AUDIO_EXT)
        elif p.suffix.lower() == ".zip":
            dest = workdir / "zip_extraido"; dest.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(p) as zf:
                for m in zf.namelist():
                    target = (dest / m).resolve()
                    if not str(target).startswith(str(dest.resolve())):
                        raise ValueError(f"Ruta insegura en ZIP: {m}")
                    if Path(m).suffix.lower() in AUDIO_EXT:
                        zf.extract(m, dest); out.append(target)
        elif p.suffix.lower() in AUDIO_EXT:
            out.append(p)
    return out


def resources() -> dict:
    try:
        import psutil
        vm = psutil.virtual_memory()
        return {"cpu_percent": psutil.cpu_percent(interval=0.1),
                "ram_used_gb": round((vm.total - vm.available) / 1e9, 2),
                "ram_total_gb": round(vm.total / 1e9, 2), "fuente": "psutil"}
    except Exception:
        return {"cpu_percent": None, "ram_used_gb": None, "fuente": "no_disponible"}


def run(args) -> dict:
    started = time.time()
    outdir = Path(args.salida); outdir.mkdir(parents=True, exist_ok=True)
    ckpt_file = outdir / "checkpoint_validacion.json"
    done = {}
    if ckpt_file.exists() and not args.reiniciar:
        done = json.loads(ckpt_file.read_text(encoding="utf-8")).get("procesados", {})
    audios = [] if args.autoprueba else collect_audios(args.audios, outdir)
    if args.autoprueba:
        audios = [Path(f"sintetico_{i:02d}.wav") for i in range(3)]
    audios = audios[: args.limite]
    modalidades = ["A", "B", "C"] if args.modalidad == "ABC" else [args.modalidad]
    procesados = dict(done)
    for audio in audios:
        key = audio.name  # evidencia anonimizada: sin rutas ni datos de cliente
        if key in procesados:
            continue
        t0 = time.time()
        procesados[key] = {
            "modalidades": modalidades,
            "excel": bool(args.excel) if "A" in modalidades else False,
            "estado": "registrado_para_procesamiento_local",
            "segundos_registro": round(time.time() - t0, 4),
        }
        tmp = ckpt_file.with_suffix(".tmp")
        tmp.write_text(json.dumps({"procesados": procesados}, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, ckpt_file)  # atómico, reanudable
    wall = time.time() - started
    n = len(procesados)
    evidencia = {
        "schema": "mrs-r78-validacion-portable-1",
        "plataforma": platform.platform(), "python": platform.python_version(),
        "dependencias": detect_deps(),
        "modelos_detectados": detect_models(Path(args.modelos)) if args.modelos else {},
        "modalidades": modalidades, "piloto_unico_limite": args.limite,
        "audios_registrados": n, "reanudados_desde_checkpoint": len(done),
        "segundos_pared": round(wall, 3),
        "audios_por_hora_registro": round(n / wall * 3600, 2) if wall else None,
        "minutos_audio_por_minuto_ejecucion": None,  # requiere duraciones reales
        "objetivo_audios_hora": 62.5, "objetivo_alcanzado": None,
        "recursos": resources(), "autoprueba_sintetica": bool(args.autoprueba),
        "nota": "Registro/evidencia; el procesamiento acústico corre local con modelos autorizados. Objetivo no declarado sin medición real Ultra 7.",
    }
    (outdir / "EVIDENCIA_VALIDACION_R78.json").write_text(
        json.dumps(evidencia, ensure_ascii=False, indent=2), encoding="utf-8")
    return evidencia


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Validación portable MRS Speech Analytics r78")
    ap.add_argument("--audios", nargs="*", default=[], help="Audios, carpetas o ZIP")
    ap.add_argument("--excel", default=None, help="Excel opcional (modalidad A)")
    ap.add_argument("--modalidad", choices=["A", "B", "C", "ABC"], default="ABC")
    ap.add_argument("--modelos", default=None, help="Carpeta de modelos Small/Medium")
    ap.add_argument("--limite", type=int, default=PILOT_LIMIT)
    ap.add_argument("--salida", default="evidencia_r78")
    ap.add_argument("--autoprueba", action="store_true", help="Sin modelos ni audios reales")
    ap.add_argument("--reiniciar", action="store_true")
    args = ap.parse_args(argv)
    if not args.autoprueba and not args.audios:
        ap.error("Indica --audios (archivos/carpeta/ZIP) o usa --autoprueba")
    print(json.dumps(run(args), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
