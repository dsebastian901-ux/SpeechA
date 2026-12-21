#!/usr/bin/env python3
"""Reparación/diagnóstico del preflight Windows r78 (doble clic).

Localiza MiniLM y la cabeza ONNX en instalaciones anteriores, explica el
sha256_ok=false (archivos genéricos de Whisper, no MiniLM), repara solo lo
recuperable copiando archivos verificados a ``modelos_reparados_r78`` sin
sobrescribir originales ni descargar nada, y prueba inferencia real.
COMPLETO solo si todo verifica y la inferencia corre. No procesa audios.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from localizar_modelos_r78 import (MINILM_ORIGEN, dependencies, inference_probe,
                                   locate, repair, sha256)


def diagnose(extra_roots=None, destino=None, reparar=True) -> dict:
    informe = locate(extra_roots)
    deps = dependencies()
    destino = Path(destino) if destino else Path.cwd() / "modelos_reparados_r78"
    reparacion = repair(informe, destino) if reparar else None

    mini_ok = all(informe["minilm"][f]["verificado"] for f in
                  ("config.json", "tokenizer.json")) and (
        informe["minilm"]["model_quint8_avx2.onnx"]["verificado"]
        or (destino / "mini" / "model_quint8_avx2.onnx").is_file())
    cabeza_ok = informe["cabeza_onnx_hechos"]["verificado"] is not None

    inferencia = {"ejecutada": False, "ok": False,
                  "motivo": "faltan componentes verificados"}
    if mini_ok and cabeza_ok:
        inferencia = inference_probe(destino / "mini",
                                     destino / "incremental" / "real01")
    faltantes = []
    for fname in ("config.json", "tokenizer.json", "model_quint8_avx2.onnx"):
        entry = informe["minilm"][fname]
        reparado = (destino / "mini" / fname).is_file()
        if not entry["verificado"] and not reparado:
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
    completo = bool(mini_ok and cabeza_ok and inferencia.get("ok")
                    and not [d for d, v in deps.items()
                             if d in ("onnxruntime", "tokenizers", "numpy")
                             and not v["presente"]])
    return {
        "schema": "mrs-r78-reparacion-preflight-1",
        "estado_final_segundo_motor": "COMPLETO" if completo else "DEGRADADO",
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
        "dependencias": deps, "localizacion": informe,
        "reparacion": reparacion, "inferencia": inferencia,
        "faltantes": faltantes,
        "siguiente_paso": ("Ejecutar INICIAR_VALIDACION_R78.cmd; el preflight "
                           "debe dar COMPLETO antes del piloto de 23."
                           if completo else
                           "No continuar con los 23 audios. Resolver los "
                           "faltantes según 'accion' y reejecutar "
                           "REPARAR_PREFLIGHT_R78.cmd."),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raiz", action="append", default=[],
                    help="Raíz adicional acotada de búsqueda (repetible)")
    ap.add_argument("--destino", default=None,
                    help="Carpeta nueva para modelos reparados verificados")
    ap.add_argument("--sin-reparar", action="store_true",
                    help="Solo diagnosticar, sin copiar/ensamblar")
    ap.add_argument("--salida", default="INFORME_REPARACION_PREFLIGHT_R78.json")
    args = ap.parse_args(argv)
    informe = diagnose(args.raiz, args.destino, reparar=not args.sin_reparar)
    Path(args.salida).write_text(json.dumps(informe, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
    print(f"ESTADO FINAL SEGUNDO MOTOR: {informe['estado_final_segundo_motor']}")
    print(informe["causa_raiz_sha256_ok_false"])
    for falta in informe["faltantes"]:
        print(f"FALTANTE: {falta['archivo']}  esperado en {falta['ruta_esperada']}")
    print(f"Inferencia: {informe['inferencia']}")
    print(f"Informe: {args.salida}")
    print(informe["siguiente_paso"])
    return 0 if informe["estado_final_segundo_motor"] == "COMPLETO" else 3


if __name__ == "__main__":
    sys.exit(main())
