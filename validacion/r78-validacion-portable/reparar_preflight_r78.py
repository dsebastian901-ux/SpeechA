#!/usr/bin/env python3
"""Reparador único del preflight Windows r78 (doble clic).

En UNA sola ejecución: identifica el Python bootstrap, localiza y prueba
todos los entornos virtuales previos (r76-py312 y variantes) importando
todas las dependencias de ambos motores, reutiliza el compatible validado
(persistido y revalidado; INICIAR usa el mismo), localiza MiniLM/cabeza ONNX
y Whisper small/medium con rutas y hashes, busca ruedas locales antes que
cualquier descarga, y prueba inferencia real de ambos motores en el entorno
elegido. COMPLETO solo si entorno + modelos + inferencia verifican. No
procesa audios, no descarga, no sobrescribe instalaciones.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import uuid
if __name__=='__main__':
    sys.dont_write_bytecode=True
    sys.pycache_prefix=str(Path(__file__).resolve().parent/('.no-cache-'+uuid.uuid4().hex))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from entorno_r78 import (ejecutar_inferencias, localizar_whisper,
                         resolver_entorno)
from localizar_modelos_r78 import MINILM_ORIGEN, locate, repair, verificar_destino
from identidad_real01 import inferencia_acreditada


def _ask(prompt: str) -> bool:
    try:
        return input(prompt).strip().lower() in ("s", "si", "sí", "y", "yes")
    except EOFError:
        return False


def diagnose(extra_roots=None, destino=None, reparar=True, ask=None,
             runner=None, paquete=None) -> dict:
    paquete = Path(paquete) if paquete else Path(__file__).resolve().parent
    entorno = resolver_entorno(extra_roots or None, paquete,
                               runner=runner, ask=None)
    elegido = entorno.get("elegido") or {}
    informe = locate(extra_roots)
    destino = Path(destino) if destino else Path.cwd() / "modelos_reparados_r78"
    try:reparacion = repair(informe, destino) if reparar else None
    except (OSError,ValueError) as exc:reparacion={"carpeta_modelos_reparados":str(destino),"acciones":[],"error":str(exc)}
    if reparacion:destino=Path(reparacion['carpeta_modelos_reparados'])
    efectivo=verificar_destino(destino)
    whisper = localizar_whisper(extra_roots or None, paquete)

    mini_ok=all(v['ok'] for v in efectivo['mini'].values())
    cabeza_ok=efectivo['cabeza']['autorizada'] and informe['cabeza_onnx_hechos']['verificado'] is not None
    whisper_ok = all(v["presente"] for v in whisper.values())
    entorno_ok = entorno["estado_entorno"] == "COMPLETO"

    # Todos los bloqueos juntos, en una pasada: entorno, modelos, Whisper.
    bloqueos: list[str] = []
    if reparacion and reparacion.get("error"):bloqueos.append(reparacion["error"])
    if not mini_ok:bloqueos.append("MiniLM efectivo no coincide con sus SHA autorizados")
    if not entorno_ok:
        bloqueos += [f"entorno: {b}" for b in entorno["bloqueos"]]
    faltantes = []
    for fname in ("config.json", "tokenizer.json", "model_quint8_avx2.onnx"):
        entry = informe["minilm"][fname]
        reparado = (destino / "mini" / fname).is_file()
        if not efectivo["mini"][fname]["ok"]:
            bloqueos.append(f"MiniLM {fname} no verificado "
                            f"(esperado en {entry['ruta_esperada']})")
            faltantes.append({
                "archivo": fname, "ruta_esperada": entry["ruta_esperada"],
                "bytes_esperados": entry["esperado_bytes"],
                "sha256_esperado": entry["esperado_sha256"],
                "origen": MINILM_ORIGEN,
                "accion": ("No descargar automáticamente. Si no aparece en "
                           "ninguna instalación/respaldo, se requiere "
                           "autorización expresa para obtenerlo de su origen "
                           "documentado (Apache-2.0) y verificar su SHA.")})
    if not cabeza_ok:
        estado = informe["cabeza_onnx_hechos"]["estado_npz"]
        if informe["cabeza_onnx_hechos"].get("solo_semillas"):
            bloqueos.append(
                "cabeza real01 autorizada no localizada; solo existe "
                "semillas (etapa intermedia sintética) y no se sustituye "
                f"(esperada en {informe['cabeza_onnx_hechos']['ruta_esperada']})")
        elif informe["cabeza_onnx_hechos"].get("rechazadas"):
            bloqueos.append("identidad real01 no acreditada: " + "; ".join(
                f"{r['etapa_detectada']} en {r['ruta']}: {r['motivo']}"
                for r in informe["cabeza_onnx_hechos"]["rechazadas"]))
        else:
            bloqueos.append("cabeza ONNX de hechos real01 no verificada "
                            f"(esperada en {informe['cabeza_onnx_hechos']['ruta_esperada']})")
        faltantes.append({
            "archivo": "hechos.int8.onnx + version.json",
            "ruta_esperada": informe["cabeza_onnx_hechos"]["ruta_esperada"],
            "estado_npz_localizados": estado,
            "respaldos_zip_con_miembros": informe["respaldos_zip"],
            "accion": ("Si aparece en un ZIP de respaldo, extraer solo esos "
                       "miembros a carpeta nueva y verificar contra "
                       "version.json. Si nunca fue generada pero existe "
                       "estado.npz/respaldo r76, regenerar la exportación "
                       "desde el estado entrenado con el procedimiento "
                       "automatizado del lanzador r76 (reutiliza "
                       "entrenamiento/respaldos, no reentrena desde cero) "
                       "previa autorización. No inventar pesos.")})
    for name, info in whisper.items():
        if not info["presente"]:
            bloqueos.append(f"Whisper {name} no localizado (model.bin)")

    inferencia = {"ejecutada": False, "ok": False,
                  "motivo": "bloqueos previos: " + "; ".join(bloqueos)
                  if bloqueos else "sin componentes"}
    if entorno_ok and mini_ok and cabeza_ok and whisper_ok:
        inferencia = ejecutar_inferencias(
            elegido["ruta"], destino / "mini",
            destino / "incremental" / "real01", whisper, runner=runner,
            cabeza_sha256_esperado=informe["cabeza_onnx_hechos"]
            ["verificado"]["sha256_obtenido"])
        if not inferencia_acreditada(inferencia):
            bloqueos.append("inferencia real no correcta: "
                            f"{inferencia.get('error') or inferencia}")
    completo = bool(entorno_ok and mini_ok and cabeza_ok and whisper_ok
                    and inferencia_acreditada(inferencia) and not bloqueos)
    return {
        "schema": "mrs-r78-reparacion-preflight-2",
        "estado_final_segundo_motor": "COMPLETO" if completo else "DEGRADADO",
        "estado_entorno": entorno["estado_entorno"],
        "python_bootstrap": entorno["python_bootstrap"],
        "python_elegido": elegido.get("ruta"),
        "bloqueos_todos": bloqueos,
        "causa_raiz": (
            "bfa2961: los CMD ejecutaban 'py -3' (Python del sistema, sin "
            "numpy) en vez del venv r76 validado, y la puerta de dependencias "
            "solo exigía onnxruntime/tokenizers/numpy presentes. Ahora el "
            "bootstrap solo localiza/prueba entornos, importa el inventario "
            "completo en cada candidato, reutiliza el compatible validado "
            "(persistido y revalidado, mismo para REPARAR e INICIAR) y la "
            "inferencia corre en ese entorno."),
        "causa_raiz_sha256_ok_false": (
            "El preflight e533300 buscaba config.json/tokenizer.json "
            "genéricos bajo data\\models de Whisper y tomaba los de Whisper "
            "(2,257 y 2,203,239 bytes) como MiniLM (esperados 645 y "
            "9,081,518 bytes); además no buscaba en el privado r76 "
            "(models\\mini, models\\incremental\\real01). No era discrepancia "
            "de integridad de MiniLM ni hash esperado ausente: era error de "
            "configuración de búsqueda. Los genéricos rechazados se listan "
            "con ruta y motivo."),
        "sin_internet": True, "descargas_realizadas": False,
        "originales_sobrescritos": False, "audios_procesados": 0,
        "entorno": entorno,
        "dependencias": elegido.get("dependencias", {}),
        "dependencias_opcionales": elegido.get("opcionales", {}),
        "identidad_cabeza": informe["cabeza_onnx_hechos"].get(
            "identidad_autorizada"),
        "whisper": whisper, "destino_verificado":efectivo,"cierre_operativo":False,"localizacion": informe,
        "reparacion": reparacion, "inferencia": inferencia,
        "faltantes": faltantes,
        "siguiente_paso": ("Ejecutar INICIAR_VALIDACION_R78.cmd; usará el "
                           "mismo entorno validado para el piloto de 23."
                           if completo else
                           "No continuar con los 23 audios. Todos los "
                           "bloqueos están en 'bloqueos_todos' y en el "
                           "detalle por candidato; acción exacta: "
                           + entorno["accion_exacta"]),
    }


def main(argv=None) -> int:
    from identificacion_paquete import anunciar
    anunciar()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raiz", action="append", default=[],
                    help="Raíz adicional acotada de búsqueda (repetible)")
    ap.add_argument("--destino", default=None,
                    help="Carpeta nueva para modelos reparados verificados")
    ap.add_argument("--sin-reparar", action="store_true",
                    help="Solo diagnosticar, sin copiar/ensamblar")
    ap.add_argument("--sin-preguntar", action="store_true",
                    help="No ofrecer crear venv aislado desde ruedas locales")
    ap.add_argument("--salida", default="INFORME_REPARACION_PREFLIGHT_R78.json")
    args = ap.parse_args(argv)
    informe = diagnose(args.raiz, args.destino,
                       reparar=not args.sin_reparar,
                       ask=None if args.sin_preguntar else _ask)
    Path(args.salida).write_text(json.dumps(informe, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
    print(f"ESTADO FINAL SEGUNDO MOTOR: {informe['estado_final_segundo_motor']}")
    print(f"Python bootstrap: {informe['python_bootstrap']}")
    print(f"Entorno elegido: {informe['python_elegido']} "
          f"({informe['estado_entorno']})")
    for bloqueo in informe["bloqueos_todos"]:
        print(f"BLOQUEO: {bloqueo}")
    for falta in informe["faltantes"]:
        print(f"FALTANTE: {falta['archivo']}  esperado en {falta['ruta_esperada']}")
    print(f"Inferencia ejecutada: {informe['inferencia'].get('ejecutada')}  "
          f"correcta: {informe['inferencia'].get('ok')}")
    print(f"Informe: {args.salida}")
    print(informe["siguiente_paso"])
    return 0 if informe["estado_final_segundo_motor"] == "COMPLETO" else 3


if __name__ == "__main__":
    sys.exit(main())
