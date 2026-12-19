# r78 · Integración y reportes históricos

Código funcional en el mismo PR #7. No se modifica ningún peso entrenado, punto
de la rúbrica, control de privacidad, negociación, ARCO o falla grave. No se crea
otra versión ni se fusiona el PR.

## Especialista y piloto

Se comprobó una causa estructural reproducible de falsos negativos de
acreditación: el núcleo recibe el texto con la normalización monetaria ASR ya
existente y el verificador anterior comparaba su SHA con el texto crudo de
Whisper. Ejemplo sintético: `7.2000 pesos` → `7,200 pesos`. Antes, una ejecución
correcta podía fallar `executed_and_source_bound` por esa diferencia.

Ahora se conservan SHA del texto original, SHA del texto efectivo, identidad de
la transformación existente y SHA del módulo fuente con finales LF. En una
aplicación PyInstaller se obtiene del manifiesto del motor ya validado: no se
requiere inspeccionar fuentes ausentes dentro del ejecutable. Se acepta exclusivamente
IDENTITY o la transformación monetaria exacta; cambios arbitrarios, negaciones
alteradas o SHA distintos no se acreditan. No se reescribe Whisper para hacer
coincidir un resultado esperado.

Las sesiones reales ONNX se observan mediante delegación, sin sustituir sus
predicciones. Cada inferencia guarda llamadas correctas/fallidas y tiempo de
MiniLM, cabeza especializada y privacidad cuando existe. El recibo está aislado
por contexto de ejecución, identifica el modelo y vincula el texto de entrada.
El piloto requiere operaciones correctas tanto del codificador como de la cabeza,
además del modelo y la fuente correspondientes. Una etiqueta EXECUTED sola no
basta. Las pruebas con dobles no se presentan como inferencias entrenadas.

Por llamada se separan ejecución, propuesta, consumo de evidencia, puerta
normativa y modificación efectiva de calidad/puntaje. La conciliación existente
vuelve a ejecutar la rúbrica para un intento de negociación acreditado; no
elimina penalizaciones conservando un puntaje viejo. Un convenio aprendido no
omite sus obligaciones de fechas, importes, lugares de pago y seguridad. Las
relecturas focales siguen dependiendo de incertidumbre pertinente del producto;
no se pide otra escucha únicamente por cambiar la representación de un importe.

`diagnosticar.py` examina un resultado existente sin retranscribir ni ejecutar
modelos. No acredita inferencias nuevas ni corrige automáticamente etiquetas.

**Límite:** no se recibieron `r78/resultado.json` ni `RESUMEN.json` de la ejecución
real de Windows reportada por la usuaria. No es posible asignar esta causa a sus
siete llamadas ni afirmar que las veinte están acreditadas. Texto ASR vacío,
fallo ONNX, identidad distinta y fuente no vinculada conservan diagnósticos
separados y no se convierten en aprobaciones. Tampoco se inventa precisión o
comparativo de las 737 llamadas sin los archivos y referencias necesarios.

## Pestaña Reportes

La aplicación conserva «Proyecto actual» e incorpora «Histórico de llamadas»:
General, Supervisores, Gestores, Dictaminación, Histórico, REVISAR y Fuentes.
Carga y exportación en hilos de trabajo; tablas paginadas de 200 filas. Se acepta
JSON incrementalmente, sin un límite global de 128 MB ni cargar toda la
transcripción en la tabla. Cada elemento está limitado a 64 MiB y se rechazan
JSON duplicados/incompletos y valores no finitos. Cancelación explícita.

Se preservan evaluaciones históricas y se cuentan llamadas únicas por identidad
registrada, sin fusionar por semejanza de transcripción. Copias idénticas no
inflan indicadores. Identidad insuficiente conserva registros y advertencia.
La cronología usa fechas registradas de evaluación, nunca la fecha del archivo
copiado. Empates contradictorios o fechas faltantes no acreditan una evolución
segura y se excluyen del promedio concluyente.

REVISAR, pendientes, errores y conflictos críticos no se presentan como calidad
concluyente. Las fallas graves conservan su puntaje original de rúbrica; no se
transforman en cero para modificar promedios. Se separan etiquetas corregidas,
excepciones, aprobaciones sin etiquetar, fallas mínimas y errores técnicos.
Aprobación con falla crítica guardada genera un indicador de contradicción sin
cambiar la clasificación de origen. Las estadísticas no son una nueva auditoría
acústica ni verifican por sí solas falsos aprobados.

Filtros: mora, gestor, supervisor, periodo. Grupos configurables: Lucía y Daniela
juntas por defecto; Isabel y Jovany separadas. Gráficas de promedio y evolución
por checkpoints; seleccione una persona mediante filtros. Los cambios automáticos
no equivalen a mejoras verificadas. La población de cada checkpoint puede variar.

Exportaciones: Excel de 16 hojas con detalle, histórico, errores/evidencia, CCC,
fuentes, errores recurrentes, prioridades y advertencias; PowerPoint general y por supervisor con gráficas;
Word individual y PDF de una página por gestor. Presentaciones sin texto técnico
de Whisper ni transcripciones/tarjetas. Los archivos detallados son privados.
Cada entrega incluye manifiesto de integridad. Los motivos históricos se leen de
la evaluación guardada; no se recalcula el motivo sobre textos antiguos.

No se localizaron los análisis originales por gestor/supervisor de noviembre y
diciembre de 2026. Se requieren esos Word/PowerPoint/Excel para contrastar formato
y contenido. No se afirma que se consultaron.

## Bradescard

Se conserva el catálogo oficial de trece denominaciones y los cinco estatus.
Conforme a la instrucción posterior de cierre, tanto investigación obligatoria
como captura se limitan a NEGATIVA DE PAGO, NO DEFINE FECHA DE PAGO y CONVENIO
INCUMPLIDO. CONVENIO, ALEGA PAGO y ACLARACION no adquieren esa obligación.
Se mantienen fecha mínima 19/dic/2026, activación confirmada en CCC, instantánea y
versión de política, ausencia de sanción antes de oportunidad, evidencia
atribuida y NO LO INFORMÓ condicionado a pregunta y respuesta no concreta.
No hay puntos nuevos; el parámetro permanece pendiente de autorización.

## Historial disponible

Se auditó únicamente la metadata automática del corpus heredado: 7,402 registros,
9,292 evaluaciones referidas a 32 fuentes; 1,645 registros con varias evaluaciones
y 536 con resultados de calidad distintos. No se leyó el texto para ajustar
reglas, no se alteraron particiones ni se entrenó. No están disponibles aquí los
32 checkpoints originales completos. Sus referencias no los sustituyen.

Los candidatos de revisión guardan sugerencia separada de `ground_truth: null`,
`training_eligible: false`, confirmación humana ausente e historial
`UNKNOWN_NOT_INDEPENDENT`. Ninguna etiqueta automática se convierte en verdad
humana ni en evidencia de generalización independiente.

## Reproducibilidad

Desde la raíz, con las dependencias locales existentes:

```text
python validacion/r78-pipeline/regresion.py --root RUTA_REPOSITORIO --output CARPETA_PRIVADA_NUEVA --workers 4
python -m pytest proyecto/MRS_Speech_Analytics_v3.6.19_Revision/tests/test_r78_historical_reports.py
python -m pytest proyecto/MRS_Speech_Analytics_v3.6.19_Revision/tests/test_r78_historical_reports_ui.py
python proyecto/MRS_Speech_Analytics_v3.6.19_Revision/tools/audit_historical_archive.py CORPUS_PRIVADO.zip --output AUDITORIA_PRIVADA.json
```

El test de interfaz necesita un display real; se omite si no existe. En Cloud se
renderizó Tk/Xorg sobre Linux, sin declararlo Windows. Las capturas y documentos
DEMO son sintéticos y están identificados; prueban interfaces y formatos, no
capacidad semántica. El grafo ONNX Identity de prueba comprueba únicamente la
delegación y los contadores de sesiones; no representa el modelo entrenado.

El paquete ZIP de validación fija r77 y r78 por commit, comprueba cada entrada y
conserva el preflight de modelos y la ejecución offline aislada. No es un
instalador ni contiene pesos, audios, checkpoints o información de clientes.
La receta Windows incluye python-pptx y el catálogo oficial CCC, y el preflight
comprueba la dependencia de PowerPoint. No se declara compilación/instalación
nativa ni aceptación operativa sin ejecutarlas. El objetivo 500 audios/8 horas
sigue sin acreditarse con las mediciones de reportes.

Prueba reproducible de importación grande (contenido **sintético**, no audios):

```text
python validacion/r78-cierre-integral/benchmark_reportes.py --output CARPETA_PRIVADA_NUEVA --count 12000
```

El resultado incluye tamaño, tiempos, conteos y memoria máxima en plataformas
que ofrecen `resource`. No equivale a velocidad de Whisper ni del especialista.

Para reproducir los documentos DEMO y, con display, capturar la pestaña existente:

```text
python validacion/r78-cierre-integral/demostrar_reportes.py --output CARPETA_PRIVADA_NUEVA --screenshots
```

El contenido DEMO no contiene predicciones ni resultados de llamadas reales.

La evidencia propuesta se informa separada de la consumida. También se distinguen
campos interpretativos actualizados, alertas de privacidad propagadas, evidencia
de intento y rúbrica reejecutada. Un cambio final de calidad puede incluir
contexto, duración y CCC: un contador de inferencias no demuestra por sí solo
que el especialista causó una mejora. El piloto no anuncia esa causalidad.

El reporte individual conserva evidencia normativa y tiempos guardados. PowerPoint
separa aciertos reportados, prioridades y evolución por supervisor, sin incluir
transcripciones. Los incrementos/descensos de puntaje automático se diferencian
de mejoras verificadas. El histórico se agrega por fuente en una sola pasada
para evitar recorrer todas las evaluaciones una vez por checkpoint.

En CI Windows Server se corrigieron dos expectativas de pruebas, sin relajar el
producto: (1) la procedencia histórica se verifica contra los bytes del blob Git
fijado, porque el checkout Windows convierte LF a CRLF; los SHA de pesos binarios
no cambian; (2) el controlador del piloto debe rechazar Windows Server anterior
a build 22000 antes de crear una ejecución, conservando el requisito de Windows
11. Ese rechazo no se etiqueta como una ejecución real de veinte llamadas.

La identidad de la normalización también funciona sin fuentes `.py` en una
aplicación PyInstaller: usa el manifiesto comprobado del motor. Ausencia,
alteración o huella faltante impiden acreditación; no se sustituye el valor por
una constante ni se desactiva la comprobación.

La ejecución Windows detectó además una incompatibilidad de codificación en
subprocesos aislados: `-I` ignora PYTHONUTF8 y el hijo emitía CP1252 mientras la
prueba leía UTF-8. Los lanzadores y trabajadores ahora fijan `-X utf8`, y las
pruebas decodifican UTF-8 estrictamente. No se reemplazan caracteres inválidos ni
se cambian transcripciones, hashes de modelos o resultados esperados de llamadas.
