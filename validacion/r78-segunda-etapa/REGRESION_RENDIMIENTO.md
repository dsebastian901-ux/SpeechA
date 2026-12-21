# Segunda etapa r78 — regresión y rendimiento

## Regresión completa (corrida local Muse, 2026-12-21)
Comando: `python validacion/r78-pipeline/regresion.py --root <repo> --output <privado> --workers 4`
(4 shards pytest con JUnit XML; únicos, sin sumar solapados).

- Archivos: 171 (168 heredados + ablación + portable + 1 nuevo de modalidades ya en e34b3d4).
- **4,283 pruebas únicas: 4,249 aprobadas, 3 fallidas, 0 errores, 31 omitidas**, 989 s.
- Las 3 fallidas se corrigieron y re-ejecutaron dirigidas, aprobadas:
  1. `test_batch_runtime_refresh` — defecto real: `find_checkpoint` comparaba
     modalidad `A/B` del payload contra `CON_EXCEL/SIN_EXCEL` del sello;
     corregido el mapeo en `batch_service.py`.
  2-3. `test_audio_pipeline` y `test_context_audio_recovery` — entorno local
     con `av` 19.1.0 en vez del pin autorizado 15.1.0 (`metadata_errors`);
     con el pin, aprobadas. No es defecto del producto; el paquete portable
     debe verificar el pin.
- No se repitió la corrida completa tras las correcciones; no se declara
  4,283/4,283. Heredada Codex: 4,248 (4,218/30 omitidas).

## Las omitidas (31 en esta corrida; 30 heredadas)
Extraídas de los JUnit XML con motivo: pantalla Tk real (15), CMD/Python
Windows (8), compilador Inno nativo (2), llama.cpp/llama_cpp opcional (2),
ChangeTime Windows (1), `onnx` ausente en este venv (1), display reportes (3
incluidas en Tk). Relevancia producción: las de Windows/Tk/Inno solo se
cierran en Windows 11 real; `onnx` debe estar en el entorno productivo del
especialista. Ninguna se cuenta como aprobada.

## Rendimiento objetivo 62.5 audios/hora (500/8 h)
No alcanzado ni declarado: falta medición Windows 11 Ultra 7/32 GB.
Verificable en código: reutilización de modelos, segunda escucha por
fragmentos, caché de transcripción separada, checkpoints atómicos,
conversacional ≈2 ms/caso en ablación sintética (~0.9 % sobre normativo).
Pendiente medir: concurrencia productiva (Whisper serializado por lock),
minutos de audio/minuto de ejecución con duraciones reales, RAM/CPU pico.
Backend Intel (OpenVINO) queda como alternativa aislada documentada: sin
dependencias nuevas ni cambio de modelos autorizados hasta demostrar
compatibilidad y equivalencia de resultados en el equipo objetivo.
