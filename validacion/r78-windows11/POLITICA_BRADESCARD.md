# Política de estatus y motivo de no pago — Bradescard, 19/dic/2026

Fuente: comunicado aportado por la usuaria, fechado 18/dic/2026; SHA y catálogo
exacto se conservan en `app/config/bradescard_20261219_catalog.json` del motor.
El documento original y su hoja de firmas no se publican en GitHub.
Esta política condicional se incorpora a r78, sin crear una versión de software,
sin reentrenar, sin modificar ponderaciones ni eliminar controles anteriores.

## Activación y conservación histórica

No se activa por la fecha del equipo ni solo porque un estatus aparezca en Excel.
Requiere fecha de llamada, revisión de política aplicable y constancia explícita
de activación en CCC. Sin configuración, continúa la política anterior.
Las llamadas anteriores al 19/dic/2026 conservan sus reglas aunque se reanalicen
hoy. Una activación posterior se aplica desde esa fecha posterior.

1. Copie `bradescard_policy_history.example.json` a una ubicación privada nueva.
   El ejemplo viene **inactivo**: no acredita que CCC ya esté habilitado.
2. Mantenga `effective_from` en 19/dic/2026 o una fecha posterior. Registre en
   `ccc_activated_on` la fecha real de activación de los estatus seleccionados,
   `confirmed_by` y `activation_reference`. Solo entonces establezca
   `ccc_confirmed_active: true`. Incluya en `ccc_active_statuses` únicamente los
   estatus efectivamente activos.
3. **omission_points debe permanecer null.** Un número se rechaza: falta autorización
   del descuento. La detección de incumplimiento puede requerir REVISAR, pero no
   crea una penalización numérica, falla grave o descuento inventado.
4. En el piloto, agregue `"policy_history": "D:\\ruta\\historial_privado.json"`
   a `config.local.json`. Se congela una copia para ambos motores, sin escribir
   sobre la instalación. r77 permanece como control histórico y no implementa
   esta nueva política. Si su carpeta `data` ya contiene el historial, el nuevo
   debe conservar sus revisiones anteriores como prefijo, sin reescribirlas.
5. Para cambios posteriores, agregue revisiones con identificador y fecha distintos;
   no edite las que sustentan evaluaciones anteriores. Cada análisis guarda
   versión, revisión completa y SHA. Cambiar el historial actualiza el sello del
   lote para recalificar sin retranscribir; los mecanismos anteriores conservan
   el checkpoint previo. La selección usa siempre la fecha de esa llamada.

En ejecución fuente fuera del piloto, el archivo de configuración es
`DATA_DIR/bradescard_policy_history.json`. No se cambia automáticamente.
Con historial configurado y fecha de llamada desconocida, se conserva revisión
para determinar la política correcta; no se inventa la fecha.

## Catálogo oficial, conservado literalmente

1. CAMBIO EN INGRESOS
2. DESEMPLEO
3. ENFERMEDAD / INCAPACIDAD (IMSS)
4. SIN CAPACIDAD DE PAGO
5. NO CONTRATÓ EL PRODUCTO
6. CONTRATÓ PARA UN TERCERO
7. EN PROCESO CON ASEGURADORA
8. DESCONTROL FINANCIERO
9. SIN INTERÉS
10. BIEN ROBADO / DAÑADO
11. NO ESTÁ DE ACUERDO CON LOS MONTOS
12. DESEA DESCUENTO
13. NO LO INFORMÓ

La captura de CCC se exige **solo** para NEGATIVA DE PAGO, NO DEFINE FECHA DE PAGO
y CONVENIO INCUMPLIDO, cuando activos. No se amplía a CONVENIO u otros estatus.
La obligación de investigar/preguntar se limita también a esos tres estatus,
conforme a la instrucción posterior de cierre integral; no se impone a CONVENIO,
ALEGA PAGO ni ACLARACION. Se registra por separado: una causa dicha
espontáneamente no se presenta como una pregunta realizada por el gestor.

NO LO INFORMÓ requiere pregunta atribuida al gestor y respuesta posterior no
concreta (por ejemplo, negativa a explicar o desconocimiento). Una llamada
interrumpida, silencio o ASR incompleto no acreditan por sí solos esa categoría.
Antes de existir oportunidad de preguntar no se imputa esa omisión ni puntos.
La ausencia de una columna de Excel se marca como registro no disponible;
una columna explícita vacía se distingue de esa falta de datos.

La detección compara expresiones atribuibles al titular con el motivo registrado
por el mismo archivo en `motivo_no_pago` / `Motivo de no pago`, o con un campo
explícito `Motivo de no pago: ...` en la nota. La nota no entra al modelo ni prueba
que el gestor haya preguntado. Contradicciones y atribución incierta se conservan
para revisión. Varias causas pueden permanecer visibles sin inventar prioridades.

## Estatus y seguridad

- CUELGAN y TITULAR CUELGA se distinguen por identificación acreditada antes del
  final, sin heredar identidad a otro interlocutor. Un hueco ASR no demuestra
  quién desconectó. Las afirmaciones textuales de cierre quedan por corroborar;
  se admite una observación de audio vinculada a SHA, instante, interlocutor y
  respuesta efectiva, sin trasladarla a otra fuente.
- ALEGA PAGO es una afirmación de pago/no aplicación, no verificación bancaria.
  No sustituye un convenio firme posterior ni la gestión actual confirmada de un
  complemento, negativa o condición por un pago histórico.
- ACLARACION se mantiene para otras dudas sobre el adeudo, separada de “ya pagué”.
- NO CONOCEN A REF exige contexto de teléfono de referencia y desconocimiento
  del interlocutor; no lo acredita la etiqueta Excel por sí sola. ARCO y privacidad
  conservan sus validadores y prioridad.

No se inventan abreviaturas/códigos CCC de salida para los estatus nuevos.
Se conserva la política anterior de etiqueta corregida o aprobación sin etiqueta
cuando proceda y exista evidencia suficiente, con todos los demás bloqueos.
Fechas de convenio fuera de política, divulgación, ARCO y fallas graves no se
relajan. Los puntajes se conservan: el parámetro de sanción está pendiente.

## Evidencia y reportes

Por llamada: estatus detectado/registrado, motivos oficiales expresados y
registrado, pregunta SI/NO/NO EVALUABLE, origen espontáneo/obtenido, coincidencias,
omisión de investigación/captura, incumplimiento, revisión, versión de política
y citas con timestamp si existen. Nunca se fabrican segundos; una evidencia
normalizada o rol estimado del especialista se identifica como tal.

El reporte de calidad y su acompañante de motivos incluyen `CCC_DETALLE`,
`CCC_POR_GESTOR` y `CCC_POR_SUPERVISOR` cuando la política se aplica o requiere
revisión de configuración/fecha. Si hay varios motivos expresados, los agregados
por motivo no se suman como llamadas únicas. Las categorías analíticas antiguas
permanecen como evidencia histórica, separadas del catálogo oficial CCC.

Los ensayos de regresión usan texto/observaciones sintéticos identificados.
Comprobar reglas e integración no prueba precisión semántica, escucha humana
ni resultados de los 20/737 audios reales. La aceptación operativa sigue pendiente.
