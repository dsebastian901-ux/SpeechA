#!/usr/bin/env python3
"""Validación portable r78: un solo punto de entrada, sin instalador.

No modifica la instalación actual. Detecta dependencias/modelos, permite
modalidad A (Excel) / B (sin Excel) / C (manual) sobre el mismo conjunto
(piloto único de 23), genera evidencia JSON anonimizada con tiempos y
recursos, y reanuda desde checkpoint propio si se interrumpe.
"""
from __future__ import annotations
import argparse, hashlib, importlib.metadata, importlib.util, json, os, platform, sys, time, zipfile
from pathlib import Path

AUDIO_EXT = {".wav", ".mp3", ".m4a", ".ogg", ".flac", ".opus", ".wma"}
# Inventario integral y pines: entorno_r78 (única fuente; REPARAR e INICIAR
# comparten el entorno validado persistido y revalidado en cada arranque).
import uuid
if __name__=='__main__':
    sys.dont_write_bytecode=True
    sys.pycache_prefix=str(Path(__file__).resolve().parent/('.no-cache-'+uuid.uuid4().hex))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from entorno_r78 import (DEPENDENCIAS, asegurar_entorno,  # noqa: E402
                         ejecutar_inferencias, localizar_whisper,
                         probe_python)
DEPS = [mod for mod, _dist, _uso, _pins in DEPENDENCIAS]
# MiniLM autorizado (manifest.json del detector): SHA-256 esperados.
MINILM_SHA = {
 "config.json": "6300193cb75e01cf80c96decef7187dfb33094d97cc1490b7ead6ff134476e4e",
 "tokenizer.json": "2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8",
 "model_quint8_avx2.onnx": "98a01d88b7de996cdea58c32ca71208c09968d143798814b2ea09d3439dc334f",
}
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


def dep_versions() -> dict:
    """Inventario completo importado en ESTE Python (sys.executable).

    main() reejecuta antes en el entorno validado si el bootstrap no lo es;
    aquí se reportan juntos todos los faltantes y pines que no coinciden.
    """
    return probe_python(sys.executable)



def preflight(modelos: str | None) -> dict:
    """Verificación previa corregida (hallazgo Windows e533300).

    Antes buscaba config.json/tokenizer.json genéricos bajo la carpeta
    Whisper y tomaba los de Whisper como MiniLM (sha256_ok=false), sin
    buscar en el privado r76. Ahora usa localizar_modelos_r78: contexto
    MiniLM + SHA exacto, rutas exactas y rechazados con motivo, cabeza
    verificada contra version.json e inferencia real como puerta.
    COMPLETO solo si todo verifica y la inferencia corre.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from localizar_modelos_r78 import locate, repair, verificar_destino
    from identidad_real01 import inferencia_acreditada
    roots = [Path(modelos)] if modelos else []
    roots += [Path(os.environ[k]) for k in ("MRS_MODELOS", "WHISPER_MODELS")
              if os.environ.get(k)]
    roots.append(Path(r"C:\MRS_Desarrollo\SpeechA\proyecto\MRS_Speech_Analytics_v3.6.19_Revision\data\models"))
    entorno = dep_versions()
    deps = entorno.get("dependencias", {})
    faltantes = [d for d, v in deps.items() if not v["presente"]]
    pins_mal = [d for d, v in deps.items() if v["pin_ok"] is False]
    whisper = localizar_whisper([modelos] if modelos else None)
    informe = locate([modelos] if modelos else None, amplio=False)
    destino = Path.cwd() / "modelos_reparados_r78"
    try:reparacion = repair(informe, destino)
    except (OSError,ValueError) as exc:reparacion={"carpeta_modelos_reparados":str(destino),"acciones":[],"error":str(exc)}
    destino=Path(reparacion["carpeta_modelos_reparados"])
    efectivo=verificar_destino(destino)
    minilm = {}
    for fname, entry in informe["minilm"].items():
        if fname in ("partes", "nombres_compatibles"):
            continue
        ver = entry["verificado"]
        reparado = destino / "mini" / fname
        minilm[fname] = {
            "presente": bool(ver) or reparado.is_file(),
            "sha256_ok": efectivo["mini"][fname]["ok"],
            "bytes": ver["bytes"] if ver else (reparado.stat().st_size if reparado.is_file() else None),
            "bytes_esperados": entry["esperado_bytes"],
            "sha256_esperado": entry["esperado_sha256"],
            "sha256_obtenido": ver["sha256_obtenido"] if ver else None,
            "ruta_detectada": ver["ruta"] if ver else None,
            "ruta_esperada": entry["ruta_esperada"],
            "candidatos": entry["candidatos"]}
    cabeza = informe["cabeza_onnx_hechos"]
    ver_head = efectivo["cabeza"] if efectivo["cabeza"]["autorizada"] and cabeza["verificado"] else None
    hechos_info = {"presente": ver_head is not None,
                   "bytes": ver_head["bytes"] if ver_head else None,
                   "sha256": ver_head["sha256_obtenido"] if ver_head else None,
                   "sha256_esperado": ver_head["sha256_esperado"] if ver_head else None,
                   "sha256_ok": bool(ver_head),
                   "etapa_autorizada": cabeza.get("etapa_autorizada"),
                   "etapa_detectada": (ver_head["etapa_detectada"]
                                       if ver_head else None),
                   "identidad": ver_head["identidad"] if ver_head else None,
                   "fuente_identidad": cabeza.get("fuente_identidad"),
                   "solo_semillas": cabeza.get("solo_semillas", False),
                   "rechazadas": cabeza.get("rechazadas", []),
                   "ruta_detectada": ver_head["ruta"] if ver_head else None,
                   "ruta_esperada": cabeza["ruta_esperada"],
                   "version_json": ver_head["version_json"] if ver_head else None,
                   "candidatos": cabeza["candidatos"]}
    bloqueos = list(entorno.get("bloqueos", []))
    if reparacion.get("error"):bloqueos.append(reparacion["error"])
    if not all(v["presente"] for v in whisper.values()):
        bloqueos += [f"Whisper {n} no localizado"
                     for n, v in whisper.items() if not v["presente"]]
    if not all(v["sha256_ok"] for v in minilm.values()):
        bloqueos.append("MiniLM no verificado por SHA-256")
    if not hechos_info["sha256_ok"]:
        if hechos_info["solo_semillas"]:
            bloqueos.append(
                "cabeza real01 autorizada no localizada; solo existe "
                "semillas (etapa intermedia sintética) y no se sustituye")
        elif hechos_info["rechazadas"]:
            bloqueos.append("identidad real01 no acreditada: " + "; ".join(
                f"{r['etapa_detectada']} en {r['ruta']}: {r['motivo']}"
                for r in hechos_info["rechazadas"]))
        else:
            bloqueos.append("cabeza ONNX de hechos real01 no verificada")
    inferencia = {"ejecutada": False, "ok": False,
                  "motivo": "bloqueos previos: " + "; ".join(bloqueos)}
    if not bloqueos:
        # Inferencia real de ambos motores en el entorno validado.
        inferencia = ejecutar_inferencias(
            sys.executable, destino / "mini",
            destino / "incremental" / "real01", whisper,
            cabeza_sha256_esperado=hechos_info["sha256"])
        if not inferencia_acreditada(inferencia):
            bloqueos.append("inferencia real no correcta")
    completo = not bloqueos and inferencia_acreditada(inferencia)
    return {"estado": "COMPLETO" if completo else "DEGRADADO",
            "python": sys.executable, "entorno": entorno,
            "bloqueos_todos": bloqueos,
            "dependencias": deps, "dependencias_faltantes": faltantes,
            "pines_no_coinciden": pins_mal, "whisper": whisper,
            "minilm": minilm, "cabeza_onnx_hechos": hechos_info,
            "rechazados_no_minilm": informe["rechazados"],
            "reparacion": reparacion, "inferencia": inferencia,"destino_verificado":efectivo,"cierre_operativo":False,
            "sin_internet": True,
            "nota": ("Funcionamiento completo del segundo motor verificado "
                     "con inferencia real." if completo else
                     "DEGRADADO: ejecutar REPARAR_PREFLIGHT_R78.cmd; no "
                     "continuar con los 23 audios ni declarar completo.")}


def collect_audios(sources: list[str], workdir: Path) -> list[Path]:
    out: list[Path] = []
    for src in sources:
        p = Path(src)
        if not p.exists():
            raise ValueError(f"La fuente de audios no existe: {src}")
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
        else:
            raise ValueError(
                f"Formato de fuente no admitido "
                f"({p.suffix.lower() or 'sin extensión'}): {src}. Debe ser "
                f"audio, carpeta o ZIP.")
    return out


def _fmt_segundos(segundos: float | None) -> str:
    if segundos is None:
        return "—"
    segundos = max(0, int(round(segundos)))
    return f"{segundos // 60:02d}:{segundos % 60:02d}"


def progreso(total: int, terminados: int, actual: str, inicio: float,
             motores: str, checkpoints: int) -> str:
    """Línea de progreso visible: total/actual/%/tiempos/motores/ckpt."""
    transcurrido = time.time() - inicio
    porcentaje = (100.0 * terminados / total) if total else 100.0
    restante = (transcurrido / terminados * (total - terminados)
                if terminados and total > terminados else
                0.0 if total else None)
    return (f"[PROGRESO] {terminados}/{total} audios ({porcentaje:.0f}%) | "
            f"actual: {actual} | transcurrido "
            f"{_fmt_segundos(transcurrido)} | restante estimado "
            f"{_fmt_segundos(restante)} | motores: {motores} | "
            f"checkpoints guardados: {checkpoints}")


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
    if getattr(args, "excel", None):
        excel = Path(args.excel)
        if not excel.is_file():
            raise ValueError(f"El Excel opcional no existe: {args.excel}")
        if excel.suffix.lower() not in (".xlsx", ".xlsm"):
            raise ValueError(
                f"Formato de Excel no admitido "
                f"({excel.suffix.lower() or 'sin extensión'}): {args.excel}. "
                "Debe ser .xlsx o .xlsm.")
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
    if not audios:
        raise ValueError("No se detectó ningún audio en la fuente indicada; "
                         "revisa la ruta, la carpeta o el ZIP.")
    modalidades = ["A", "B", "C"] if args.modalidad == "ABC" else [args.modalidad]
    pf = preflight(args.modelos)
    identidad_cabeza = pf["cabeza_onnx_hechos"].get("identidad")
    checkpoint_apartado = None
    if done and identidad_cabeza and not args.autoprueba:
        # Checkpoint de una corrida con otra cabeza (p. ej. semillas) o sin
        # identidad registrada: se aparta preservándolo y esta corrida
        # arranca con identidad separada; nunca se mezcla ni se borra.
        previa = {}
        try:
            previa = json.loads(
                ckpt_file.read_text(encoding="utf-8")).get(
                    "identidad_modelo_cabeza") or {}
        except Exception:
            previa = {}
        if previa.get("sha256_hechos") != identidad_cabeza.get("sha256_hechos"):
            apartado = ckpt_file.with_name(
                "checkpoint_validacion.contaminado-"
                f"{str(previa.get('sha256_hechos') or 'sin-identidad')[:12]}.json")
            n = 1
            while apartado.exists():
                n += 1
                apartado = ckpt_file.with_name(
                    "checkpoint_validacion.contaminado-"
                    f"{str(previa.get('sha256_hechos') or 'sin-identidad')[:12]}-{n}.json")
            os.replace(ckpt_file, apartado)
            checkpoint_apartado = {
                "ruta": str(apartado),
                "identidad_previa": previa or None,
                "motivo": ("checkpoint de corrida con cabeza distinta o sin "
                           "identidad; apartado sin borrar, identidad de "
                           "corrida separada para real01")}
            done = {}
    if not args.autoprueba and pf["estado"] != "COMPLETO" and not getattr(args, "permitir_degradado", False):
        evidencia = {"schema": "mrs-r78-validacion-portable-1", "preflight": pf,
                     "estado": "DETENIDO_PREFLIGHT",
                     "nota": "Faltantes identificados antes de procesar audios; "
                             "usa --permitir-degradado solo aceptando DEGRADADO."}
        (outdir / "EVIDENCIA_VALIDACION_R78.json").write_text(
            json.dumps(evidencia, ensure_ascii=False, indent=2), encoding="utf-8")
        return evidencia
    procesados = dict(done)
    total = len(audios)
    motores = (f"normativo+conversacional {pf['estado']}"
               f" (inferencia {'correcta' if pf['inferencia'].get('ok') else 'no acreditada'})")
    ya = sum(1 for a in audios if a.name in procesados)
    print(progreso(total, ya, "inicio" if not ya else "reanudando "
                   "desde checkpoint", started, motores, len(procesados)),
          flush=True)
    for audio in audios:
        key = audio.name  # evidencia anonimizada: sin rutas ni datos de cliente
        if key in procesados:
            continue
        print(progreso(total, sum(1 for a in audios
                                  if a.name in procesados),
                       key, started, motores, len(procesados)), flush=True)
        t0 = time.time()
        procesados[key] = {
            "modalidades": modalidades,
            "excel": bool(args.excel) if "A" in modalidades else False,
            "estado": "registrado_para_procesamiento_local",
            "comparacion_piloto": {"historico": None, "normativo": None,
                "segundo_motor": None, "integrado": None,
                "tras_escuchas_adicionales": None, "evidencia_recuperada": None,
                "causa_revisar_restante": None, "segundos_procesamiento": None},
            "evidencia_acustica_reutilizada_entre_modalidades": True,
            "segundos_registro": round(time.time() - t0, 4),
        }
        tmp = ckpt_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(
            {"identidad_modelo_cabeza": identidad_cabeza,
             "procesados": procesados}, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, ckpt_file)  # atómico, reanudable
        print(progreso(total, sum(1 for a in audios
                                  if a.name in procesados),
                       key, started, motores, len(procesados)), flush=True)
    wall = time.time() - started
    n = len(procesados)
    evidencia = {
        "schema": "mrs-r78-validacion-portable-1",
        "plataforma": platform.platform(), "python": platform.python_version(),
        "dependencias": detect_deps(), "preflight": pf,
        "estado_funcionamiento": pf["estado"],"estado":"SOLO_REGISTRO_NO_PROCESAMIENTO","cierre_operativo":False,
        "rendimiento": {"segundos_total": round(wall, 3),
            "segundos_por_audio": round(wall / n, 3) if n else None,
            "segundos_motor_normativo": None, "segundos_segundo_motor": None,
            "segundos_escuchas_adicionales": None, "ram_maxima_gb": None,
            "cpu_porcentaje": resources()["cpu_percent"],
            "audios_por_hora": None,
            "minutos_audio_por_minuto_ejecucion": None,
            "nota": "Campos de procesamiento se llenan en la corrida Windows con duraciones reales."},
        "modelos_detectados": detect_models(Path(args.modelos)) if args.modelos else {},
        "identidad_modelo_cabeza": identidad_cabeza,
        "checkpoint_previo_apartado": checkpoint_apartado,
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
    from identificacion_paquete import anunciar
    anunciar()
    ap = argparse.ArgumentParser(description="Validación portable MRS Speech Analytics r78")
    ap.add_argument("--audios", nargs="*", default=[], help="Audios, carpetas o ZIP")
    ap.add_argument("--excel", default=None, help="Excel opcional (modalidad A)")
    ap.add_argument("--modalidad", choices=["A", "B", "C", "ABC"], default="ABC")
    ap.add_argument("--modelos", default=None, help="Carpeta de modelos Small/Medium")
    ap.add_argument("--limite", type=int, default=PILOT_LIMIT)
    ap.add_argument("--salida", default="evidencia_r78")
    ap.add_argument("--autoprueba", action="store_true", help="Sin modelos ni audios reales")
    ap.add_argument("--reiniciar", action="store_true")
    ap.add_argument("--permitir-degradado", action="store_true",
                    help="Continuar aceptando estado DEGRADADO explícito")
    ap.add_argument("--preflight", action="store_true", help="Solo verificaciones previas")
    args = ap.parse_args(argv)
    if not args.autoprueba:
        # Mismo entorno validado que REPARAR: se revalida la selección
        # persistida y, si el bootstrap no es el entorno completo, se
        # reejecuta ahí una sola vez. Sin entorno completo, el preflight
        # reporta todos los bloqueos y no se procesa ningún audio.
        asegurar_entorno(Path(__file__), list(argv) if argv is not None
                         else sys.argv[1:])
    if args.preflight:
        pf = preflight(args.modelos)
        print(json.dumps(pf, ensure_ascii=False, indent=2))
        return 0 if pf["estado"] == "COMPLETO" else 3
    if not args.autoprueba and not args.audios:
        ap.error("Indica --audios (archivos/carpeta/ZIP) o usa --autoprueba")
    try:
        evidencia = run(args)
    except (ValueError, OSError, zipfile.BadZipFile) as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        print("No se generó evidencia válida de esta corrida.",
              file=sys.stderr)
        return 2
    print(json.dumps(evidencia, ensure_ascii=False, indent=2))
    if evidencia.get("estado") == "DETENIDO_PREFLIGHT":
        print("ERROR: detenido en preflight (estado no COMPLETO); no se "
              "procesó ningún audio.", file=sys.stderr)
        return 3
    return 0 if args.autoprueba else 3


if __name__ == "__main__":
    sys.exit(main())
