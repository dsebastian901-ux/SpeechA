# r78 — aprendizaje en lote, notas y conciliación

Continuación del Issue #6 en el PR #7, rama `codex/r78-pipeline-evidencias`,
base `muse/r77-integracion-efectiva`. No se crea una versión, se reentrena,
se descarga un modelo, se modifica una referencia reservada o se genera instalador.

## Ruta productiva y desconexión revisada

`BatchService.process_all` utiliza `AnalyticsService.analyze_transcription`
tanto para ASR nuevo como para JSON existente y después de recuperación de
contexto. Esa entrada común llama a `local_learned_runtime.apply_configured`.
El proveedor carga **el Detector existente**, ejecuta `interpreter.run`, y este
llama a `learned_quality.integrate` antes de la puerta normativa compartida.
No depende de que un consumidor externo suministre `learned_observations`.
Ese parámetro continúa disponible para compatibilidad; pasar una observación
vacía desde BatchService no habría activado ningún aprendizaje.

En este cierre se conectan al mismo resultado productivo la comprobación
existente de notas y la reevaluación de una penalización contradictoria con
una oferta observada. La nota, score, dictamen, evidencia y estado real del
especialista llegan al checkpoint y al Excel. La fuente ASR y el audio no se
reescriben. La configuración explícita es la documentada en
[INTEGRACION_PRODUCTIVA.md](INTEGRACION_PRODUCTIVA.md).

El lote sin configuración conserva `NOT_CONFIGURED`, nunca aprendizaje
acreditado. Un modelo configurado incompleto da ERROR técnico sin copia
aprobada alternativa. ASR vacío informa `SKIPPED_NO_TEXT`. `EXECUTED` exige
haber recorrido el detector; las pruebas que lo sustituyen identifican su
modelo como doble de prueba, no como modelo entrenado validado.

## Cambios y evidencia

| Aspecto | Cambio o estado | Prueba / límite |
|---|---|---|
| Participación del aprendizaje | Las observaciones del especialista llegan a la interpretación y a la misma evaluación normativa en el lote estándar | `test_standard_batch_relation_note_reconciliation_checkpoint_copy_and_excel`, con variantes ASR nuevo y JSON existente |
| Penalizaciones y puntaje | Una oferta actual, atribuida al gestor y vinculada por SHA, índice y cita permite a la **misma rúbrica** reevaluar `PEN_SIN_INTENTO_NEGOCIACION`; se sustituyen juntos score, penalizaciones, observaciones y decisión | `test_real_rubric_reconciles_attempt_penalty_and_score_without_second_inference`; aquí «real rubric» es ejecución del código real de rúbrica, no inferencia real del modelo |
| Evidencia inválida | No corrige el descuento una cita inventada, otra fuente, índice inválido, pago pasado, hablante diferente, negación, evento disputado/citado, canal o comprobante | Diez variantes `test_invalid_offer_cannot_refund_penalty` |
| Obligaciones de convenio | Una aceptación aprendida conserva CONVENIO, pero no permite aprobar si la rúbrica todavía no evaluó comprobante y lugares de pago | `test_new_learned_agreement_requires_existing_rubric_applicability`; no inventa descuentos |
| Controles independientes | Una corrección de intento no acredita compromiso ni autoriza ignorar privacidad, ARCO, fechas inválidas o penalizaciones invalidantes | `test_reconciliation_never_bypasses_independent_normative_gate`; suites existentes completas |
| Notas del gestor | Lee solo columnas explícitas de nota en la fila ya relacionada; llama al comprobador literal existente `sequential.interpreter.notes` **después** de congelar interpretación; persiste citas, origen y SHA | Pruebas de nota, columnas ambiguas y exportación; no recibe autoridad de calificación |
| Notas sin especialista | Reporta `SPECIALIST_NOT_EXECUTED`; no presenta una coincidencia normativa como verificación semántica | `test_missing_model_is_not_reported_as_note_verification` |
| Parcialidades | No aplana un calendario multiparte ya confirmado ni borra su excepción de plazo con una propuesta simplificada | `test_existing_accepted_multipart_schedule_is_not_flattened_or_window_erased` |
| Reestructuras | Conserva los validadores actuales y sus campos; no infiere autorización ni convierte mensualidades históricas en pagos o convenios nuevos | Regresiones existentes `test_consolidated_dictamination_r65.py`, `test_distributed_schedule_r68.py` y suites de resolución financiera |
| Finalización | El hueco ASR aislado ya se describe como `HUECO ASR FINAL - RESPONSABLE NO DETERMINADO`; no exige revisión por una etiqueta contradictoria. Indicios reales de abandono/devolución conservan revisión | `test_estimated_asr_gap_does_not_claim_disconnection_or_add_a_penalty`, `test_gap_with_existing_abandonment_evidence_retains_review` |
| Reglas / puntos | Solo se agrega un hecho de intento vinculado a fuente; la rúbrica restante es idéntica al AST de `70fe310`, incluidos puntos y condiciones normativas | `test_rubric_only_adds_source_bound_attempt_fact_and_keeps_all_rules_and_points` |

La conciliación no resta un elemento de la lista conservando un puntaje viejo,
ni suma 15 manualmente. Reejecuta `analyze_transcription` sin nueva inferencia,
con la evidencia de intento validada, y consume los mismos eventos ya obtenidos
para la decisión final. Conserva auditoría before/after, citas e índices.
El caso sintético de transporte pasa de 85 a 100 por la aplicación de la misma
regla de 15 puntos; **no es una mejora medida en llamadas reales**.
No hay conciliación genérica que retire otras penalizaciones por una etiqueta
predicha o por lo escrito en la nota.

La reevaluación se realiza solo si existe el descuento y una oferta elegible;
los demás casos mantienen sus penalizaciones. No sobrescribe hechos humanos
validados. Los tiempos contabilizan el pase adicional cuando corresponde:
dos evaluaciones completas de rúbrica con especialista y tres si es necesaria
la conciliación, sin volver a inferir eventos por esa conciliación. No se presenta ese costo como
un benchmark de audio.

## Alcance de notas y negociación que sigue pendiente

La comprobación productiva de notas es **literal/contextual sobre la
transcripción y los eventos existentes**. Sus salidas son
`REQUIERE_VALIDACION`, `SIN_NOTA`, `NO_NOTE`, columnas ambiguas o especialista
no ejecutado. Una cita localizada no certifica que la afirmación sea verdadera.
Los resultados mantienen `classification_authority=False`, `audio_verified=False`
y `semantic_validation_complete=False`. No se activa el antiguo verificador
generativo ni se sustituye MiniLM o el especialista.

Queda pendiente demostrar la exactitud de esa tarea con notas adjudicadas y
audio original: no hay escucha acústica ni certificación humana por este
comprobador. Una discrepancia propuesta se conserva para revisión del operador;
no introduce una nueva penalización o regla de aprobación.

El Excel incorpora estado/modelo del especialista, estado y evidencia de nota,
conciliación de penalizaciones y copia de los campos de validación financiera.
Las parcialidades continúan pasando por `accepted_schedule`,
`installment_validation`, `installment_window` y `unresolved_accepted_plan` del
motor actual. Una propuesta aprendida multiparte cuyo calendario no puede
validarse sigue pendiente; no se declara completada la promoción de nuevos
planes multiparte ni una autorización de reestructura. Aceptar fechas fuera
de la política no deja sin efecto la falla grave vigente.

## Validación reproducible

Fuentes productivas congeladas en `bdf035a`. Las pruebas dirigidas y de
compatibilidad terminaron con **212 aprobadas, cero omitidas y cero fallos**;
incluyen los recorridos productivos y las regresiones existentes de exportación,
ARCO y espera. La regresión completa terminó con **4,099 aprobadas, 27 omitidas y cero fallos/errores**; sus
contadores finales se conservan en [LOTE_NOTAS_CONCILIACION.json](LOTE_NOTAS_CONCILIACION.json).
Los grupos se solapan; no sumar las dirigidas a la suite completa.

```bash
cd proyecto/MRS_Speech_Analytics_v3.6.19_Revision
python -m pytest -q tests/test_r78_batch_evidence.py \
  tests/test_r78_product_runtime.py tests/test_r78_learned_quality.py
# Desde la raíz, con la misma revisión y dependencias:
python validacion/r78-pipeline/regresion.py --root "$PWD" \
  --output /ruta/privada/fuera-del-checkout --workers 4
```

Las pruebas de entrada del lote usan **dobles explícitos de ASR y del detector**,
texto sintético y un archivo marcador, no audios reales. Sí ejecutan los servicios
reales de relación Excel, análisis, rúbrica, memoria, decisión, checkpoint,
clasificación/copia y exportación. No demuestran precisión, diarización,
generalización, falsos aprobados o rendimiento con el modelo entrenado.

La comprobación de archivos de esta ejecución sigue bloqueada por:

- `mini/tokenizer.json`
- `mini/model_quint8_avx2.onnx`
- `incremental/real01/version.json`
- `incremental/real01/hechos.int8.onnx`

`estado.npz` es opcional para inferencia. No se ejecutó una inferencia real,
no se fabricó ningún resultado de las 737 y no se acredita el objetivo de
500 audios en ocho horas. No se han buscado de nuevo los activos perdidos,
descargado pesos ni enviado datos de clientes a servicios externos.

El PR sigue abierto y borrador. No se fusiona ni se genera instalador.
Los archivos completos de pruebas, hashes y Excel descargables permanecen
fuera de GitHub; se publican solo código, este informe y agregados anónimos.
