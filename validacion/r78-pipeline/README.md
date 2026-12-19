# r78: integración con evidencia y límites de validación

**Estado vigente:** [POLITICA_Y_BASELINE.md](POLITICA_Y_BASELINE.md).
Antecedente del pipeline: [LOTE_NOTAS_CONCILIACION.md](LOTE_NOTAS_CONCILIACION.md).
Antecedente: [INTEGRACION_PRODUCTIVA.md](INTEGRACION_PRODUCTIVA.md).
El especialista configurado ya se conecta al análisis común del lote y reanálisis;
la validación semántica real continúa bloqueada por archivos. Los informes de
cierre anteriores son capturas históricas con su revisión de código.

Trabajo del [Issue #6](https://github.com/dsebastian901-ux/SpeechA/issues/6), desde
`muse/r77-integracion-efectiva` (`0eef59c`), en
`codex/r78-pipeline-evidencias`. PR sin fusión automática. Sin instalador.

## Errores corregidos y evidencia

| Error estructural | Corrección | Evidencia reproducible |
|---|---|---|
| r77 restablecía negociación `valid=True`, `review_required=False`, `reasons=[]` con cualquier intención y números de eventos | Conserva invalidez, razones y revisión independientes incluso al recibir la salida de la política financiera | `test_unknown_negotiation_errors_not_reset`; contrato `unresolved_negotiation` |
| La privacidad aprendida se calculaba después de calificar | Ledger direccional antes de la puerta, alertas a `privacy_validation`; no confirma PEN003 por modelo | `test_learned_privacy_precedes_gate_without_confirming_pen003`; contrato `privacy_learned_only` |
| Propagación sin comprobar identidad del texto, citas o índices | SHA del texto, offsets literales, índices enteros, coherencia y términos enlazados; ante fallo conserva evaluación original | `test_unbound_evidence_cannot_promote`; contrato `bad_source` |
| Aceptación del marco simple ocultaba un calendario financiero pendiente | Consulta el cierre de la memoria financiera existente antes de declarar FIRME; no cambia ni entrena el modelo | `test_r78_financial_resolution.py` (cinco estados pendientes) |
| Cambio de rol heredaba exenciones de ARCO y guardas de recado | Invalida controles dependientes del rol y conserva el método que activa la guarda de recado; nuevo desconocimiento requiere evaluar ARCO | `test_new_unknown_third_party_cannot_reuse_holder_arco_exemption`; `test_status_update_keeps_message_workflow_guard` |
| Penalización retirada del metadata pero puntaje original conservado | No retira penalizaciones ni modifica su impacto con esta integración; evita puntaje/penalizaciones contradictorios | `test_penalty_and_score_consistent` |
| Helper de calificación mantenido solo en validación | Adaptador en `app/services/learned_quality.py`, puerta normativa existente; `AnalyticsService.integrate_learned_analysis` y entrada opcional `learned_observations` comparten implementación con `integral.run` | `test_product_and_evaluation_share_adapter`; `test_observations_enter_actual_product_analysis_without_model_loader` |
| Sin trazabilidad de lo consumido por calidad | Resultado privado incluye citas, rol estimado, timestamps de segmentos cuando pueden alinearse, SHA, modelo, intérprete, resolución, evaluación normativa y motivos restantes | `integration_trace`, `normative_decision`, `source_sha256` en `project_prediction` |
| Checkpoint enlazado a Excel no trasladaba contexto al audio con otro nombre | ID explícito y único, puente al nombre real del checkpoint; duplicados y contradicciones se declaran ambiguos | `VerifiedCheckpointBridgeTest`; `test_r78_excel_relation.py` |
| Duraciones negativas se ocultaban como desconocidas | Solo 0/None del contenedor histórico representan desconocido; NaN, infinito y negativos llegan a INVALID_DURATION | `test_invalid_real_duration_not_hidden` |

No se tocan `quality_decision.py`, `grave_date_policy.py`, reglas, matriz,
ponderaciones, parámetros, umbrales del modelo ni archivos entrenados.
No se usan `RESERVED_TEST`, adjudicaciones ni etiquetas históricas para ajustar.
Los fixtures de contrato son artificiales y **no son evidencia de comprensión
semántica, inferencia aprendida ni generalización**.

La integración acepta observaciones en la API productiva y en la ruta operativa
local de r77. No se añade búsqueda automática de pesos, otro motor ni una GUI.
Los consumidores antiguos que no suministran observaciones mantienen su ruta
normativa. Esto no acredita activación de modelos en una instalación Windows.

## Comparativo reproducible

Revisiones de control: r76 `f634481`, r77 `0eef59c`. El candidato r78 debe
quedar fijado por SHA al reproducir. Usar worktrees separados evita mezclar
módulos Python y no modifica la rama de origen:

```bash
git worktree add --detach /workspace/SpeechA-r76-control f634481
git worktree add --detach /workspace/SpeechA-r77-control 0eef59c
python validacion/r78-pipeline/contratos_comparados.py \
  --r76 /workspace/SpeechA-r76-control --r77 /workspace/SpeechA-r77-control \
  --r78 /workspace/SpeechA-r78 --output /workspace/contratos-r78.json
```

Este comando ejecuta contratos del adaptador sin cargar modelos, en procesos
separados; r76 recibe una resolución de fixture inyectada en su decisión real,
r77 ejecuta su helper congelado y r78 el adaptador productivo. Genera JSON y
Excel, sin llamadas reales ni precisión humana. No equivale al comparativo de
737 inferencias. Los resultados agregados comprobados están en
`CONTRATOS_COMPROBADOS.json`.

| Contrato | r76 | r77 | r78 |
|---|---|---|---|
| Único bloqueo: resultado no detectado; evidencia vinculada | REVISAR | APROBADO | APROBADO |
| Negociación con validación pendiente | REVISAR | APROBADO | REVISAR |
| Alerta de privacidad aprendida pendiente | REVISAR | APROBADO | REVISAR |
| Observación de otra fuente | REVISAR | APROBADO | REVISAR |
| ARCO pendiente | REVISAR | REVISAR | REVISAR |
| Responsable del cierre pendiente | REVISAR | REVISAR | REVISAR |
| Penalización invalidante confirmada | FALLA_GRAVE | FALLA_GRAVE | FALLA_GRAVE |

La reducción justificada se limita aquí a resolver un resultado sin detectar
con evidencia vinculada; r78 no busca reducir REVISAR descartando incertidumbre.
No se extrapolan estos siete contratos a una tasa de mejora sobre llamadas.

Para la comparación real, con modelos ya entrenados y las mismas 737 entradas:

```bash
python validacion/r78-pipeline/comparar.py \
  --private /ruta/privada --r76 /workspace/SpeechA-r76-control \
  --r77 /workspace/SpeechA-r77-control --r78 /workspace/SpeechA-r78 \
  --references /ruta/privada/referencias_selladas.jsonl \
  --cache none --output /ruta/privada/comparativo-r78-nuevo
```

No reconstruye, anota ni entrena. Requiere 737 claves únicas, usa el mismo
codificador/readout especializado congelado para los tres códigos, nunca simula
r76 mediante r77. No considera que estos datos sean históricamente independientes.
Separa las referencias HUMAN_CONFIRMED/human_verified de las asistidas; conserva
hash de la referencia sin modificarla. Criterio de cero compromisos falsos solo
puede cumplirse con verdaderos positivos detectados, adjudicación humana y sin
predicciones no soportadas; no se premia detectar cero compromisos.

`--cache none` desactiva caché del codificador; `--cache warm` precalienta todas
las entradas antes de medir. Ambos son texto: no miden ASR ni audio completo.
El comparador comprueba hashes de modelos antes/después. El contexto Excel del
histórico se declara ausente; no adivina identificadores desde sus claves.
La medición desde audio se mantiene en el benchmark operativo existente de
`prueba_r77.py`, con caché ASR explícita. No se extrapola tiempo de texto a ASR.

## Pendientes y datos ausentes

En esta instancia hay 737 textos VALIDATION, pero faltan tokenizer.json,
MiniLM ONNX y `models/incremental/real01/{version.json,hechos.int8.onnx,estado.npz}`.
La ejecución real del comparador terminó `BLOCKED_MISSING_MODELS`, con hashes
locales sin cambios; no hay resultados aprendidos nuevos. No se reconstruyen
estos activos ni se sustituyen por pesos aleatorios en esta tarea.

No están disponibles los checkpoints actuales de la prueba de 50 audios ni
sus audios en los adjuntos/directorios compartidos de esta instancia. Los
CHECKPOINT_23/CHECKPOINT_REFERENCIA de auditorías r67/r66 son informes anteriores,
no la corrida actual. Se preservan y no se presentan como esos 50 resultados.
No se ha detenido ninguna prueba externa de la usuaria.

Los conteos 639/455 REVISAR y 191 APROBADO pertenecen a la evidencia citada en el
Issue #6; no son mediciones nuevas reproducidas aquí. Exactitud humana,
precisión real de convenios, falsas aprobaciones, rendimiento full pipeline y
500 audios/8 horas permanecen **sin demostrar**. Tampoco se valida toda
parcialidad/reestructura mediante el adaptador financiero simple: conserva
revisión cuando falta política tipada validada. Se mantienen errores de
comprensión del modelo congelado; no se ajustan con los casos reservados.

La falsa penalización por no intentar negociación queda pendiente de una
reconciliación probada del puntaje: este cambio no elimina descuentos dejando
el total inconsistente. Se conservan todos los bloqueos desconocidos; no se
promete resolver las 230/34 incidencias históricas sin sus trazas actuales.

El PR debe permanecer candidato, sin instalador, hasta contrastar inferencia
real, muestra humana adjudicada y la corrida de audio actual.

## Regresión productiva sobre revisión fijada

```bash
python validacion/r78-pipeline/regresion.py \
  --root /workspace/SpeechA-r78 --output /workspace/regresion-r78-nueva --workers 4
```

El ejecutor reparte todos los archivos `tests/test_*.py` en cuatro procesos
pytest, con temporales y JUnit separados. Conserva SHA de fuentes antes/después,
commit, conteos, omitidas, fallos y tiempo de pared. No mide velocidad del motor
conversacional: el tiempo de la suite no es un benchmark de audios. Resultado comprobado: **4,053 aprobadas, 27 omitidas, cero fallos y cero
errores**, en 4,080 pruebas. Las fuentes productivas no cambiaron durante la
ejecución ni con el ajuste final del enlace histórico, validado después por
**151 pruebas dirigidas**. `HistoricalKeyProvenanceTest` comprueba que una clave
histórica no se convierte en nombre aunque coincidan sus caracteres.

El resumen
agregado de la ejecución final está en `EVIDENCIA_EJECUCION.json`; los registros
detallados se entregan fuera de Git en el paquete de resultados.


## Seguimiento de la validación operativa

Consultar [CIERRE_OPERATIVO.md](CIERRE_OPERATIVO.md): corrige el requisito de
NPZ (opcional para inferencia), permite reutilizar `--models` sin copia/descarga,
verifica el estado de las seis funciones y distingue la integración disponible
por API de su activación todavía pendiente en el lote estándar.

## Piloto aislado Windows 11

Paquete de validación de 20 audios reales, sin instalador: [instrucciones y alcance](../r78-windows11/README.md), [inicio e instrucciones para la operadora](../r78-windows11/LEEME.md) y [huella de entrega](../r78-windows11/ENTREGA.json). Preparación comprobada en Linux; la prueba física con modelos locales en Windows permanece pendiente.
