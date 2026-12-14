# Método y reproducción del piloto compacto

El commit `e50db68` fijó el protocolo, las expectativas y el ejecutor antes de las predicciones. Se excluyó Qwen 0.5B Q4_K_M en la configuración de bbf8ff7. No se utilizó su muestra de desarrollo para valorar generalización. Los checkpoints de 107 y 437 entradas no contienen coincidencias con las ocho huellas originales de PARTICIONES.json. Los siguientes casos forman una muestra nueva común a los tres candidatos.

## Referencia y límites

Se reutilizaron los textos guardados de 496 registros. Se aplicó transcription_with_saved_reviews y se agruparon los dos lotes mediante split_groups con nombre de archivo, texto normalizado y similitud de secuencias de cinco palabras. Se obtuvieron 496 grupos. La independencia solo está comprobada bajo ese agrupamiento. No hay huellas del audio ni certeza de que no existan variantes del mismo audio. La separación corresponde a estos dos lotes, no al universo de r74.

Se eligieron deliberadamente casos breves con situaciones distintas, tras lectura textual sin cotejar los dictámenes de Excel ni la salida previa del motor. Las etiquetas son hipótesis de lectura del asistente, sin arbitraje humano independiente ni comprobación acústica. No constituyen una estimación de la distribución operativa. En protocolo.json cada fila contiene alias, posición desde cero en la partición ordenada por huella de grupo, clase y posiciones de evidencia aceptables desde cero. Una huella conjunta impide cambiar inadvertidamente los doce textos o su orden. No hay reglas específicas por llamada en la inferencia.

Los ocho V corresponden a VALIDATION. Los cuatro R proceden de RESERVED_TEST, se ejecutaron al final de cada serie y no se usaron para afinar instrucciones. Se consumieron como comprobación de generalización de esta versión. Quedan 95 grupos de esa partición sin inferencia en esta comparación. Para una nueva validación ciega habrá que excluir los doce casos medidos y los grupos utilizados durante exploración. La reserva medida contiene un compromiso, dos intenciones tentativas y un seguimiento, sin terceros ni rechazos expresos.

## Qué se mide

- Se envía la conversación completa dividida por puntuación, con índices y sin serializar repetidamente el esquema, los tiempos o los datos de cuenta. Los números de línea son posiciones textuales, no hablantes. El código de salida limita la respuesta a una clase y una posición. El núcleo completo conserva sus controles y sigue separado de esta sonda.
- La categoría describe un hecho conversacional predominante. El reporte de pago no certifica su aplicación. Recibir un mensaje no acredita parentesco. Una intención tentativa no equivale a un plan aceptado. No se extraen condiciones financieras, notas, identidades, incumplimientos ni un resultado de calidad.
- La gramática, el fin de generación, los límites del índice y bind_evidence verifican la referencia literal en origen. Una cita válida puede ser irrelevante o contradecir la etiqueta. No se promueve ninguna predicción a decisión, incluso si coincide con la referencia. Los índices de referencia se emplean después de la inferencia y nunca forman parte del prompt.
- Se cuenta acierto de clase, acierto de posición y coincidencia conjunta. Los fallos y abstenciones permanecen en el denominador. La coincidencia de posición es estricta, puede omitir paráfrasis o líneas igualmente relevantes. Un anclaje correcto tampoco demuestra por sí solo los términos completos de un convenio. Los falsos compromisos son predicciones de FIRME con otra clase de referencia, no aprobaciones del motor.
- Una instancia por proceso en CPU, dos hilos, temperatura y semilla cero, ChatML, máximo de 12 tokens, sin mmap. Se reinicia el contexto entre llamadas. El tiempo incluye preparación del mensaje, generación y validación local. La carga de pesos se informa aparte. El RSS máximo de Linux incluye preparación y biblioteca. No se midieron reconocimiento, GUI, otras aplicaciones, memoria total del sistema, exportación ni rendimiento sostenido. Los tokens de distintos vocabularios no son equivalentes.

## Reproducir en Linux

Usar Python 3.12 con llama-cpp-python 0.3.16 CPU AVX2, jsonschema 4.23.0 y las dependencias del proyecto. Desde esta carpeta, descargar fuera de Git los GGUF de [modelos.json](modelos.json) mediante la ruta de Hugging Face `{repo}/resolve/{revision}/{file}`. Guardar junto a cada uno su licencia como `{file}.license`. Los dos Qwen incluyen LICENSE. Para SmolLM2 la ficha oficial declara Apache-2.0 y se usó el mismo texto Apache que para Qwen 1.5B. Los hashes se verifican antes de cargar. La [licencia de Qwen 3B](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF/blob/7dabda4d13d513e3e842b20f0d435c732f172cbe/LICENSE) limita el uso a investigación y evaluación no comercial y exige solicitar licencia para uso comercial. No se distribuyen pesos.

Con MODELOS apuntando a la carpeta local y P1 y P2 a los gzip privados de 107 y 437 entradas respectivamente, ejecutar en procesos separados. Guardar salidas de reproducciones en una carpeta nueva para conservar la evidencia original.

```bash
python -m unittest test_compacto
python compacto.py q15 4096 "$MODELOS" "$P1" "$P2"
python compacto.py smol 4096 "$MODELOS" "$P1" "$P2"
python compacto.py q3 16384 "$MODELOS" "$P1" "$P2"
python compacto.py q15 16384 "$MODELOS" "$P1" "$P2" --probe
python compacto.py q3 4096 "$MODELOS" "$P1" "$P2" --probe
python cobertura.py "$MODELOS" "$P1" "$P2"
python resumen.py
```

El resumen audita los tres archivos JSONL principales de esta carpeta. Las dos sondas V1 de distinto contexto quedan fuera del recuento. La cobertura compara solo tokenización con el mismo vocabulario Qwen 1.5B. Para el formato original reserva 256 + 2048 tokens y para la sonda 64 + 12. La diferencia incluye tanto simplificación de la tarea como reducción de redundancia.
