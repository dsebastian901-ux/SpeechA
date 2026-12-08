# Validación operativa r71

Estado: regresión final terminada, **3712 pruebas aprobadas, 8 pruebas exclusivas de Windows omitidas en Linux**, cero fallos. Windows CI de arranque aprobado por separado. Aceptación integral pendiente; no se declara producción ni se compila EXE.

Resultado real del lote: **20→11 REVISAR, 0→4 aprobaciones justificadas, 2→7 fallas graves**. Coinciden 20/22 calidades y 14/22 estatus con la revisión independiente; las discrepancias no se ocultan. Consultar [comparativo individual](COMPARATIVO_22.csv), [pruebas y alcance](PRUEBAS.json) y [pendientes exactos](RESULTADO_Y_LIMITES.md). Código probado: `2d3f5c9`; la consolidación posterior agrega únicamente evidencias y documentación.

## Método independiente

Se leyeron las 22 conversaciones originales completas con el estatus Excel y los resultados del motor excluidos de la entrada de revisión. Los límites financieros y la tarjeta de la cuenta se conservaron como datos externos de validación. Las expectativas se fijaron antes de abrir el comparativo del motor; el hash de esa revisión inicial figura en `EXPECTED_22.json`.

La asociación usa SHA256 de la transcripción completa, no gestor, nombre de archivo, cliente o número de fila. Las expectativas no se cambian para hacerlas coincidir con el resultado. Una discrepancia puede revelar un defecto del motor, evidencia insuficiente o una expectativa inicial que necesita adjudicación; se conserva visible y no se contabiliza como prueba superada.

`checkpoint_reanalizado(5).json` no está disponible en este entorno. Se utiliza el checkpoint original de 22 conversaciones y sus 281 relecturas guardadas. Los originales de audio de este lote tampoco están disponibles aquí. No se simula el resultado de Windows ni se reejecuta Whisper para esta aceptación textual.

## Cambios productivos

- Representación de intervenciones con posiciones, ámbitos de transferencia y roles explícitos/contextuales diferenciados. Las marcas de tiempo son límites de segmentos ASR; no certifican silencio ni voces.
- Calendarios completos de dos o tres pagos ligados a la recapitulación y aceptación final; respuesta que completa la segunda parcialidad; conservación de las reglas de fechas, mínimo y mora.
- Respuestas de monto y fecha en validación, incluso intercambios unidos por ASR. Importe, fecha y aceptación conservan sus propios anclajes; no proceden del Excel.
- Campos corroborados por Medium vinculados a la pregunta original. Una discrepancia con un importe explícito o una negativa de la fuente no se elimina por coincidencia de las lecturas.
- Fragmentos financieros que incluyen pregunta y respuesta final. La selección de una ventana no se presenta como ejecución de una escucha.
- Dependencias históricas recalculadas contra los validadores actuales. Un ciclo de tercera escucha antiguo no sigue bloqueando por sí solo cuando las reglas concretas ya tienen evidencia primaria suficiente. Las demás dudas y la exigencia de integridad acústica permanecen.
- Recado iniciado por el tercero que pide el teléfono para transmitir; lectura completa de referencia separada de ecos incompletos, sin borrar una referencia completa incorrecta.
- Atribución contextual de importes divulgados a un tercero y amenazas de cobro en bienes; terminación explícita del gestor con contexto de su tarea. No se certifica diarización acústica.
- Distinción entre una preferencia sobre la propia tarjeta y una confrontación; detección de queja por trato despectivo previo y presión sobre pertenencias.
- Procedimiento de desconocimiento del deudor separado de solicitudes ARCO del propio titular. El estatus Excel no determina por sí solo la aplicación del guion de desconocimiento.
- Conteo de enumeraciones de pago tras «es en», explicación de parcial que no libera de cobranza, código bancario leído de vuelta y canal físico elegido frente a una transferencia no seleccionada. Se mantienen importes erróneos e instrucciones bancarias riesgosas como controles independientes.
- Checkpoint y Excel incluyen cronología y dependencias resueltas/pendientes. No se cambian usuarios, permisos, GUI ni modelos.

## Reproducción

Desde el directorio del proyecto, con las dependencias locales:

```text
python -m pytest -q
python -m pytest -q tests/test_r71_operational_flow.py
```

La comparación de aceptación puede ejecutarse con la cuenta administradora y las entradas privadas:

```text
python tools/operational_acceptance.py --expected ruta/EXPECTED_22.json --baseline ruta/r70.json --current ruta/r71.json --output ruta/nueva/comparativo.json
```

El comparador no recalifica ni modifica las entradas. Rechaza lotes con transcripciones ajenas o duplicadas y aprobaciones inferiores a 80. Los archivos fuente y los resultados privados permanecen fuera de Git.
