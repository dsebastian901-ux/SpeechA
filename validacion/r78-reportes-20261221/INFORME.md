# r78 — Reportes auditables y actualización de la carpeta de pruebas

Continúa el PR #7 y `codex/r78-pipeline-evidencias`; base anterior `0c03f6a5171d5edfe10f02fb2371ab2e4fe0abec`. No crea otra aplicación, otro motor ni un instalador. El alcance de esta entrega es leer y presentar evaluaciones guardadas. No redictamina llamadas ni modifica modelos.

## Resultado comprobado de la entrega

Código validado y empaquetado: `13234fb10975599e19d79b680c95f2bd2f13fbce`, rama `codex/r78-pipeline-evidencias`.

| Comprobación | Resultado |
|---|---|
| Regresión completa del producto (168 archivos) | 4,218 aprobadas, 30 omitidas, 0 fallos; 631.48 s; fuentes congeladas |
| Pruebas dirigidas, incluida Tk real en Linux | 67 aprobadas, 0 fallos |
| Windows Server 2022/Python 3.12 | 312 aprobadas, 1 omitida, 0 fallos; [ejecución](https://github.com/dsebastian901-ux/SpeechA/actions/runs/50874004184) |
| Exportaciones sintéticas abiertas | 1 Excel, 5 PowerPoint, 16 Word y 16 PDF de una página |
| Archivos protegidos frente a la base | 421 idénticos byte por byte en Linux |
| ZIP de fuentes | CRC y todos los SHA verificados; aplicación, restauración del respaldo y reaplicación comprobadas |

Paquete: `MRS_r78_Actualizacion_Reportes_13234fb.zip`, 2,087,296 bytes. SHA-256:

```text
b979a3a96f9085e18e59df7a6ed1ce47b9ae328a8fa7a0f1e2eaf4c9df079fc7
```

La primera pasada completa encontró una expectativa literal r74 obsoleta; se conserva ese intento en la evidencia y la pasada final completa ya no tiene fallos. Las 30 omisiones corresponden a condiciones de plataforma/capacidades del entorno; no se cuentan como pruebas aprobadas. Las pruebas Tk y de contratos nativos se presentan separadas.

Relación de archivos de código: [ARCHIVOS_CODIGO.txt](ARCHIVOS_CODIGO.txt). Capturas: [carpeta](capturas/LEEME.md). Verificación de archivos protegidos: [ALCANCE_PROTEGIDO.json](ALCANCE_PROTEGIDO.json). El paquete y los reportes DEMO descargables se entregan en el chat; no se publican datos de clientes.

## Errores corregidos y prueba correspondiente

| Problema anterior | Comportamiento actual | Evidencia reproducible |
|---|---|---|
| Promedio sin población explícita; contradicciones internas podían participar | Promedio = suma de puntuaciones válidas / llamadas concluyentes elegibles. Se excluyen REVISAR, errores, pendientes, calificaciones contradictorias y cronologías ambiguas. Se conserva cada puntuación original, incluidas las graves | `test_r78_report_statistics.py`, `comparar_indicadores.py` |
| Falta de datos de hostilidad presentada como cero | Cuatro estados: evaluada/no detectada, detectada, pendiente y NO DISPONIBLE. La hostilidad automática incierta no es corroboración humana | Prueba de estados mixtos y cobertura |
| Ausencia de vinculación Excel confundida con cero vínculos inválidos | NO DISPONIBLE si no se guardó ninguna comprobación; cobertura y negativos explícitos separados | `test_missing_excel_validation_never_means_zero_invalid_links` |
| REVISAR sin causas navegables | Categorías múltiples, hallazgos/citas/tiempos guardados y ruta de atención. Total de llamadas único; categorías no sumables | Pruebas de deduplicación de hallazgos y pruebas GUI |
| Gravedad automática confundida con una falta confirmada | Tres niveles de acreditación; confirmación vinculada al origen. Una confirmación de privacidad no confirma la calificación completa | Pruebas PEN003 con el productor existente y fuente distinta |
| Cambios automáticos o fechas de guardado usados como mejora | Identidad estable por evaluación, fecha individual cuando existe, procedencia/versiones explícitas; mejora humana exige auditoría de calidad y referencia a la evaluación previa | Pruebas de orden de importación, fecha de cabecera y confirmación humana |
| Filtro de versión aplicado después de elegir el resultado más reciente | Se filtran las evaluaciones antes de elegir una llamada única; tablas y exportación usan esa misma selección | Prueba de r77/r78 con una llamada reevaluada y archivo duplicado |
| Gráficas pequeñas y primeras personas únicamente | Área mayor, búsqueda y paginación de ocho personas; puntos históricos sin conexiones que sugieran una tendencia acreditada | Prueba de imagen exportada y capturas de la vista real |
| Agrupación mediante edición JSON | Selección visual, asignación, guardado local y agrupación operativa por defecto | Prueba GUI que asigna y guarda grupos |
| Texto r74 fijo en una ejecución r78 | Versión funcional r78 más commit/rama/estado y huella de fuentes. Una carpeta modificada declara **commit base**, no commit ejecutado verificado | Cuatro pruebas de identidad: Git, fuente sin Git, modificación y manifiesto de compilación |
| Riesgo de sobrescribir otra versión al actualizar | Actualizador de fuentes con lista permitida, comprobación de todo el código protegido, respaldo, publicación transaccional y reversión ante fallo | Cuatro pruebas del actualizador y aplicación del ZIP a una copia de la base Git anterior |

Las categorías de reporte no son reglas normativas. No añaden sanciones ni cambian etiquetas. `Etiqueta final` conserva la clasificación de calidad guardada; el estatus registrado/detectado y la corrección propuesta/aplicada aparecen en columnas distintas. Una discrepancia guardada no demuestra por sí sola un error atribuible al gestor.

La prueba histórica que exigía literalmente r74 se actualiza al identificador r78 autorizado; conserva `SCHEMA == 2` y el rechazo de un sello anterior r58. No se cambian expectativas normativas ni casos reservados.

## Indicadores y límites de interpretación

- Porcentaje REVISAR: llamadas únicas REVISAR / llamadas únicas seleccionadas.
- Aprobación concluyente: aprobadas con calidad concluyente y puntaje válido / llamadas con calidad concluyente y puntaje válido. No se usa el total del lote como denominador implícito.
- Promedio: suma de puntajes elegibles / denominador mostrado. Una grave de 80 sigue valiendo 80; su gravedad permanece visible y no se convierte en aprobación.
- Exclusiones: número de llamadas excluidas y causas; una llamada puede tener varias causas.
- Cobertura: disponibles / todas las llamadas seleccionadas, además de negativos y ausencias. No se muestra un 100 % calculado solo sobre los pocos registros completos.
- Aciertos: únicamente criterios guardados como cumplidos **con evidencia**; no se inventan fortalezas por tener una etiqueta APROBADO. Sin ese detalle: NO DISPONIBLE.
- Correcciones humanas: declaraciones de auditoría de calidad vinculadas a la transcripción, clasificación, revisor y fecha. Son **atestaciones registradas**, no una nueva comprobación acústica ni firmas digitales autenticadas. Una confirmación de interlocutor o importe no acredita una etiqueta. Para graves, la cita debe pertenecer al texto vinculado y la fecha debe ser válida.
- Las fechas de guardado de un checkpoint son procedencia, no fechas de evaluación individual. Los puntos por checkpoint describen versiones/poblaciones, nunca mejora causal de gestor o supervisor. Fechas visibles en UTC; el detalle de una fila permite leer campos completos sin la limitación de ancho de su columna.
- El valor de coincidencia de dictaminación se toma de la validación guardada; si no existe se informa por separado. No se infiere a partir de que dos textos se parezcan.

## Segundo motor: separación de evidencias

Se leen el runtime especializado, la propuesta, la traza, los recibos de operaciones y el formato `rows[].item` / `specialist_proof` del piloto. Se separan ejecución registrada, propuesta, consumo, decisión normativa, cambios y acreditación. No se carga MiniLM, Whisper ni la cabeza incremental para generar un reporte.

El formato con `source_lineage_verified=false`, `trace_input_matches=false` y `LEGACY_SOURCE_REPRESENTATION_MISMATCH_IDENTIFIED` permanece sin acreditación. No se convierte retrospectivamente en inferencia válida. Un JSON diagnóstico sin evaluación no se importa como una llamada calificada.

La normalización monetaria, la identidad de los modelos, el linaje de entrada y los controles normativos del producto no se modificaron. Los candidatos de revisión exportados continúan con `ground_truth=null`, `training_eligible=false` e independencia desconocida. No se entrena con etiquetas automáticas.

## Exportaciones y visualización

La misma pestaña productiva Reportes contiene resumen, filtros, supervisores, gestores, dictaminación, histórico, errores recurrentes, REVISAR, graves, cobertura y fuentes. Fondo claro, tarjetas blancas, selección morada y acciones azules. No se ha reestilizado el resto de la aplicación.

Se generan Excel con auditoría y denominadores; PowerPoint consolidado, general y uno por grupo (Lucía/Daniela, Jovany e Isabel por defecto); Word por gestor y PDF de una página por gestor. Las presentaciones no incluyen detalle técnico de Whisper ni transcripciones/datos financieros. Las evidencias completas permanecen en los reportes privados de auditoría.

Capturas en `capturas/`: **vista real ejecutada en Linux con datos sintéticos**, ventanas de 1900×1040 y 1340×730 dentro de un escritorio 1920×1080. El aviso DEMO y la plataforma permanecen visibles. No equivalen a una nueva aceptación física en Windows 11.

## Reproducción

Usar el entorno existente del producto. No descargar pesos ni entrenar.

```text
python -m pytest -q tests/test_r78_historical_reports.py tests/test_r78_report_statistics.py tests/test_r78_historical_reports_ui.py tests/test_r78_application_identity.py tests/test_r78_report_update_package.py
```

Desde la raíz del repositorio, con rutas privadas nuevas fuera del checkout:

```text
python validacion/r78-reportes-20261221/comparar_indicadores.py --output RUTA_PRIVADA/comparativo
python validacion/r78-reportes-20261221/demostrar.py --output RUTA_PRIVADA/demo --screenshots
python validacion/r78-reportes-20261221/verificar_alcance.py --output RUTA_PRIVADA/alcance.json
python validacion/r78-pipeline/regresion.py --root RUTA_REPOSITORIO --output RUTA_PRIVADA/regresion --workers 4
```

La demostración usa 32 llamadas sintéticas, 64 evaluaciones, 16 gestores y dos versiones; se solicita un archivo repetido para probar la deduplicación. Abre Excel/PPTX/DOCX con sus lectores y PDF con `pdfinfo`; necesita escritorio y `pdfinfo` para ese control adicional. No representa resultados de clientes.

`comparar_indicadores.py` conserva los resultados de seis registros sintéticos y compara el servicio anterior de `0c03f6a` con el actual. Resultado anterior: promedio 76.67 / tres concluyentes; actual: 70 / dos concluyentes. Se excluye un registro con clasificaciones internas contradictorias. Hostilidad ausente: antes 0, ahora NO DISPONIBLE. Esto demuestra corrección del cálculo, **no mejora de calidad de llamadas**.

El lector histórico heredado interpreta las fechas sin zona horaria como UTC convencional. Esa representación no acredita la zona horaria real del sistema de origen; debe comprobarse en la auditoría del checkpoint antes de certificar una cronología entre entornos. Las fechas y archivos originales no se reescriben.

## Actualización en Windows 11

Seguir [LEEME_WINDOWS11.md](LEEME_WINDOWS11.md). El archivo de inicio es **ACTUALIZAR_CARPETA_PRUEBAS.cmd**. Seleccionar la carpeta de pruebas Python existente; nunca la instalación habitual ni un EXE. El paquete verifica la base completa y solo reemplaza diez archivos de Reportes/identidad. Guarda respaldo del código; modelos, datos, checkpoints y rúbrica permanecen intactos. Luego se usa el mismo iniciador de MRS.

La identidad generada permite comprobar las fuentes sin Git. SHA-256 transporta integridad del paquete y las fuentes; no pretende acreditar una firma histórica externa. El manifiesto identifica exactamente el commit empaquetado. Una carpeta mezclada o alterada no se presenta como ese commit.

## Pendientes reales

1. El checkpoint privado de las 544 llamadas referido por la usuaria no se adjuntó a esta petición. No se atribuyen causas a sus 371 REVISAR, ni se confirman sus 18 graves o su hostilidad cero. Debe importarse privadamente en la carpeta actualizada para obtener ese desglose.
2. Los siete fallos de linaje comunicados por la usuaria son contexto real reconocido; esta entrega prueba compatibilidad con ese formato, no vuelve a ejecutar aquellos siete audios/modelos.
3. Auditoría humana/acústica pendiente para hipótesis graves, correcciones y casos sin evidencia. Los campos ausentes no se reconstruyen por inferencia del reporte.
4. Aceptación visual/operativa física de esta actualización en Windows 11 pendiente. Windows Server prueba contratos de plataforma, no aceptación física.
5. No se aporta una nueva medición de 500 audios / ocho horas. Un reporte de evaluaciones guardadas no mide rendimiento de transcripción.
6. No se modifica la semántica del verificador especializado de notas ni se afirma resolver sus límites previos. Se preservan el motor, los pesos, los controles ARCO/privacidad y la negociación fuera de plazo.
7. No se fusiona el PR #7 ni se genera instalador definitivo.

Los resultados numéricos de las pruebas, el commit empaquetado, los hashes y la aplicación real del ZIP figuran en `EVIDENCIA_CIERRE.json` y los archivos de evidencia asociados.
