# r78 — integración del especialista en la ruta productiva

Actualización posterior de lote, notas y conciliación: [LOTE_NOTAS_CONCILIACION.md](LOTE_NOTAS_CONCILIACION.md).
Esta captura conserva los resultados y límites de su revisión original.

Continuación del Issue #6 y PR #7, desde `muse/r77-integracion-efectiva`, en la
misma rama nueva `codex/r78-pipeline-evidencias`. No hay otra versión, modelos
modificados, entrenamiento, instalador ni fusión. Este informe actualiza las
brechas documentadas en `CIERRE_OPERATIVO.md`; no borra su evidencia histórica.

## Cambios comprobables

| Error estructural | Resultado actual | Evidencia |
|---|---|---|
| El lote no suministraba observaciones al adaptador | `AnalyticsService.analyze_transcription` ejecuta el especialista local configurado; alcanza lote, vista individual, recuperación de JSON y reanálisis | `test_common_analysis_executes_and_records_source_bound_specialist`; `test_batch_checkpoint_excel_and_copy_use_current_learned_metadata` |
| Intérprete mantenido fuera del producto | El mismo intérprete, memoria y privacidad viven en `app/conversation_core/sequential`; los módulos de validación son compatibilidad, no otra implementación | `test_packaged_runtime_import_has_no_validation_dependency`; comparación AST de los cuerpos migrados |
| Activar o cambiar configuración conservaba dictámenes anteriores | Identidad local en el sello del lote; se recalifica sin volver a transcribir y se conserva el checkpoint anterior | `test_enabling_specialist_regrades_completed_batch_without_new_asr` |
| Fallo al cargar un especialista configurado podía ocultarse con otro resultado | Error técnico explícito antes de guardar/copiar una aprobación; nunca descarga ni sustituye pesos | `test_configured_missing_model_raises_technical_error_not_fallback`; `test_missing_configured_model_does_not_copy_a_fallback_approval` |
| La puerta final del lote podía añadir controles sin actualizar la traza aprendida | La misma puerta sincroniza calidad, score, hallazgos pendientes y dictamen normativo en la traza; no altera citas | `test_later_product_gate_updates_trace_without_rewriting_evidence` |
| El pase de interpretación podía reemplazar el puntaje con otro contexto | Solo aporta comprensión; el puntaje sigue siendo el calculado con el contexto operativo real | `test_source_pass_cannot_replace_actual_rubric_score` |
| Se descartaba una contradicción aprendida al rechazar una promoción positiva | La evidencia negativa vinculada a la fuente llega a revisión financiera, sin crear penalización o falta grave por modelo | Pruebas de contradicción vinculada y de rechazo de índices no vinculados |
| Una propuesta podía sobrescribir comprensión respaldada por confirmación humana vigente | Se conservan campos revisados por los validadores MRS actuales; la propuesta queda sin autoridad sobre ellos. Las alertas de seguridad independientes no se eliminan | Pruebas de prioridad humana por finanzas, importe, parentesco y recado; marcador no validado no bloquea aprendizaje |
| Hueco entre ASR y final del archivo aparecía como revisión/acreditación de silencio | Diagnóstico `HUECO ASR FINAL - RESPONSABLE NO DETERMINADO`, con `gap_is_acoustic_confirmation=False`; se conservan las condiciones originales de revisión | Pruebas de hueco aislado y de indicios de abandono; importación de confirmaciones mantiene sus expectativas originales |

La migración conserva los cuerpos de resolución, memoria y privacidad; no
cambia la arquitectura MiniLM384/Sequential64/Relation192, los campos, márgenes,
ponderaciones o pesos entrenados. Los manifiestos públicos de identidad son los
mismos. El paquete no importa código de entrenamiento ni depende de la carpeta
`validacion` para funcionar. Se añadieron sus JSON a la especificación de
empaquetado; **no se compiló ni validó un instalador Windows**.

## Activación con los modelos existentes

Antes de abrir MRS, configurar una de estas variables con una carpeta local ya
entrenada y verificada:

```powershell
$env:MRS_CONVERSATIONAL_MODELS = "C:\ruta\privada\models"
# Alternativa compatible con las herramientas existentes:
# $env:MRS_R76_PRIVADO = "C:\ruta\privada"
```

No se crea otra interfaz ni se copian modelos. Se usan los archivos originales
de `mini` e `incremental/real01`, incluida su privacidad/reconstrucción cuando
corresponda. El detector comprueba las identidades y conserva su esquema.
`estado.npz` no es necesario para inferir y no se regenera.

Estados distintos, visibles en el metadata privado:

- `NOT_CONFIGURED`: ruta normativa anterior; **no acredita aprendizaje activo**.
- `EXECUTED`: el especialista configurado fue ejecutado y su traza queda ligada
  al texto, modelo y puerta normativa final.
- `SKIPPED_NO_TEXT`: preserva la validación original de ASR vacío/sin voz;
  no inventa texto, silencio confirmado ni una inferencia.
- Configurado pero ausente/incompatible: `LearnedRuntimeUnavailable`; el lote
  registra `ERROR` técnico, sin copia aprobada alternativa. No se cuenta como
  una mejora por reducción de REVISAR.

El detector se reutiliza dentro del proceso y se vuelve a validar si cambia su
identidad local. No se escriben pesos. Las lecturas técnicas de archivos y la
inferencia son completamente locales.

## Datos y autoridad

La interpretación recibe texto/segmentos y contexto operativo permitido. No
recibe nombre del archivo, nota del gestor, estatus Excel, dictamen guardado ni
resultado esperado. La calificación conserva el contexto real y los bloqueos de
MRS. Los índices, citas, SHA, rol estimado, privacidad, resolución y decisión
normativa se guardan en `analytics_metadata.learned_conversation`, compartido
con checkpoint y reporte. `normative_status` identifica el estatus normativo;
la propuesta no consumida conserva su origen como interpretación del modelo.

Las confirmaciones humanas solo se priorizan cuando los validadores actuales
las han vinculado y acreditado para esa fuente. Un marcador no validado no es
verdad humana. Una alerta de privacidad aprendida sigue siendo revisión, no
confirmación de PEN003. Las penalizaciones no se eliminan manteniendo un total
inconsistente, y una aceptación no valida fechas fuera de política.

Hay un pase normativo auxiliar sobre la fuente para evitar dependencia de
etiquetas. No sustituye el puntaje del pase productivo: son dos pases en total
cuando el especialista está activo. Su costo se incluye en
`local_learned_runtime.seconds`, `analysis_stage_seconds.local_specialist` y el
tiempo real de análisis del lote. Esto no demuestra rendimiento 500/8 h.

## Validación y límites

La regresión completa de la integración se ejecutó con fuentes congeladas en
`b213028`: 4,067 aprobadas, 27 omitidas, cero fallos/errores, 4,094 pruebas.
La prioridad humana, la propagación de contradicciones y la elegibilidad de ASR vacío se añadieron después y se verificaron mediante **56 pruebas dirigidas**
sobre la revisión final. El JSON de resultados conserva ambos alcances y sus
revisiones; no atribuye una prueba a código distinto del ejecutado.

Los recorridos configurados usan un doble explícito de backend para comprobar
transporte, guardas, consistencia, copias y almacenamiento. **No son inferencias
reales del especialista ni evidencia de precisión semántica o generalización.**
El test del paquete importa desde un directorio ajeno al repositorio, sin
módulos de validación. El lector real del modelo sigue pendiente de los activos
locales en esta instancia.

También se ejecutan los contratos comparables r76/r77/r78 y la comprobación de
requisitos del comparador real sobre las mismas 737 entradas. Se mantienen
faltantes `tokenizer.json`, MiniLM ONNX, `version.json` y `hechos.int8.onnx`; por
ello se reporta `BLOCKED_MISSING_MODELS`, cero inferencias reales comparadas y
métricas humanas no disponibles. No se repite la búsqueda de activos perdidos,
no se descarga ni reentrena, no se usa RESERVED_TEST para ajustar y no se modifica
ninguna referencia. La prueba de página Playwright de la validación histórica
no se ejecuta por dependencia ausente; no se cambió esa interfaz.

Pendientes independientes de esta integración:

- Adjudicación humana e inferencia real de las 737; precisión de convenio,
  compromisos falsos y falsas aprobaciones.
- Dictaminación aprendida completa de parcialidades/reestructuras: el adaptador
  financiero tipado conserva revisión cuando no puede validar multiparte.
- Conciliación semántica de falsos descuentos por intento de negociación.
- Notas del gestor contra audio en el lote estándar; no se activa otro modelo
  generativo como sustituto del especialista.
- Identificación física de quién desconecta; una frase o hueco ASR no la prueba.
- Medición homogénea de la corrida real de 50 y del lote de 500/8 h, con audios,
  Whisper y checkpoints actuales. Los tiempos de pytest no son ese benchmark.

El PR permanece borrador y no se fusiona hasta demostrar los criterios
operativos con datos reales. Los resultados privados incluyen JSON, Excel,
registros y hashes; los públicos contienen código y agregados anónimos.
