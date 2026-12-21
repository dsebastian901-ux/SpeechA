# Validación portable r78

Un solo inicio: doble clic en `INICIAR_VALIDACION_R78.cmd`. No es instalador
y no modifica la instalación actual; trabaja en su carpeta.

1. Indica audios, carpeta o ZIP (prioriza los 23 históricos con exceso de
   REVISAR si están disponibles; piloto único de 23, no 20+23).
2. Excel opcional y modalidad A (con Excel), B (sin Excel), C (manual) o
   ABC sobre el mismo conjunto.
3. Genera `evidencia_r78/EVIDENCIA_VALIDACION_R78.json` anonimizada con
   dependencias, modelos detectados, tiempos y recursos. Si se interrumpe,
   reejecutar reanuda desde `checkpoint_validacion.json`.
4. Comparte solo la evidencia anonimizada; nunca audios, notas ni datos de
   clientes.

Autoprueba sin modelos: `py -3 validar_r78.py --autoprueba`.
Objetivo 62.5 audios/hora (500 en 8 h) no se declara alcanzado sin medición
real en Windows 11 Ultra 7/32 GB.

## Preparación (antes del piloto)

- Espacio requerido: el paquete ocupa menos de 1 MB; deja al menos 2 GB
  libres para evidencia, checkpoints y extracción temporal de ZIP (los
  modelos Whisper/MiniLM/ONNX ya existentes no se copian ni descargan).
- Tiempo estimado de preparación: 2 a 5 minutos (extraer, doble clic y
  preflight), distinto del tiempo de procesamiento de los audios.
- Al iniciar, el preflight verifica dependencias con pines, Whisper
  small/medium, MiniLM y la cabeza ONNX con SHA-256. Si falta algo, lo lista
  y se detiene antes de procesar audios; continuar exige aceptar el estado
  DEGRADADO explícito. Sin pesos ONNX el segundo motor no interpreta.
- Si el preflight da DEGRADADO, doble clic en `REPARAR_PREFLIGHT_R78.cmd`
  antes que nada: localiza MiniLM/cabeza en instalaciones anteriores
  (privado r76 `models\mini` y `models\incremental\real01`, Descargas,
  Documentos, Escritorio, `C:\MRS_Desarrollo\SpeechA`, respaldos ZIP solo
  listados), explica rechazos (los `config.json`/`tokenizer.json` de
  Whisper no son MiniLM), copia/ensambla solo archivos con SHA verificado a
  `modelos_reparados_r78` sin sobrescribir originales ni descargar, prueba
  inferencia real y deja `INFORME_REPARACION_PREFLIGHT_R78.json`. No
  continuar con los 23 audios hasta estado COMPLETO con inferencia.
- Detalle de modelos, metodología y piloto de 23:
  `validacion/r78-segunda-etapa/PREPARACION_PILOTO.md`.
