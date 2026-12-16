# MRS Speech Analytics r76 — entrenamiento local en Windows

Rama `muse/r76-continuidad-speech`, creada desde
`codex/r75-inteligencia-conversacional` (`073f830c`). Respaldo intacto:
`codex/r74-estabilizacion-integral` (`69b68d84`). No se modifican reglas
operativas ni ponderaciones MRS.

## Qué hace esta entrega

`ENTRENAR_R76.cmd` (raíz del repositorio) ejecuta `lanzador.py`, que orquesta
las piezas ya existentes en r75 sin crear una arquitectura nueva:

1. Localiza o restaura el directorio privado fuera de Git y verifica conteos:
   DEVELOPMENT 2,149, VALIDATION 737, RESERVED_TEST 657; anotaciones asistidas
   3,475 fragmentos en 1,541 conversaciones, `RULE_ASSISTED_TEXT`,
   `human_verified=false`. Si los conteos difieren, se detiene: no reconstruye
   corpus ni usa datos sintéticos como sustituto.
2. Localiza MiniLM ya descargado por Daniela (`config.json`, `tokenizer.json`,
   `model_quint8_avx2.onnx` o sus cinco partes `.part000`–`.part004`) y lo
   verifica e importa con `minilm_manual/verificar_importar.py
   --compatibilidad` (tamaño, SHA-256 e inferencia ONNX CPU 384). **No descarga
   MiniLM.**
3. Ejecuta por fases el entrenador existente
   `reconstruccion_entrenar.py`: `backbone`, `seeds` y `real` (real01), con el
   respaldo privado síncrono que ese entrenador ya genera tras cada fase en
   `mrs-r75-respaldos/` junto al directorio privado. Las fases completadas se
   omiten al reanudar; una fase parcial se aparta con sufijo `-parcial-…`,
   nunca se borra.
4. Comprueba restauración e inferencia con `restaurar_reconstruccion.py`
   (`probe` + `verify`): estados incrementales, optimizadores y salidas ONNX.
5. Si existen rondas selladas en `<privado>/evaluation/<ronda>/`
   (`inputs.jsonl`, `references.jsonl`, `references.sha256`), evalúa control
   r74 y candidato real01 con `evaluar_reconstruccion.py` y resume conteos,
   convenios/compromisos, privacidad, tiempo y memoria en el informe privado.
   Si no hay rondas selladas, lo declara y no inventa referencias.
6. Genera un respaldo privado final `MRS_R76_Final_<fecha>.zip` fuera del
   repositorio y un `informe_r76.json` privado con conteos, fases, huellas y
   limitaciones.

La integración funcional r75 ya existente (interlocutores, intenciones,
memoria conversacional y financiera, convenios/parcialidades,
recados/negativas, privacidad, dictaminación y notas contra conversación) se
conserva tal cual; esta entrega no repite esos desarrollos ni los promueve a
producción. El candidato sigue siendo asistido hasta contrastarlo con
referencias independientes adjudicadas.

## Qué debe ejecutar Daniela en Windows

1. Actualizar el repositorio a la rama `muse/r76-continuidad-speech` y cerrar
   el programa MRS.
2. Tener fuera del repositorio, en una ruta corta, el directorio privado
   restaurado (con `corpus/` y `annotations/`) y la carpeta MiniLM descargada.
   Si solo tiene el ZIP privado, restaurarlo primero:

   ```bat
   python validacion\r76-continuidad-speech\lanzador.py --respaldo "C:\ruta\MRS_R75_Continuidad_XX.zip" --destino-restauracion "C:\MRS_privado" --minilm "C:\ruta\MiniLM" --solo-verificar
   ```

3. Ejecutar, con doble clic o desde CMD:

   ```bat
   ENTRENAR_R76.cmd "C:\MRS_privado" "C:\ruta\MiniLM"
   ```

   También puede arrastrar sobre `ENTRENAR_R76.cmd`, en ese orden, la carpeta
   privada y la carpeta MiniLM. Sin argumentos busca nombres conocidos en
   Descargas/Documentos/Escritorio.
4. Si faltan dependencias Python (`numpy`, `onnxruntime`, `tokenizers`,
   `torch`, `onnx`), el CMD pregunta antes de instalar solo las versiones
   fijadas en `requirements-hybrid.txt` y `requirements-train.txt`.
5. Al terminar, conservar en privado `informe_r76.json`, la carpeta
   `mrs-r75-respaldos/` y `MRS_R76_Final_<fecha>.zip`. **No subir a GitHub**
   corpus, transcripciones, audios, notas, pesos ni respaldos.

## Validación y límites (sin declarar mejoras)

- Las referencias r75 disponibles son lecturas asistidas provisionales,
  `human_verified=false`, con inspección histórica desconocida; no acreditan
  independencia ni precisión poblacional. La comparación pareada contra r74
  solo es válida con referencias selladas antes de inferir y, para afirmar
  mejora, con adjudicación humana independiente.
- Métricas a reportar por ronda: precisión, sensibilidad, convenios omitidos,
  compromisos falsos, fallas graves, REVISAR, velocidad y memoria. Cero
  compromisos falsos omitiendo todos los convenios no es mejora.
- El objetivo de 500 audios en 8 horas (57.6 s/audio incluyendo ASR) **no**
  queda verificado por el entrenamiento textual; requiere medición desde
  audio con Whisper local en el equipo objetivo.
- Los pesos reconstruidos no son idénticos a los originales perdidos y el
  candidato no se selecciona automáticamente.

## Pruebas del lanzador

```bat
cd validacion\r76-continuidad-speech
python -m unittest test_lanzador -v
```

Las pruebas usan fixtures temporales de conteo/procedencia; no son corpus, no
entrenan y no evidencian comprensión semántica.
