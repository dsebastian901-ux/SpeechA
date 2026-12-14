# r75 · Continuidad experimental v3

**Estado del 14 de diciembre de 2026.** Solo para revisión y aprendizaje. No hay consumidores de esta selección en el motor de calidad. Se mantiene la proyección secuencial y MiniLM, ambos con inferencia ONNX INT8. El nuevo estado conserva los 114 registros sintéticos de v2 y añade [40 diálogos](dialogos.jsonl) sin reentrenar el codificador. Cada diálogo anota la última respuesta. Se contrastan negociación, revocación, dos interlocutores, cambio de importe, recibo y condiciones de nómina. La transferencia no identifica acústicamente a quien habla. Las primeras intervenciones no tienen etiquetas humanas.

## Referencias y cobertura

La [matriz](cobertura.csv) y el [catálogo](criterios.json) conservan texto inicial, línea, familia, relaciones y aclaraciones en orden. La tabla de cambios en criterios.py documenta el alcance de la interpretación de 50 entradas. En las otras 110 se conserva la referencia original sin sustitución identificada. La vigencia es documental y queda sujeta a las aclaraciones de operación y cumplimiento. El catálogo no es una tabla ejecutable de sanciones.

- 65 y 117 se leen con la corrección r66. Un acuerdo firme fuera de plazo no prueba negativa. La categoría de calidad anterior quedó sustituida.
- 66 y 119 distinguen la condición de nómina de la decisión normativa cuando existen importe y fecha exactos. El campo semántico conserva la condición.
- 76 y 148 remiten a r65 para quejas previas. 41, 42, 75, 131 y 134 distinguen al tercero que desconoce al titular de quien ejerce derechos propios tras r72.
- 74, 133 y 151 mantienen las reservas de privacidad. Las discrepancias materiales de escucha siguen sujetas a resolución independiente.

De 160 referencias, **47 tienen cobertura parcial** por cita directa en el corpus. **80 carecen de ejemplo directo** y **33 quedan asignadas a controles externos** de audio, seguridad, clasificación, metadatos o matriz. Los conteos son vínculos temáticos. Por ejemplo, una mención de importe no prueba todos los supuestos de divulgación del criterio 133. No se acredita dominio completo de ningún criterio. Cero referencias humanas ingresaron en v3. Las recomendaciones, el historial automático y el Excel no se convierten en confirmaciones. Las 14 llamadas inéditas siguen reservadas.

## Pruebas y límites

[Retención por campo](retencion.json) compara los mismos textos con v2 y v3 cuantizados. En las 20 sondas sintéticas de desarrollo la acción pasó de 16 a 18 aciertos, conservando cada acierto previo. En las 114 semillas se conservaron los siete campos de los 114 hechos. En los 40 diálogos nuevos la coincidencia completa pasó de 9 a 40, medida sobre entrenamiento. Dos controles adicionales con condición lejana y respuesta idéntica fallaron en ambas versiones. La ventana local no resuelve vínculos distantes. Queda pendiente validación independiente con conversaciones adjudicadas. Ninguna métrica autoriza el despliegue.

[Medición pareada](tiempos.json) con orden alternado y sin caché de vectores sobre las 20 llamadas seleccionadas. Medianas de 0,358 y 0,353 s por conversación. En procesos separados, [v2](referencia_v2.json) y [v3](rendimiento_v3.json) promediaron 0,363 y 0,489 s, con picos de 545,6 y 545,9 MiB. Hay variabilidad de CPU. No se acredita aceleración ni rendimiento del audio completo.

## Administración y revisión

En una compilación actualizada se genera el acceso VALIDAR_HECHOS_EXPERIMENTAL mediante el registro administrativo de Speech Analytics. El comando equivalente es `MRS-Speech-Analytics.exe --mrs-admin-tool review_semantic_facts`. Se exige el permiso local de revisiones. Elegir cola-audio.jsonl. Se genera un HTML privado junto a la cola y se abre en el navegador. Con --queue y --output se puede generar sin abrir. La plantilla y las guías proceden de recursos incluidos explícitamente en MRS.spec. No se empaquetan transcripciones. La copia HTML exportada es autónoma, sin autenticación adicional. Restringir archivos y descargas al personal autorizado.

La misma cola inicial contiene 37 decisiones y 20 conversaciones. Se vinculó cada transcripción normalizada a un nombre único en los dos checkpoints. No había grabaciones. Seleccionar los originales locales en el reproductor. El nombre debe coincidir exactamente y ser único. Verificar la conversación antes de confiar en el audio. No se infieren tiempos ni se certifica identidad por nombre de archivo. Si la evidencia no basta, marcar pendiente. Para otra cola usar `python vincular.py cola.jsonl cola-audio.jsonl lote1.json.gz lote2.json.gz` cuando existan los checkpoints correspondientes. El exportador de revisión conserva el formato mrs-facts-1.

## Ciclo reproducible

Extraer ambos paquetes en una misma raíz protegida, fuera del repositorio. Python 3.12 y dependencias indicadas en README. La versión seleccionada del paquete es v3. Para incorporar una auditoría nueva exportada por un revisor autorizado, desde esa raíz en Linux ejecutar

```bash
umask 077
B="$PWD"
P="$B/privado"
S="$P/modelos"
cd validacion/r75-inteligencia-conversacional-20261213/especializado/incremental
python ciclo.py "$B" "$P" "$P/auditoria-privada-mrs.json" v4
python control.py select "$B" "$S" v4
python priorizar.py "$P" "$B" "$S" "$P/cola-siguiente"
```

ciclo.py crea una candidatura separada con huella de auditoría, padre, registro, estado, pesos y control.json. Revisar el informe antes de seleccionar. Para comparar, restaurar o inferir en el entorno experimental se puede ejecutar

```bash
python control.py compare "$B" "$S" v2 v3
python control.py restore "$B" "$S" v2
python control.py restore "$B" "$S" v3
python inferir.py "$B" "$S" "$P/entrada.txt" "$P/salida-nueva.json"
```

La selección recalcula retención y rechaza cualquier pérdida de campo previamente acertado según las referencias disponibles, incluidas auditorías acumuladas en su versión corregida. Una corrección del mismo fragmento reemplaza el aporte anterior. Las versiones se escriben en carpetas nuevas. El historial local se reemplaza atómicamente y verifica huellas al restaurar. Ejecutar un solo escritor. Conservar copias protegidas, pues las huellas no sustituyen firmas ni respaldos. El historial de selección no controla producción. El identificador de revisor es declarado. Exigir procedencia controlada del JSON. [Restauración ejecutada](restauracion.json).

## Verificación

En el repositorio, con las variables anteriores, se ejecutaron 13 pruebas de contrato e integración y 17 administrativas. El ciclo de prueba utiliza datos ficticios y un directorio temporal. No repetir el entrenamiento distribuido. Para reproducir las pruebas

```bash
MRS_TEST_ROOT="$B" MRS_V3="$S/v3" python -m unittest test_incremental test_continuo
python test_pagina.py
# Desde el directorio de la aplicación
python -m pytest -q tests/test_r72_candidate_entry.py tests/test_r75_admin_review.py
```

Se comprobó el reproductor con un WAV ficticio, cambio de llamada, exportación y reanudación. Chromium administrado bloqueó la navegación file URL. Se cargó el contenido en memoria y se comprobó el acceso a las 37 citas. No se probó un ejecutable Windows, un instalador ni la reproducción de audios originales.
