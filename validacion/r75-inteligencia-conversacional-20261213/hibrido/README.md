# r75 · Evaluación híbrida local con evidencia

**Decisión: mantener r74 en producción.** El flujo experimental funciona con modelos reales en CPU y procesa texto mucho más rápido que los generadores probados. No acredita una mejora de dictaminación. Las dos configuraciones perdieron compromisos reales de la referencia textual y confundieron intenciones con recados. La salida semántica queda disponible para investigación, sin autoridad de clasificación. El ejecutor no incluye un generador.

## Implementación

El codificador MiniLM o XLM-R obtiene vectores de los fragmentos completos de la llamada. Se calculan similitudes con descripciones de intenciones, interlocutores, transferencias y divulgación. Para cada una de 16 categorías se conservan las dos posiciones más cercanas. mDeBERTa evalúa dos formulaciones por posición, con contexto previo en respuestas breves. Se exige similitud de 0.48, implicación de 0.68 y contradicción máxima de 0.18. Son umbrales experimentales sin calibración humana. La puntuación de contradicción es relativa a una hipótesis y no equivale al número de contradicciones de una llamada.

El texto se divide por puntuación y longitud. La expresión regular solo separa oraciones. El clasificador aprende sus representaciones de los pesos preentrenados. La salida conserva la numeración compacta previa, citas reconstruidas de la fuente, offsets y límites temporales disponibles. Las posiciones no equivalen a turnos acústicos. El contrato r75 valida la procedencia y ordena hechos. Se registran cambios, negación de pago, conflicto con un pago reportado, respuesta afirmativa o negativa, aceptación, rechazo, identidad, transferencia y posible exposición de un importe a tercero. No se asignan voces por alternancia. La coexistencia de tercero e importe solo dispara revisión. No confirma divulgación del gestor ni cubre todas las modalidades de PEN003.

La resolución conserva el último evento relevante por área y marca los conflictos. Una afirmación breve aislada no arma un convenio. Se evita llenar un plan financiero con importes, fechas o plazos inferidos. La etiqueta FIRME de este experimento es una hipótesis y nunca habilita una aprobación. El flujo usa MRSCompliance.evaluate_shadow y el motor normativo intacto sobre la vista de atribuciones contextuales. No inyecta la etiqueta semántica como estatus de Excel, no suma puntos ni sustituye las decisiones de r74. El motor MRS sigue evaluando las reglas financieras. No se ha resuelto la vinculación fiable de términos repartidos entre varios interlocutores.

## Separación de muestras

Se conservaron intactos los registros generativos. De los 496 grupos deterministas, 99 pertenecían a RESERVED_TEST. Se excluyeron los cuatro R ya medidos y todos los grupos de desarrollo y validación para elegir H. Se tomaron los primeros doce grupos elegibles por huella con un máximo de 4500 caracteres. Se congeló el código en `77ec737` y luego [la referencia textual](reserva.json) en `26281bf` antes de ejecutar la comparación. Las hipótesis proceden de lectura de las transcripciones por el asistente, sin conocer los dictámenes de r74 para H. No hay arbitraje humano ni audio de referencia independiente. El límite de longitud introduce sesgo. El agrupamiento por nombre, texto y similitud no garantiza identidad acústica.

Los doce V/R ya conocidos solo sirven para comparación común con los generadores. Los doce H son la comprobación nueva. Otros 53 grupos se usaron para rendimiento y diferencias operativas sin construir etiquetas. Quedan 30 grupos de reserva sin inferencia en estos experimentos. Las ocho huellas originales T01–T08 no coinciden con estos archivos.

## Misma muestra V/R de doce llamadas

| Variante | Clase | Clase y línea | Falsos compromisos / 10 negativos | Compromisos detectados / 2 | Media s | RSS máximo MiB |
|---|---:|---:|---:|---:|---:|---:|
| MiniLM + NLI | 1/12 | 1/12 | 2 | 0 | 1.947 | 1430 |
| XLM-R + NLI | 1/12 | 1/12 | 1 | 0 | 2.113 | 1584 |
| Qwen 1.5B archivado | 3/12 | 0/12 | 7 | 2 | 11.622 | 1459 |
| Qwen 3B archivado | 4/12 | 3/12 | 2 | 2 | 23.414 | 2884 |
| SmolLM2 archivado | 1/12 | 0/12 | 1 | 0 | 19.430 | 2071 |

Las variantes híbridas incluyen la evaluación MRS en sombra. Solo la parte semántica promedió 1.725 y 1.879 s. Los generadores solo ejecutaron la clasificación compacta. Se excluye la carga inicial. Los procesos incluyen librerías y preparación de datos distintas. r74 carece de esa taxonomía semántica y no se le imputan ceros. En V/R r74 tardó 0.269 s de media, detectó seis estatus y ningún CONVENIO. Ambas vistas MRS conservaron todos esos estatus y una FALLA_GRAVE. Los generadores no calificaron fallas graves.

## Generalización en H

| Medición | r74 | MiniLM + NLI | XLM-R + NLI |
|---|---:|---:|---:|
| Acierto de clase, contando INCIERTO cuando procedía | — | 5/12 | 3/12 |
| Acierto sin contar abstenciones | — | 2/12 | 2/12 |
| Abstenciones | — | 8 | 5 |
| Acierto con posición de evidencia | — | 1/12 | 1/12 |
| FIRME semántico verdadero / falso | — | 0 / 0 | 0 / 0 |
| Estatus MRS correcto en los seis con referencia | 3/6 | 3/6 | 3/6 |
| CONVENIO MRS verdadero / falso | 1 / 0 | 1 / 0 | 1 / 0 |
| FALLA_GRAVE emitidas | 1 | 2 | 1 |
| REVISAR | 10 | 9 | 10 |
| Media de proceso por llamada en segundos | 0.294 | 2.028 | 2.255 |

La referencia incluye dos compromisos (H07, H08). El motor detectó H07 y omitió H08 en las tres ejecuciones. El cero de falsos compromisos semánticos coincide con la ausencia de positivos. Los recuperadores por sí solos acertaron 5/12 (MiniLM) y 9/12 (XLM-R) en V/R y ambos 5/12 en H. El contraste NLI y la resolución posterior descartaron aciertos. En H07 el recuperador XLM-R apuntó a la confirmación del acuerdo, mientras el resultado final fue incierto. En H08 MiniLM confundió el paso a validación con un recado. La métrica de recuperación mide la primera categoría por similitud sin validar evidencia.

## Aporte auxiliar

Se simularon dos políticas sobre las predicciones guardadas de los doce casos comunes. Al rellenar abstenciones con Qwen 3B, los aciertos con evidencia subieron de 1 a 2 con MiniLM y de 1 a 3 con XLM-R. Los falsos compromisos también subieron de 2 a 3 y de 1 a 2. Al exigir acuerdo de clase y posición con el recuperador no hubo ganancias con ninguno de los tres generadores. [Resultados auxiliares](auxiliar.jsonl). Es una comparación retrospectiva, no una validación ciega ni una medición de latencia integrada. Se excluye la generación del flujo y se conservan los experimentos históricos.

## Fallas graves y control de atribución

El control ejecutó MRS con la misma vista de sombra sin prefijos de rol, sin segmentos, sin metadatos ASR ni el estatus de Excel, manteniendo el texto y el resto del contexto. Así se distingue el efecto de las atribuciones del cambio de entrada respecto a r74.

- V3 y H05 permanecieron en FALLA_GRAVE en las tres rutas. V4 pasó de APROBADO_ETIQUETA_CORREGIDA a APROBADO también en el control sin roles. No se atribuye esa diferencia a una mejora semántica.
- H12 pasó de REVISAR a FALLA_GRAVE solo con MiniLM. La lectura textual contiene parentesco en la línea 9 y mora detallada en la 16. El modelo marcó como ofertas del gestor las líneas 12 y 18, sin identificar directamente la divulgación de la 16. Es una discrepancia para arbitraje, no un verdadero positivo demostrado. No se autorizó cambio de calidad.
- No existe referencia de calidad adjudicada para el conjunto. Se comparan decisiones y discrepancias. No puede estimarse precisión de las fallas graves ni falsos aprobados. El seguimiento H01 y la negativa H02 describen hechos conversacionales, sin presuponer la etiqueta operativa que corresponda. H03, H09 y H11 conservan incertidumbre por falta de cierre o contradicción.

## Rendimiento observado

En [53 llamadas adicionales](lote.jsonl) se midieron en serie r74, MiniLM, NLI, verificación de evidencias y MRS en sombra, con un solo trabajador y sin reutilizar inferencias. El tiempo acumulado de preparación y llamadas fue 133.367 s, incluidos 7.498 s de arranque. La media por llamada sin arranque fue 2.375 s, mediana 2.253 s, percentil 95 de 3.793 s y máximo 4.200 s. El pico fue 1552 MiB. Ambas rutas dejaron 44 REVISAR y tres FALLA_GRAVE. Tres resultados con etiqueta corregida pasaron a APROBADO en sombra. Hubo una discrepancia de estatus, L26, que se mantuvo en REVISAR. Sin referencia independiente para este lote, no se interpreta el cambio como mejora.

La meta de 500 audios en ocho horas deja 57.6 segundos de media por audio en serie. La fase de texto cabe en ese presupuesto en este entorno Linux. No se midieron reconocimiento, diarización, escritura de informes, instalación ni rendimiento sostenido en los dos equipos Windows. Por ello la capacidad integral sigue sin demostrarse. Para 8 GB conviene probar un solo trabajador con carga secuencial de ASR y modelos. En 32 GB se puede evaluar concurrencia tras medir el impacto de CPU. Aumentar memoria no resuelve los errores de interpretación.

Se verificaron 48 recuperaciones de la caché privada con inferencia deshabilitada. Todas conservaron categoría, posición y eventos. Pasaron siete controles unitarios nuevos. El ejecutor privado procesó además una entrada sintética y una sin texto como SHADOW_ONLY y NO_TEXT. No se repitieron las inferencias generativas ni la regresión histórica.

## Evidencia publicada

- [Método, licencias y reproducción](reproducir.md) y [huellas de artefactos](manifest.json).
- [Resumen de la comparación](resumen.json), [r74](r74.jsonl), [MiniLM](mini.jsonl), [XLM-R](xlmr.jsonl) y [control sin roles](control.jsonl).
- [Resumen de lote y diferencias del control](resumen_lote.json) y [verificación de caché](cache.jsonl).

El próximo experimento útil es calibrar y entrenar el contraste de hipótesis con anotaciones independientes de actor, relación temporal y alcance de la negación. Conservar la reserva restante para comprobar esa nueva versión. Esta entrega no añade excepciones por llamada.
