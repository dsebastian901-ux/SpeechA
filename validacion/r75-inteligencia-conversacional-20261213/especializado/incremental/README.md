# r75 · Revisión de hechos y entrenamiento incremental

[Cobertura de los 160 criterios y memoria de acontecimientos](COBERTURA_MRS.md)

[Versión v3, cobertura, revisión administrativa y restauración](CONTINUIDAD.md)

**Uso experimental en paralelo.** Se conserva el modelo anterior y se reutilizan MiniLM INT8 y las proyecciones secuenciales congeladas de r75. Una salida adicional aprende por fragmento con el contexto anterior y posterior. El agregado de llamada original sigue intacto. Esta salida no dicta resultados, aprueba llamadas ni aplica penalizaciones.

## Evidencia disponible

[Índice de conocimiento](fuentes.json) generado por conocimiento.py sobre dc66e63. Registra 789 fuentes del repositorio y localiza los 160 criterios numerados. Las etiquetas temáticas facilitan consultas. Las guías resumen distinciones operativas para revisar ejemplos. La indexación no garantiza que cada corrección esté cubierta por un ejemplo ni resuelve por sí sola conflictos entre revisiones. El índice no entra al clasificador. Las etiquetas Excel, las dictaminaciones del gestor y las salidas automáticas quedan fuera de la proyección de entrenamiento. Los pesos congelados conservan la influencia de supervisión débil anterior.

[Semillas](semillas.jsonl) contiene 114 ejemplos sintéticos con evidencia, actor, intención, acción, tiempo, condición, aceptación y negación. La primera versión añadió 102 y la segunda 12 contrastes de contexto. [Prueba sintética](prueba.jsonl) sobre 20 textos diferentes de las semillas, con patrones relacionados, mide aciertos de acción de 13 a 16. En cuatro respuestas «Claro que sí» con preguntas diferentes pasó de 1 a 4 aciertos. Ambas versiones produjeron 17 combinaciones formalmente coherentes. En v2 INT8 coincide con FP en 19 acciones y en los siete campos de 18 ejemplos. Estos controles de desarrollo no estiman precisión real.

[Selección](seleccion.json) y [calidad](calidad.json) sobre 311 llamadas de entrenamiento y 16 089 fragmentos. De 1 213 hipótesis con citas exactas, 745 pasan controles formales y 468 fallan. Una cita literal puede atribuirse al actor equivocado. **Cero hechos humanos verificados disponibles**. Las hipótesis tienen prohibido el ingreso directo. Se mantienen fuera de la selección las demás particiones, incluidas las 14 conversaciones inéditas. La generalización sigue sin medirse.

El primer lote pide 37 decisiones en 20 llamadas, con 5 de pagos, 4 de negociación, 4 de contacto, 4 de privacidad y 3 de interlocutores. Combina incertidumbre de actor y acción, incompatibilidades, similitud con ejemplos, cambios temporales, impacto y diversidad. Es una muestra dirigida, insuficiente para estimar prevalencia. Una llamada con algún hecho incorporado sale de la siguiente cola. Conservar el avance para completar decisiones pendientes.

[Rendimiento local](rendimiento.json) en esas 20 llamadas, CPU Linux sin caché de vectores, 1 608 fragmentos, 2,19 s de carga, 7,814 s de inferencia y 546 MiB de pico. El tiempo de selección con caché se informa aparte. No incluye audio, ASR ni dictamen.

## Operación privada

Descomprimir ambos paquetes en un directorio local protegido. Abrir privado/Auditoria-MRS.html sin conexión, registrar el identificador de revisor y comprobar atribución, cronología y cita. Confirmar, corregir o añadir hechos. Dejar pendiente de audio si falta evidencia. Exportar el JSON a privado y volver a importarlo para reanudar. La identidad es declarada, sin firma digital. Restringir la entrada a auditorías de procedencia controlada. Conservar fuera de Git el HTML poblado, textos, avances, vectores y versiones derivadas.

Desde la raíz descomprimida en Linux con Python 3.12, numpy, tokenizers, onnxruntime, onnx y torch CPU instalados, ejecutar lo siguiente. La última pareja de comandos requiere una auditoría con cambios válidos.

```bash
umask 077
B="$PWD"
P="$B/privado"
cd validacion/r75-inteligencia-conversacional-20261213/especializado/incremental
python calidad.py "$P" "$P"
MRS_TEST_ROOT="$B" python -m unittest -v test_incremental
python actualizar.py "$B" "$B/secuencia.onnx" "$P/v3" --previous "$B/v2" --private "$P" --review "$P/auditoria-privada-mrs.json" --cache "$P/vectors"
python priorizar.py "$P" "$B" "$P/v3" "$P/otra-cola"
```

La siguiente interfaz queda en otra-cola/revision.html. Para más ciclos usar la última versión como --previous y un destino nuevo. La regresión regularizada acumula matrices suficientes, pondera cada auditoría por cuatro y cada semilla por uno. Es una elección experimental. Una corrección del mismo grupo y fragmento sustituye su contribución. Mover la cita a otro fragmento crea otra clave. Revisar ese cambio antes de importar. Las repeticiones no suman peso. Se verifican partición, huella, cita y compatibilidad de campos. Se excluyen pendientes y omitidos. Cada versión genera ONNX INT8 y un registro separado. No se despliega automáticamente.

Para incorporar llamadas nuevas, altas.py requiere el registro privado completo original con sus cuatro particiones para detectar duplicados y separar grupos. Ese registro completo se excluye del paquete. Ejecutar `python altas.py "$P" nuevas.jsonl` en ese entorno con call_id y text por fila. Usar un registro acumulado en una copia nueva para ampliar altas anteriores.

## Comprobaciones

Nueve pruebas unitarias y de integración, incluida una actualización temporal con auditor ficticio, repetición y sustitución. La prueba de navegador usa Playwright y Chromium. Para reproducir las mediciones con las versiones incluidas, sin reentrenar, ejecutar desde el mismo directorio y con las variables anteriores.

```bash
python test_pagina.py
python prueba.py "$B" "$B"
python rendimiento.py "$B" "$B/v2" "$P" "$P/cola.jsonl"
python inferir.py "$B" "$B/v2" "$P/entrada.txt" "$P/nueva-salida.json"
```

El último comando requiere un texto UTF-8 propio y una ruta de salida nueva. Devuelve hipótesis por orden de aparición. Los márgenes no son probabilidades calibradas. Antes de considerar uso operativo se requieren auditorías independientes con especial atención a falsos compromisos, atribución y divulgación.
