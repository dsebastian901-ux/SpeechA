# r75 · Recuperación de referencias reales

**Entrenamiento suspendido.** La revisión cubre la base `3ac797cc904340ae1955ad40b26b5765df1fbffc` y las puntas de ramas registradas en ramas.tsv. No se ejecutó inferencia, entrenamiento ni evaluación de modelos. Se conservaron código, pesos, reglas y particiones.

## Cobertura y límites

|Fuente|Recuperación|Uso|
|---|---|---|
|Evaluaciones humanas primarias|0 vinculadas a las 496 transcripciones|Sin objetivos autorizados|
|Correcciones administrativas con autoridad acreditada|0 vinculadas|Requieren original y constancia del responsable|
|Confirmaciones atribuidas al usuario en diagnósticos|19 hechos en 14 llamadas históricas, 3 hechos con intervalo|Referencias documentales pendientes de vinculación|
|Dictámenes de gestores|496 valores de Excel|Contexto operativo separado|
|Interpretaciones automáticas|496 clasificaciones de calidad y 181 estatus|Trazabilidad, sin supervisión|
|Hipótesis de lectura textual|Series r73 a r75 en clases.csv|Evaluaciones previas, sin acreditación humana|
|Ejemplos sintéticos|114 semillas, 40 diálogos, 381 registros de ampliación y 14 de refuerzo|Excluidos, incluidas las variantes ambiguas|

Los dos checkpoints suman 544 entradas. Se conservaron los recuentos de 48 sin texto y se cotejaron las 496 restantes por texto y huella con el registro de particiones. Las 165 listas manual_rules contienen códigos operativos. Las 77 diferencias literales entre los 181 estatus comparables no permiten determinar quién acertó. Las filas de comparativos se solapan entre revisiones y no se suman como llamadas.

**Cobertura acreditada para aprendizaje** de 0/496 conversaciones, 0/311 del subconjunto de entrenamiento y 0/160 criterios con un hecho real vinculado y autorizado en esta recuperación. Los 33 controles externos siguen independientes. La cobertura semántica real de los otros 127 criterios queda sin demostrar. No se puede estimar precisión a partir de estos recuentos.

Las otras 185 conversaciones se excluyen de la cola (86 de desarrollo, 69 excluidas y 30 de prueba). Las 14 finales ya evaluadas están dentro de las 30. Las 14 del expediente documental se identifican por lote y fila. Se desconoce su solapamiento con los checkpoints. No se unen por número ni se declaran inéditas.

## Cómo recuperar más evidencia con el mínimo de revisión

1. Buscar las exportaciones originales de revisión de los lotes de 36 (r13–19) y 103 (r29–36). Usar confirmaciones.csv como índice y confirmaciones.json para comprobar texto documental, revisión, líneas, alcance y SHA-256. Priorizar los intervalos de las filas 10, 56 y 90 del lote de 103. Para la 67 hace falta la evidencia de audio omitida por el reconocimiento. No completar importes o dígitos ausentes.
2. Vincular cada decisión a la versión exacta del texto o audio por huella y fragmento. Comprobar quién revisó, autoridad, vigencia y posibles rectificaciones. Una decisión normativa orienta la revisión pero no acredita lo que sucedió en una llamada. Ante conflicto o falta de fuente, mantener pendiente. Respetar la partición incluso si aparece una auditoría posterior.
3. Abrir en local Validacion.html del paquete privado. Se reutilizó la herramienta existente con sus claves y posiciones de propuesta. Revisar primero las llamadas 1 a 8 en el orden mostrado (14 decisiones, 2,57 % de las 311 llamadas). prioridad.csv explica la selección por riesgo de divulgación, pago anterior, compromiso condicionado, atribución de interlocutor y privacidad. El orden es una priorización manual de hipótesis existentes. No implica error confirmado ni representatividad estadística.
4. Comprobar actor, intención, acción, tiempo, condición, aceptación, negación y evidencia. Corregir antes de confirmar. Cuando el texto no resuelva la duda, usar «Falta audio». Los audios originales no están incluidos. Usar «Exportar avance» al terminar la tanda. Quedan otras 23 decisiones en 12 llamadas. De las 37 propuestas, 22 presentan incompatibilidad formal y 15 pasan el control de coherencia. Todas requieren revisión.
5. Conservar el avance privado junto a su procedencia y la identificación del revisor autorizado. Aplicar los controles de evidencia, coherencia, duplicados y exclusión del flujo incremental antes de admitir hechos nuevos. Esta entrega no autoriza entrenar ni incorpora automáticamente las exportaciones.

## Alcance reproducible

El inventario examinó 77 ramas, 471 commits y 2 304 objetos de archivo distintos. Se indexaron 2 156 fuentes, incluidas 20 adicionales dentro de archivos comprimidos. Las líneas señaladas en fuentes_git.csv son candidatas de búsqueda. Las ocho hojas históricas con 790 filas corresponden a controles técnicos. Se identificaron tres punteros LFS de distribución sin inspeccionar el contenido binario. También se consultaron cinco solicitudes de integración, diez comentarios generales, nueve comentarios de línea y cinco revisiones en GitHub. No se recuperaron auditorías primarias allí. Los informes individuales privados mencionados en los diagnósticos no se encontraron entre las fuentes examinadas. La ausencia de registros acreditados en estas fuentes no prueba que nunca se hayan realizado auditorías.

Desde esta carpeta, con el historial Git disponible y las dependencias de r75 instaladas, usar los comandos siguientes. PYTHONPATH debe incluir el directorio de la aplicación. PRIVADO contiene el registro original de particiones y eventos. SALIDA debe ser una carpeta nueva fuera del repositorio. El extractor está restringido a los checkpoints congelados y se detiene si encuentra indicios de nuevas revisiones. No es un importador de auditorías futuras.

```bash
python inventario.py > inventario.json
python recuperar.py "$PRIVADO" "$SALIDA" "$GZ1" "$GZ2" > cobertura.json
python verificar.py "$SALIDA"
```

Para verificar solo el paquete extraído, ejecutar el último comando apuntando SALIDA a la carpeta datos. El verificador coteja las citas de Git, la separación de fuentes y la cola incrustada en el HTML. La interpretación de las citas requiere lectura humana. clases.csv identifica las principales series históricas y sus huellas. El paquete privado separa procedencia, gestores, automáticos, propuestas y objetivos. objetivos_verificados.jsonl está vacío deliberadamente. No publicar los archivos privados ni los avances de revisión.
