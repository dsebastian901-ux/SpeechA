# r75 · Entrenamiento especializado en cobranza MRS

[Continuación con anotaciones y aprendizaje incremental](incremental/README.md)

**Mantener r74 operativo.** Se entrenaron tres etapas de un clasificador local, se exportaron sus pesos y se ejecutó una integración experimental en paralelo a MRS. El modelo secuencial reconoce con más frecuencia el tipo de interlocutor que la intención. Sus falsos compromisos y la falta de evidencia fiable impiden usarlo para aprobar, rechazar o asignar fallas graves. No se modificó ninguna regla de calidad.

## Qué se entrenó

Se conservó el codificador multilingüe MiniLM-L12 de 384 dimensiones, congelado y cuantizado. Se entrenaron en CPU las proyecciones, relaciones y salidas compactas. No se volvió a ejecutar el clasificador genérico de r75 ni los generadores. Ningún paso de inferencia requiere salida de red.

1. Se ajustó un clasificador supervisado de representaciones medias durante diez épocas.
2. Desde esos pesos se ajustó durante diez épocas un clasificador temporal. Aprende sobre ventanas ordenadas de tres fragmentos, con una proyección distinta para posición previa, actual y posterior. La atención aprendida pondera el conjunto de la llamada. La supervisión de posición se aplica solo a ejemplos con cita. Se mantienen todas las ventanas, incluidos los extremos. No hay memoria explícita de acuerdos distantes.
3. Desde la segunda etapa se ejecutaron seis épocas adicionales con pérdida contrastiva supervisada. Los ejemplos de una misma clase en el minibatch son positivos y otras clases sirven de negativos. La comparación es secuencial, no aísla el efecto de las seis épocas extra. Las señales débiles también afectan a la pérdida contrastiva.

Las tareas auxiliares predicen el rol predominante del interlocutor y ocho indicadores de conversación. No identifican voces físicas ni asignan cada palabra a un actor. La segmentación por puntuación y longitud no clasifica intenciones. El sistema no ha aprendido a reconstruir importes y fechas con la fiabilidad que exigiría generar un convenio.

## Datos y separación

[Inventario](inventario.json). Los dos checkpoints privados contenían 544 entradas, 48 sin texto y 496 con texto. Se verificaron 496 identificadores externos distintos y 496 grupos mediante nombre de archivo, texto normalizado y similitud de secuencias de cinco palabras. Sin hashes del audio no se descartan variantes acústicas renombradas.

| Fuente | Uso |
|---|---|
| 311 de DEVELOPMENT | Estatus original de gestión como objetivo débil con peso 0.35 en la pérdida de clase. Sin rol, indicadores ni cita humana. |
| 225 diálogos de política | Ejemplos sintéticos únicos con peso 1, clase, rol, indicadores y posición de evidencia. Incluyen cambios de orden, negaciones, aceptación condicional, pago anterior, recepción y rechazo de mensajes, parentesco, información permitida y protegida. |
| 86 de VALIDATION | Concordancia con estatus sin verificar y fidelidad INT8. Ocho hipótesis V anteriores para comprobar selección. Ninguno en entrenamiento. |
| 99 de RESERVED_TEST | Excluidos 4 R, 12 H y 53 del lote anterior. De los 30 restantes se fijaron los primeros 16 por orden de grupo como prueba. Los otros 14 siguen sin inferencia especializada. |

Los objetivos débiles de entrenamiento comprenden 118 NO DEFINE FECHA, 100 recados, 64 convenios, 21 desconocimientos y 8 negativas. La equivalencia con una intención es aproximada. REF1/REF2 no certifican parentesco. El estatus NO DEFINE puede ocultar un pago anterior. No hay objetivo histórico específico para pago reportado, negativa a tomar recado o incertidumbre en este mapeo. Hay 181 estatus automáticos no vacíos y 496 resultados históricos de calidad. Se archivaron por separado y se excluyeron de las pérdidas. Los 165 registros de reglas manuales en metadatos tampoco son adjudicaciones humanas.

Los históricos no contienen una adjudicación humana verificable de las tareas completas. Las etiquetas de Excel carecen de verificación independiente en estos archivos. Ninguna hipótesis del asistente se marcó como humana. Los 225 diálogos se generaron con plantillas y paráfrasis, por lo que su diversidad real es menor que su número. No se cuentan como 225 conversaciones reales.

## Evaluación

El commit `698dc62` fija el entrenamiento, los hashes de pesos, la variante primaria y la muestra antes de consultar sus ejemplos. El commit `c5a509d` fija [hipótesis](hipotesis.json) y ejecutor antes de obtener predicciones. Las referencias provienen de lectura textual de fragmentos y cierres por el asistente. En llamadas largas se consultaron extractos, sin adjudicación humana ni audio. Las posiciones son alternativas aceptables, no una lista exhaustiva. Los campos no evaluables se omiten. Los 16 casos ya están consumidos para pruebas futuras.

| Etapa | Clase en 8 V previos | Clase en 16 nuevos | Clase y línea en 16 | Rol en 14 | Firmes verdaderos / falsos |
|---|---:|---:|---:|---:|---:|
| Media | 4 | 5 | Sin localización | 11 | 1 / 3 |
| Secuencia, primaria | 4 | 6 | 0 | 13 | 2 / 4 |
| Contraste | 4 | 6 | 1 | 13 | 2 / 4 |

Se prefirió la segunda etapa por aprovechar el orden sin añadir el ajuste contrastivo que empató en desarrollo. La concordancia con los registros débiles de desarrollo pasó de 53/86 a 65/86 en las dos etapas posteriores. Esa concordancia no mide verdad. Las tres exportaciones conservaron la clase de punto flotante en los 86 textos. El tamaño de la cabeza temporal pasó de 158000 a 48427 bytes mediante cuantización dinámica de cuatro multiplicaciones de matrices. El codificador se necesita aparte y está incluido en el paquete local.

La versión secuencial acertó 6/16 intenciones (37.5 %). Sus seis predicciones de compromiso incluyeron dos esperados y cuatro falsos. Tres falsos eran reportes de pago y el cuarto tenía referencia incierta. No clasificó ninguna conversación como REPORTADO. La clasificación de rol 13/14 no se debe extrapolar a todos los interlocutores. El fragmento de máxima atención se verifica como cita literal mediante offsets, pero la coincidencia conjunta de clase y línea fue nula. La atención no demuestra causalidad.

Las etiquetas parciales de negación, contradicción, divulgación, oferta, aceptación, rechazo, pago histórico y cierre cubren respectivamente 2, 0, 15, 3, 10, 2, 5 y 11 llamadas. La variante primaria señaló 1/2 divulgaciones esperadas con dos falsas alarmas y omitió los cinco antecedentes de pago. No se mide contradicción real con cero referencias. En [12 pruebas sintéticas nuevas](pares.jsonl) acertó 8 intenciones y 12 roles. Detectó contradicción en ambos órdenes del par inicial, pero se equivocó en ambos cierres. La especialización relacional sigue siendo insuficiente.

## Operación y evidencia

En 8/16 llamadas se incorporó un prefijo de rol a la cita propuesta en una copia en sombra, con compatibilidad de clase y umbrales experimentales. En las demás se conservó la referencia. Se mantuvo el contexto normativo y se retiraron los segmentos de la copia modificada para no fingir alineación. No se transfirieron etiquetas, importes, fechas, penalizaciones ni autorizaciones. No hubo diferencias en estatus, puntuación ni calidad respecto a r74. Ambas rutas acertaron 1/7 estatus con hipótesis disponible, dejaron 12 REVISAR, dos APROBADO_ETIQUETA_CORREGIDA, un APROBADO y un NO_APROBADO_MENOR_80. Emitieron un CONVENIO discrepante y ninguna FALLA_GRAVE. No existe referencia humana de gravedad que permita certificar el resultado.

Con CPU Linux, dos hilos y límite de 8 GiB, la fase semántica promedió 0.285 s, con máximo 0.784 s. El recorrido primario con referencia y sombra promedió 0.802 s y alcanzó 1.780 s. Se excluyen lectura del lote y arranque de 1.584 s. Pico RSS de 802 MiB, incluidas entradas privadas y las cabezas alternativas. Los textos se vectorizaron una sola vez, sin caché de prueba, y se reutilizaron para las tres etapas. Las dos variantes híbridas anteriores promediaron 1.784 y 2.008 s de semántica y 1430 y 1584 MiB en otras muestras. Es evidencia favorable de coste, no un ensayo pareado ni prueba de 500 audios en ocho horas. Faltan audio, E/S completa y equipos Windows.

[Resultados por llamada](prueba.jsonl) · [Resumen](resumen.json) · [Comparación de desarrollo](desarrollo.jsonl) · [Entrenamiento y huellas](heads.json) · [Reproducción y validación humana](REPRODUCIR.md)
