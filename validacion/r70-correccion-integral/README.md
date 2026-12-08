# Validación r70

Estado: cambios funcionales implementados; **aceptación integral no completada**. El resultado consolidado está en `PRUEBAS.json`: 3686 pruebas aprobadas y ocho omitidas en Linux; ocho pruebas CMD aprobadas en Windows virtual. Sin fallos en esas ejecuciones.

## Cambios productivos

- Consenso y consumo por regla y ventana. Se distinguen NO_APLICA, evidencia insuficiente, sin atribución y pendiente. Una duda ajena no elimina el hecho confirmado; los bloqueos independientes permanecen.
- Importe y fecha pueden corroborarse en respuestas distintas dentro de un mismo intercambio acotado. No se completan datos desde Excel, un «sí» aislado, otra propuesta o una transferencia de área. Se mantiene la procedencia de ambos campos.
- El planificador incluye pregunta y respuesta de ambos campos. Las respuestas cortas solo superan el umbral léxico cuando están vinculadas al campo solicitado y conservan los controles de calidad acústica.
- La reafirmación final conserva la fecha aceptada cuando el gestor repite esa misma fecha. La duda sobre el canal de pago no equivale a retirar el compromiso.
- La liquidación total confirmada para una cancelación solicitada por el cliente aplica PEN004 existente cuando corresponde. Se excluyen intención negada/revocada, transferencia de área y cancelación posterior a la confirmación.
- Los lugares de pago se consumen por establecimiento individual corroborado; no se agregan marcas extras de una cita.
- Checkpoint y Excel publican el cumplimiento de la clasificación final. La rúbrica no se modifica para disimular una falla grave.
- Lecturas de texto UTF-8/CP1252 explícitas, acceso a rutas extendidas de Windows y preparación de Tcl según el intérprete. Compatibilidad local con `Menu.index` de Tk9 para evitar el fallo reproducido de los selectores. Las pruebas de arranque no dependen de modelos ni paquetes instalados globalmente.

## Comparativo real

`COMPARATIVO_22.csv` y `COMPARATIVO_22.json` incluyen las 22 llamadas anonimizadas, por orden original, con clasificación, estatus Excel/detectado, puntaje, bloqueos y fundamento. La base se recalculó con r69 `43cb043`; no se toma una etiqueta histórica como verdad.

| Resultado | r69 recalculada | r70 |
|---|---:|---:|
| REVISAR | 21 | 20 |
| FALLA_GRAVE | 1 | 2 |
| Aprobaciones | 0 | 0 |

C01 conserva CONVENIO / FALLA_GRAVE / NEGOCIACION_INVALIDA por acuerdo fuera de plazo, con puntaje de rúbrica 100. C22 recupera CONVENIO y confirma una liquidación restringida para cancelación: FALLA_GRAVE con PEN004 existente, puntaje 0. No se declara una aprobación recuperada.

Se preservaron las transcripciones y 281 relecturas, se generaron los Excel con el flujo productivo y no se invocó Whisper. El hash del checkpoint original figura en el comparativo. La evaluación textual de las 829 reglas distingue aplicabilidad; sus seis hechos positivos ya existían al recalcular r69 y **no constituyen recuperación nueva atribuible a r70**.

## Límite de evidencia

Las 22 llamadas requieren cotejo del audio original para revalidar la procedencia acústica de sus lecturas. Ninguno de esos originales está disponible en este entorno. `checkpoint_reanalizado(4).json` tampoco se encontró. Las validaciones textuales se registran como diagnóstico sin autoridad acústica; no permiten aprobar por evidencia favorable no vinculada. Por eso permanecen 20 REVISAR con sus motivos individuales en el comparativo.

Dos grabaciones históricas distintas sí permiten recorrer BatchService con originales y ASR genuino guardado: una conserva REVISAR/100 y otra APROBADO/100, sin nueva inferencia. Se verifican copias por hash y coincidencia de checkpoint, Excel y clasificación. Son pruebas adicionales, no sustituyen el lote de 22 ni demuestran aprovechamiento favorable de Medium en ese lote.

No se realizó escucha humana ni se probó una instalación en Windows físico. Las pruebas de GUI en Linux y de CMD en una máquina virtual Windows tienen alcance separado. No se afirma ausencia absoluta de regresiones; se publican los resultados de las comprobaciones realizadas.

`PENDIENTES_20.json` detalla evidencia faltante y ventanas guardadas por llamada. `SHA256_CODIGO.json` identifica el código comprobado; `ACEPTACION.json` distingue los criterios completados de los pendientes. Las sumas de las pruebas focalizadas y GUI no se añaden al total de la suite completa.

La única expectativa existente actualizada fue la versión r67 → r70. No se cambiaron expectativas de calidad o puntuación. La omisión global de pruebas GUI para Tk9 se retiró después de corregir el fallo reproducido.
