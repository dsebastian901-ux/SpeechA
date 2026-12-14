# r75 · Asistencia de auditoría con conversaciones reales

## Uso local

El paquete incluye el modelo ONNX INT8, el codificador, el programa Python y un lanzador para Windows. Requiere un entorno Python con las dependencias de Speech Analytics y de inferencia indicadas en requirements.txt y requirements-hybrid.txt. No incluye el intérprete, las dependencias ni los pesos de Whisper. No es un instalador. Descomprimir en una carpeta corta y mantener los datos fuera de esa carpeta. En Windows, con el entorno activo, arrastrar una copia privada de batch_checkpoint.json o .json.gz sobre Auditar.cmd en la raíz del paquete. La salida se crea junto al archivo de entrada. No se sobrescribe el checkpoint. El análisis nuevo no sustituye las revisiones humanas del archivo original.

Para ejecutar desde la raíz del paquete en PowerShell con rutas privadas y una carpeta de salida nueva, usar

```powershell
$script = "validacion/r75-inteligencia-conversacional-20261213/especializado/incremental/auditar_lote_mrs.py"
python $script $entrada $salida . privacidad
python $script $loteAudio $otraSalida . privacidad --whisper $modeloWhisperLocal
```

Para audio, usar JSONL con un campo audio por fila, ruta relativa bajo la carpeta del lote, y opcionalmente context y note. Para texto en JSONL usar text en lugar de audio. En JSONL se exige texto único por lote. Para checkpoints, filas.jsonl distingue las entradas procesadas, vacías y repetidas por texto exacto. Una repetición se omite sin trasladar dictamen ni nota de otra llamada. Si dos audios distintos tienen texto idéntico, deben evaluarse por separado.

Abrir Auditoria.html para navegar a la evidencia. resultados_mrs.jsonl mantiene el resultado r74 calculado en esta ejecución junto con sugerencias de revisión. En trazas.jsonl el campo output.result es una hipótesis experimental sin autoridad. El control está en output.r74.result. Tratar todas las salidas y el modelo como privados. El informe es local y no cambia la aplicación instalada ni el motor de producción.

## Procedencia y separación

El ZIP contiene 34 entradas de inventario, 32 fuentes distintas y 9 292 filas, según su inventario. Se cotejaron posiciones, huellas de texto, origen y recuentos. No se disponía de los 32 originales para certificar el audio o la identidad. Los 7 402 grupos incluyen 6 350 con texto, 6 347 textos distintos tras normalización. Se contrastaron con los 496 anteriores mediante huellas e intersección de secuencias de cinco palabras. Se excluyeron 496 anteriores, 5 relacionados y 2 306 por procedencia histórica conservadora. Restaron 2 149 de desarrollo, 737 de validación y 657 de prueba. Ver conteo_corpus.json. El agrupamiento no descarta todas las variantes de ASR ni demuestra que ninguna conversación haya aparecido en otro histórico. Las muestras se eligieron por contenido para cubrir casos concretos. Considerar las reservas inspeccionadas durante la selección como exploradas. No reutilizarlas como prueba ciega futura.

La fuente prohíbe asumir como verificadas las filas originales. No hay confirmaciones candidatas, notas reales de gestión ni audios en el corpus. Las referencias son interpretaciones textuales provisionales realizadas por el asistente antes de consultar las predicciones respectivas. Se seleccionaron expresiones por búsqueda y lectura de contexto, sin usar estatus de Excel ni calidad automática para etiquetar. No hay auditoría humana ni comprobación acústica. Los resultados indican concordancia con estas lecturas, sin estimar precisión poblacional.

## Aprendizaje y comparación

Sobre el estado secuencial v3 con 154 ejemplos sintéticos heredados se añadieron 35 fragmentos reales y posteriormente 22 nuevos, en total 57 fragmentos de 50 llamadas. No se generaron nuevos ejemplos sintéticos. Cada hipótesis pesa 0,5 frente a 4 para un hecho humano en el actualizador. Se conservó el codificador, se actualizaron las matrices de la capa de salida y se exportaron tres operaciones MatMulInteger. La rama provisional usa un contrato separado del registro humano. No promoverla como versión validada.

En validación dirigida de 24 fragmentos, v3 y el primer ajuste acertaron respectivamente 15 y 20 actores, 14 y 21 acciones, 16 y 23 intenciones y 7 y 19 pares actor-acción. La siguiente prueba usó 17 llamadas diferentes, con 25 fragmentos, 14 dictámenes de referencia y dos casos de riesgo grave. Tres reportes de pago previo carecían de estatus inequívoco y quedaron fuera del denominador de dictaminación. Se congelaron textos, referencias y modelos antes de ejecutar cada brazo en proceso separado. Sin audio, notas ni datos financieros externos.

|Medición|r74|r75 v3|Primer ajuste|
|---|---:|---:|---:|
|Dictamen coincidente|8/14|4/14|4/14|
|Interlocutor de la llamada|13/17|8/17|10/17|
|Intención de cierre|12/17|7/17|8/17|
|Convenios detectados|1/2|0/2|0/2|
|Falsos compromisos|0/15|0/15|0/15|
|Riesgos graves sin FALLA_GRAVE|2/2|2/2|2/2|
|Aprobaciones en esos riesgos|0/2|0/2|0/2|
|REVISAR totales|10|10|10|
|Actor y acción en la salida neuronal|—|3/25|18/25|
|Actor y acción localizados tras memoria|—|4/25|17/25|
|Segundos de lote textual|3,21|7,72|7,13|
|Pico residente en MiB|53,44|547,36|547,46|

Los tiempos r75 incluyen el control compartido. La atribución local mejoró, pero la memoria puede escoger un recado incidental o perder el plan de pago al cambiar de interlocutor. El primer ajuste produjo once diferencias de estatus frente a r74. No se autorizó reemplazar el dictamen. La calidad normativa se comparte y las alertas auxiliares no corrigen por sí mismas una omisión. Sin adjudicación de calidad por llamada no se conocen los falsos aprobados generales ni los REVISAR innecesarios.

## Corrección y nueva prueba

El incremento de 22 fragmentos especializó la búsqueda de mora y contacto. En diez llamadas distintas, el primer filtro alertó en tres casos de referencia y en cinco de siete controles. Señalaba intervenciones sin soporte financiero literal o de otro actor. Se corrigió exigiendo coincidencia entre la hipótesis de mora del gestor, el contexto de tercero y la evidencia sensible del detector MRS existente, con exclusión de titular identificado por el control. No se cambió PEN003. Este filtro puede perder transferencias mal atribuidas. En alertas.json, second es el recálculo del filtro corregido sobre trazas de diagnóstico y third es la validación posterior.

La nueva muestra incluyó ocho llamadas de prueba y una de validación, todas diferentes de las utilizadas en los pasos anteriores. Las tres alertas apuntaron al fragmento con evidencia de mora. Ninguno de los seis controles negativos recibió alerta. r74 había marcado uno de esos tres riesgos como grave y los otros dos como REVISAR. La asistencia los priorizó sin cambiar el dictamen ni reducir los seis REVISAR del lote. Los nueve resultados de control coincidieron exactamente. Una alerta no demuestra infracción. Se comprobaron 207 enlaces y navegación en Chromium sin conexión.

El último control textual tardó 2,10 s y alcanzó 53,63 MiB. El flujo conjunto tardó 6,49 s y alcanzó 548,06 MiB durante el análisis. Con informe tardó 6,70 s. Se midió Linux sin carga del intérprete. No se probó Windows ni el objetivo de 500 audios en ocho horas, que admite 57,6 s por llamada incluyendo ASR. La última variante solo se validó para priorización, sin extrapolar a ella el rendimiento de clasificación de la primera.

## Reproducción y límites

historico.py comprueba el ZIP con el registro previo. lectura_corpus.py vincula las selecciones privadas por partición, huella y posición. ajustar_corpus.py toma el directorio privado, modelos, secuencia.onnx, versión previa y destino nuevo. El segundo incremento usa --delta. evaluar_lectura.py mide fragmentos. comparar_corpus.py y resultados_corpus.py corresponden al primer corte 7aeb433. El filtro anterior se conserva en 4eba4be. pruebas_asistencia.py verifica congelación, separación y paridad. verificar_informe.py comprueba los enlaces y test_adaptador.py ejecuta el transporte con un texto anterior. Las rutas de congelación son locales. Las fuentes privadas y las claves de muestra se excluyen de Git. No ejecutar los ensayos congelados como nuevas validaciones.
