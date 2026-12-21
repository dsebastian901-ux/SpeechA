# Ablación segundo motor + recuperación de REVISAR (r78, segunda etapa)

Alcance: auditoría local con casos **sintéticos etiquetados** (sin datos
sensibles, sin audio real). No se publicaron cambios, no se tocaron reglas
Bradescard ni ponderaciones. Código:
`app/services/ablation_review.py`; pruebas:
`tests/test_ablation_review_r78.py` (26/26 en la corrida de esta etapa).

## 1. Qué interpreta el motor conversacional y qué no es keywords

Inspección de `app/conversation_core/sequential/interpreter.py`,
`sequential/memory.py`, `sequential/financial_memory.py`,
`conversation_core/resolution.py`, `conversation_core/specialized.py` y del
motor normativo (`app/services/quality_decision.py`,
`classification_policy.py`, `audit_context.py`).

**Segundo motor (conversacional), independiente del normativo:**

- El detector (`sequential/detector.py` + `specialized.py`) es un modelo
  local supervisado: embeddings MiniLM por unidad de texto (384 dims) +
  cabeza ONNX int8 que predice, por segmento, los campos semánticos del
  contrato `sequential/contract.FIELDS` (actor, intención, acción, tiempo,
  condición, aceptación, negación) con márgenes entre clases. **No es una
  lista de keywords**: la decisión por segmento sale del modelo; las regex
  que existen aguas abajo extraen *slots literales* (importes/fechas citados
  con offsets) y marcos de evidencia, no la intención.
- `interpreter.interpret` re-ejecuta la cabeza con el antecedente vivo
  (oferta pendiente) para resolver respuestas elípticas («sí», «ese importe»)
  incluso tras interrupciones, suspende/retoma planes por cambio de
  interlocutor y marca eventos disputados cuando la evidencia contradice.
- `memory.reconstruct` mantiene un libro de planes por voz: propuesta,
  términos complementarios dentro del mismo intercambio, condiciones,
  rechazo/revocación, contradicciones pago previo vs negado; nunca hereda
  fecha salvo continuación explícita ni reemplaza en silencio un plan
  aceptado. `financial_memory` registra parcialidades por ordinal, totales
  declarados (verifica, no fabrica), alternativas y conflictos de términos;
  dos fechas para un importe quedan ambiguas a propósito.
- `interpreter.resolve` contrasta decisiones ordenadas con eventos
  semánticos **sin autoridad normativa** (`authority=False`): un compromiso
  firme exige titular + aceptación vinculada a la oferta + importe y fecha
  en el plan + sin condiciones ni conflicto; si hay contradicción, el
  resultado baja a incierto con bloqueadores explícitos
  (`IMPORTE_AUSENTE`, `ACEPTACION_NO_VIGENTE`, etc.).
- `resolution.resolve` (núcleo de hechos) resuelve el resultado cronológico
  sin etiquetas de Excel: términos posteriores no suministran
  retroactivamente una aceptación anterior.
- La nota de gestión **nunca entra** a la interpretación conversacional
  (`conversation_core/notes.py`, `interpreter.notes`): se contrasta después,
  con el resultado ya congelado.

**Motor normativo (autoridad de calidad):** `quality_decision.evaluate_quality`
aplica los 13 grupos de reglas sobre la metadata (dictaminación, recado,
privacidad, interlocutor, tarjeta, ARCO, lugares, amenazas, lenguaje,
hostilidad, quejas, negociación/montos/fechas, clasificación final); el
puntaje nunca sustituye el veredicto y REVISAR es el destino de cualquier
hallazgo `REVIEW` no resuelto. `classification_policy` solo define
vocabulario de resultados/carpetas. `audit_context` describe modalidad y
cobertura sin reglas ni ponderaciones: ausencia de Excel/nota no penaliza,
clasifica causas de REVISAR y resuelve quién cuelga solo con evidencia.

## 2. Ablación (mismos 14 casos sintéticos en las 4 configuraciones)

- **A normativo solo**: motor real `AnalyticsService.analyze_transcription`
  (sin aprendizaje local ni política de estatus, como en
  `interpreter.norm`).
- **B conversacional solo**: memoria real `memory.reconstruct` +
  `financial_memory` sobre eventos etiquetados con el contrato público
  `FIELDS`. **El detector ONNX no se ejecutó**: sus pesos (MiniLM +
  `hechos.int8.onnx`) no están en este checkout; las etiquetas sustituyen
  solo al detector, no al razonamiento. Por eso B no mide calidad del
  detector, mide qué resuelve la memoria dada una lectura semántica correcta.
- **C integración**: contraste A+B con los principios de
  `interpreter.resolve` (contradicción ⇒ REVISAR, sin resolver por mayoría;
  contrapropuesta ≠ negativa; aprobar calidad sigue siendo solo del
  normativo y solo si coincide el resultado).
- **D integración + fragmento**: C + evidencia de fragmento **simulada y
  etiquetada como simulada** (no es audio ni segunda escucha real), solo en
  los 2 casos que la traen.

«Resuelto» = resultado determinado y no REVISAR. «Falsa aprobación» =
aprobar calidad con resultado distinto del esperado, o cuando lo esperado
era FALLA_GRAVE/REVISAR. Tiempos de la corrida de esta etapa (imports
calentados antes de medir; máquina local, casos cortos):

| Configuración | Resueltos | REVISAR | Falsas aprob. | Aciertos vs esperado | ms/caso |
|---|---:|---:|---:|---:|---:|
| A normativo solo | 4/14 | 10 | 0 | 4 | 235.7 |
| B conversacional solo | 11/14 | 3 | 0 | 9 | 1.8 |
| C integración | 11/14 | 3 | 0 | 12 | 237.7 |
| D integración + fragmento **simulado** | 13/14 | 1 | 0 | 14 | 237.7 |

Costo adicional: la memoria conversacional añade ≈2 ms/caso sobre el
normativo (≈0.9 %); el costo dominante sigue siendo el motor normativo.
El fragmento simulado no mide costo acústico real (Whisper focalizado no se
ejecutó).

Detalle por caso (esperado → A / B / C / D):

| Caso | Esperado | A | B | C | D |
|---|---|---|---|---|---|
| convenio_aceptado | CONVENIO | INCIERTO (REVISAR) | CONVENIO | CONVENIO | CONVENIO |
| contrapropuesta_cantidad | CONTRAPROPUESTA | INCIERTO (REVISAR) | CONTRAPROPUESTA | CONTRAPROPUESTA | CONTRAPROPUESTA |
| contrapropuesta_fecha | CONTRAPROPUESTA | INCIERTO (REVISAR) | CONTRAPROPUESTA | CONTRAPROPUESTA | CONTRAPROPUESTA |
| negativa | NEGATIVA | NEGATIVA | NEGATIVA | NEGATIVA | NEGATIVA |
| recado_aceptado | RECADO | RECADO | RECADO | RECADO | RECADO |
| titular_cuelga | TITULAR_CUELGA | INCIERTO (REVISAR) | NEGATIVA | TITULAR_CUELGA | TITULAR_CUELGA |
| gestor_cuelga | GESTOR_CUELGA | INCIERTO (REVISAR) | INCIERTO (REVISAR) | GESTOR_CUELGA | GESTOR_CUELGA |
| cuelga_indeterminado | INDETERMINADO | INCIERTO (REVISAR) | INCIERTO (REVISAR) | INDETERMINADO (REVISAR) | INDETERMINADO (REVISAR) |
| importe_eliptico_contexto | CONVENIO | INCIERTO (REVISAR) | CONVENIO | CONVENIO | CONVENIO |
| fecha_complementaria_contexto | CONVENIO | INCIERTO (REVISAR) | CONVENIO | CONVENIO | CONVENIO |
| importe_ambiguo_sin_contexto | CONVENIO | INCIERTO (REVISAR) | INCIERTO (REVISAR) | INCIERTO (REVISAR) | CONVENIO |
| contradiccion_motores | NEGATIVA | NEGATIVA | CONVENIO | INCIERTO (REVISAR) | NEGATIVA |
| convenio_fuera_de_plazo | CONVENIO | INCIERTO (REVISAR) | CONVENIO | CONVENIO | CONVENIO |
| motivo_no_pago_sondeado | NEGATIVA | NEGATIVA | NEGATIVA | NEGATIVA | NEGATIVA |

Lectura honesta: los guiones sintéticos son mínimos (sin script completo),
así que la *calidad* normativa sale castigada por omisiones de guion; la
métrica comparable aquí es la determinación del resultado, no la aprobación.
A no determina convenio/contrapropuesta en estos textos cortos sin contexto
Excel; B determina el resultado pero no tiene autoridad de calidad ni de
finalización; C conserva lo mejor de ambos sin falsas aprobaciones y deja
en REVISAR exactamente lo que debe: importe ambiguo sin desambiguar,
contradicción entre motores y corte indeterminado.

## 3. Recuperación de REVISAR por causa (`recover_review`)

Implementada en el módulo: solo resuelve con evidencia suficiente
acreditada; si falta, permanece REVISAR (`rules_relaxed=False` siempre).

| Causa | Mecanismo | Automática | Costo | Resultado sin evidencia |
|---|---|---|---|---|
| titular | Identidad expresa + aceptación vinculada a la oferta | Sí | bajo | REVISAR |
| confusión de roles | Roles por área de diálogo + transferencia contabilizada; no forzar una voz | Sí | bajo | REVISAR |
| convenio | Plan completo: importe y fecha únicos, aceptación vinculada, sin condiciones ni contradicciones | Sí | bajo | REVISAR |
| importe | Importe único en oferta aceptada/complemento, o fragmento focalizado acreditado | Sí | bajo/medio | REVISAR |
| fecha | Fecha vinculada al plan aceptado, o fragmento focalizado acreditado | Sí | bajo/medio | REVISAR |
| motivo | Sondeo del gestor + respuesta del titular; nunca supuesto | Sí | bajo | REVISAR |
| negativa | Rechazo expreso del titular vinculado a la propuesta (contrapropuesta no cuenta) | Sí | bajo | REVISAR |
| recado | Propuesta + aceptación expresa posterior del tercero/familiar | Sí | bajo | REVISAR |
| finalización | Solo evidencia explícita de corte/señal técnica/cierre normal | No | medio (fragmento final) | REVISAR |
| contradicción | Reevaluación focalizada del fragmento en disputa; nunca por mayoría | No | medio (fragmento) | REVISAR |

## 4. Negociación

`classify_negotiation` distingue PROPUESTA → CONTRAPROPUESTA (términos
distintos del titular; **no es negativa** ni compromiso) → ACEPTACION_Y_
COMPROMISO / RECHAZO, sobre la secuencia de eventos. Convenio aceptado
fuera de plazo: se evalúa con `grave_date_policy.confirmed_grave_payment_date`
existente; en el caso sintético conserva dictaminación CONVENIO con calidad
FALLA_GRAVE (`AGREEMENT_AFTER_DUE_DATE`), sin aprobar y sin ir a REVISAR.
No se inventó ninguna regla de plazo.

## 5. Quién cuelga

`hangup()` reutiliza `audit_context.hangup_origin`: TITULAR_CUELGA /
GESTOR_CUELGA / CORTE_TECNICO / FINALIZACION_NORMAL solo con evidencia
explícita; en caso contrario INDETERMINADO y el caso queda REVISAR. El
último hablante nunca se usa (`last_speaker_not_used=True`, probado).

## 6. Notas de gestión

Pestaña existente verificada: no hay una hoja dedicada nota-vs-audio; el
reporte de lote ya trae columnas «Validación nota gestor» y «Evidencia nota
gestor» (`batch_report_service.py`, desde `management_note_validation` de
`learned_batch_evidence.verify_note`, que corre tras congelar la
interpretación y sin autoridad de clasificación), y existe la hoja
`CRONOLOGIA_GESTION` (`conversation_timeline.add_timeline_sheet`).
`compare_note()` en el módulo cubre el contraste directo: sin nota ⇒
**SIN NOTA DISPONIBLE, sin penalizar** (coherente con cobertura NO_APLICA);
con nota que afirma un resultado distinto del audio ⇒ discrepancia
documentada con la afirmación localizada como evidencia, sin sanción
inventada y sin autoridad de clasificación; también contrasta el estatus
registrado contra el resultado de audio.

## Limitaciones

- Casos sintéticos cortos y etiquetados a mano: miden integración y
  memoria, **no** precisión del detector ONNX ni del ASR; B parte de
  etiquetas correctas (salvo el caso de contradicción, deliberado).
- Fragmento de D simulado: no prueba escucha focalizada real ni su costo.
- Sin contexto Excel/ventanas reales: la fecha fuera de plazo usa ventana
  ficticia para ejercer la política existente.
- La aprobación de calidad en estos guiones mínimos no es comparable con
  llamadas reales con script completo; 0 falsas aprobaciones aquí no
  garantiza 0 en producción.
- Pendiente para validación real: correr la misma ablación con el detector
  ONNX y audios reales anonimizados en Windows, y fragmento focalizado real
  en los casos que C deje en REVISAR.
