# Evaluación integral de la reserva r75

**Dictamen técnico del 14 de diciembre de 2026. Mantener r74.** La memoria experimental registra cambios con citas recuperables, pero el sistema completo pierde coincidencias de rol, negociación y dictaminación. No se recomienda automatizar cierres con r75. El conjunto T17–T30 ya se utilizó en evaluación final. No reutilizarlo como conjunto inédito.

## Diseño y límites

- [Congelación](congelado.json) en 2e087b5 del código, modelo seleccionado v3, codificador, 14 huellas de texto y ambos checkpoints. Se contrastaron los 139 archivos del manifiesto r74 con normalización de finales de línea. La candidatura de cobertura permaneció fuera de la prueba.
- [Protocolo](protocolo_integral.md) y [lectura previa](lectura.json) fijada en 19218be antes de inferir. Las referencias son hipótesis de lectura del asistente sobre pasajes de las transcripciones, con inspección focalizada en las largas. Son independientes de las salidas, sin adjudicación humana ni escucha. La posición de la cita es un índice base cero de units. En T24 se omitieron identidad y estatus. En T26 se omitieron intención, cierre y estatus por la incertidumbre entre ofertas y aceptación. En T27 se identificó pago previo y quedó abierto el estatus. T17 y T22 se interpretaron como acuerdos firmes por aceptación contextual y confirmación posterior. En T22 subsiste incertidumbre sobre la distribución final.
- Misma entrada operativa y transcripción por pareja. Sin estatus Excel, clasificación guardada ni notas en el análisis. En r74 se extrajo el rol principal desde contacto y estatus y la intención desde estatus y hechos financieros. En r75 se usó la salida independiente de memoria. Las métricas no comparan diarización ni un calendario de cuotas exacto. SIN_PLAN agrupa clases no financieras, incluida incertidumbre. Esto puede favorecer abstenciones en la métrica de cierre.
- Se usaron 922 segmentos de ASR guardados. No había grabaciones originales ni notas de gestión identificables en los campos consultados. No se pudo comprobar exactitud acústica, identidad de voces ni calidad real de notas. El validador posterior solo localiza citas únicas y contrasta estatus literales con planes enlazados. No certifica veracidad de texto libre. El adaptador Whisper local quedó integrado sin una ejecución de audio nuevo en esta prueba.

## Resultados

[Comparativo por llamada](comparativo_integral.csv) · [Mediciones por proceso y predicciones](resultado_integral.json) · [Verificación posterior](integridad.json)

| Coincidencia o medición | r74 | r75 |
|---|---:|---:|
| Interlocutor principal | 7/13 | 4/13 |
| Intención principal | 4/13 | 4/13 |
| Cierre de negociación por categoría | 8/13 | 6/13 |
| Estatus independiente | 4/11 | 1/11 |
| Compromisos detectados de los dos de referencia | 0/2 | 0/2 |
| Falsos compromisos en 11 negativos | 0 | 0 |
| FALLA_GRAVE emitida | 0 | 0 |
| Llamadas con alguna cita coincidente | 1/14 | 13/14 |
| Citas seleccionadas coincidentes | 1/8 | 29/285 |
| Tiempo de análisis total con carga | 5,329 s | 13,897 s |
| Mediana por llamada | 0,295 s | 0,641 s |
| Pico RSS del proceso | 453,1 MiB | 762,2 MiB |

No hubo predicciones firmes en el conjunto puntuable. La precisión positiva queda indefinida. Las dos omisiones impiden interpretar el cero de falsos positivos como seguridad. Ambos recorridos dieron nueve REVISAR, tres APROBADO, una FALLA_MINIMA y un NO_APROBADO_MENOR_80. Usan el mismo motor normativo y ninguna alerta adicional del plan tipado se activó. La identidad de las 14 clasificaciones no verifica la corrección de las sanciones. El estatus de gestión coincidió entre recorridos solo en cuatro llamadas, incluidos vacíos.

La referencia marca 98 fragmentos. Se localizó el 29,6 % con r75 frente al 1,0 % con r74, con una proporción de selecciones acertadas de 10,2 % y 12,5 % respectivamente. r74 aporta hechos con anclaje normalizado exacto y r75 una selección más amplia de eventos. No comparar esas cifras como si ambos selectores emitieran la misma cantidad y tipo de evidencia. Se comprobaron 944 citas literales de r75 sin diferencias de origen. La literalidad no valida la interpretación.

Los dos procesos se midieron separados en CPU Linux. Los tiempos excluyen apertura de checkpoints, preparación de la muestra, exportación y nueva transcripción. RSS incluye el máximo del proceso durante preparación. No extrapolar estos tiempos a un lote completo de audio.

## Memoria durante la interpretación

El flujo usa las representaciones de MiniLM una vez por llamada. Ante una respuesta potencial recupera el plan previo vigente y vuelve a ejecutar la cabeza secuencial INT8 con los vectores del antecedente y la respuesta. Bloquea la aceptación por canal, pregunta, condición o falta de evidencia de aceptación. Conserva hipótesis inicial, alternativa contextual, evento final, vínculos y cita. Las condiciones viajan con el plan. Las transferencias, asuntos de comprobante y cambios de interlocutor limitan la reutilización. Una interpretación contextual es una hipótesis, sin autoridad sobre calidad.

La relectura se activó cuatro veces en dos llamadas, T22 y T28. Dos propuestas de acción cambiaron respecto al primer pase. Ninguna produjo una aceptación nueva. Hubo 44 actualizaciones enlazadas con tres transiciones de estado. T22 pasó de propuesta a condición entre los índices 14 y 18. T18 y T29 pasaron de condición a rechazo en secuencias intermedias. No se consideran correcciones verificadas. El sistema propuso siete recados y solo tres coincidieron con la lectura. En particular, un recado mal atribuido puede desplazar una negociación. La prueba de integración con eventos controlados conserva tanto una aceptación contextual como su revocación posterior. No se ajustó el modelo ni el flujo con los resultados de la reserva.

## Ejecución local

Desde la raíz del paquete o repositorio usar Python 3.12 y un entorno local con numpy 2.5.5, tokenizers 0.23.3, onnxruntime 1.32.0, openpyxl 3.1.5 y jsonschema 4.26.0. El paquete incluye mini y v3. Para audio nuevo se requiere además faster-whisper y la carpeta completa del modelo Whisper local autorizado. No se descarga desde el flujo.

```bash
umask 077
B="$PWD"
cd validacion/r75-inteligencia-conversacional-20261213/especializado/incremental
python integral.py "$B" "$B/v3" "$B/entrada.json" "$B/salida.json"
python integral.py "$B" "$B/v3" "$B/llamada.wav" "$B/salida-audio.json" --whisper "$B/whisper" --context "$B/contexto.json" --note "$B/nota.txt"
python -m unittest test_integral test_memoria
```

Entrada JSON es el objeto result de una llamada MRS con texto, segmentos y duracion_segundos. El contexto opcional es el objeto relation y la nota es texto UTF-8. Los destinos deben ser nuevos y privados. Las trazas contienen citas sensibles. No subirlas al repositorio.

Para auditar la ejecución existente con acceso al directorio privado que contiene las particiones y final/r74 y final/r75, ejecutar `python comprobacion/verificar.py "$P" "$B" "$B/v3" "$LOTE1" "$LOTE2"`. Los dos últimos argumentos son los checkpoints originales comprimidos. El verificador coteja fuentes, pesos, huellas, enlaces, índices y agregados sin inferir ni entrenar. El ejecutor evaluar_integral.py exige destinos nuevos para conservar los resultados originales. Git solo contiene métricas, índices y referencias anonimizadas.
