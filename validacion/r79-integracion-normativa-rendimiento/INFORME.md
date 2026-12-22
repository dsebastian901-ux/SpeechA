# Auditoría y corrección focal r79

Base r78 solicitada: `6ce4effe19b7c847233ccdc80b0bab8f03fcb85e`. Referencia r77: `0eef59c3c77c9a94691add8e0dbee43efcadf4aa`. Rama independiente: `codex/r79-integracion-normativa-rendimiento`. Main no modificado ni fusionado. Sin instalador ni autorización de producción.

## Evidencia disponible y límites

La instrucción aporta resultados agregados del piloto Windows 11: 23/23 especialista, 21 propuestas consumidas, 0 reevaluaciones, 0 conciliaciones, 0 mejoras causales; 11 REVISAR, 10 con 100 puntos; 16 ejecuciones Medium. Es evidencia reportada por la usuaria, no una nueva ejecución reproducida aquí. Se solicitó el paquete anonimizado de trazas/tiempos/referencias; su respuesta «ok» no equivale a recibirlo. No hay nuevos resultados de esas 23 llamadas ni adjudicación humana disponibles en este trabajo.

Los fixtures añadidos son sintéticos y explícitos para verificar controles; no sustituyen conversaciones reales, no son ejemplos de entrenamiento y no ajustan los casos reservados. No se cambian modelos, semillas, hash real01, autorización de baseline ni parámetros ASR. No se entrena ni descarga nada. La autorización del piloto r78 no se extiende a r79.

## Causas verificadas en código y correcciones

| Hallazgo | Archivo / función responsable | Corrección / límite |
|---|---|---|
| Consumir una propuesta no ejecutaba su rúbrica | `learned_batch_evidence.reconcile_attempt`: solo elegía PEN_SIN_INTENTO_NEGOCIACION; `guard_agreement_applicability` bloqueaba obligaciones pendientes | Nuevo `learned_rubric_facts.accepted_plan`, evidencia exacta y timestamps, titular previamente identificado, aceptación vinculada al plan único; rechazos/condiciones/cambios posteriores vetan consumo. El adaptador pasa hechos a los validadores existentes de Analytics, que recalculan sus obligaciones y puntos. No regala puntos por reconocer convenio |
| Puntaje y hallazgos nuevos podían no tener trazabilidad conjunta | `local_learned_runtime.apply_configured` | Conciliación con puntos y penalizaciones antes/después, reglas afectadas, IDs añadidos/retirados; `normative_change_audit` conserva bloqueos resueltos/nuevos, recibo y fuente. No convierte estos cambios en «mejora causal acreditada» sin adjudicación humana |
| «Sin divulgación…» convivía con revisión activada por el especialista | `learned_quality.integrate` usaba setdefault y conservaba el motivo anterior | `privacy_state.reconcile` sustituye el motivo contradictorio cuando hay alerta pendiente y registra cuatro estados explícitos. Solo puede resolver una alerta aprendida si la misma frase exacta tiene emisor interlocutor independientemente atribuido por el validador MRS; no basta ausencia de PEN003, score 100 ni rol global. Se conservan revisión anterior y divulgación confirmada |
| Tercera escucha ejecutada sin atribución no resuelve el bloqueo | `recovery_requests`, `context_evidence_policy`, `context_audio_recovery` | Se conservan rutas terminales/HUMAN_ATTRIBUTION, evidencias fuente, ventanas acotadas y reglas específicas. Nuevo `recovery_resolution_audit` muestra por grupo estado y hechos. No se incorpora un diarizador ni se finge identificar acústicamente al hablante; los nueve casos reportados no se dan por resueltos sin sus trazas |
| Pérdida de convenio y fecha inválida son dimensiones distintas | `analytics_service.calculate_basic_compliance`, `grave_date_policy`, `quality_decision` | Se mantiene CONVENIO con aceptación firme y FALLA_GRAVE/NEGOCIACION_INVALIDA por fecha no autorizada. La entrada aprendida es un hecho, no una aprobación ni un reemplazo de los validadores de calendario, mora e importes. Parcialidades/reestructuras siguen con los validadores existentes; no se colapsan a un pago simple |
| Falta atribuir costos reales por etapa | `batch_service.process_all`, `whisper_service.recover_medium_context` | `pipeline_telemetry` mide wall, CPU de proceso, snapshots RSS y pico de vida del proceso, duración, ASR reutilizado, ventanas/decoder calls/cache, checkpoints y etapas. `rendimiento_lote.json` incluye exportación y total de invocación. Se explicita que CPU y pico de proceso no son medición exclusiva por audio. Medium informa carga/reutilización real; no se cambian beam/VAD ni concurrencia para fingir velocidad |
| La instrumentación de RAM debe respetar punteros Windows x64 y nunca detener el lote | `pipeline_telemetry.memory` | Firma HANDLE/POINTER/DWORD explícita para GetProcessMemoryInfo; prueba nativa exige RSS real positivo. Si una medición falla, queda ausente con causa técnica, sin cambiar evaluación ni inventar cero |
| Riesgo de comparar salidas con ASR distinto | nuevo `validar_focal_r79.py` | Replay de un único checkpoint con los tres commits fijados, mismas preferencias y entradas protegidas; cada versión ejecuta su reanálisis productivo y sus reportes. No repite ASR. Exige permisos locales específicos r79 tanto en el lanzador como en cada worker, ligados al checkpoint copiado y al commit, e inferencia acreditada; si falta modelo no hay comparativo exitoso |

La modificación de `calculate_basic_compliance` añade entradas de hechos y un estado descriptivo; el guard AST compara todas las instrucciones normativas anteriores una vez retiradas SOLO esas adiciones. No se retiran ni cambian importes de descuento. Se conserva el historial CCC, activación fechada y distinción frente a LEGACY_MRS, sin catálogos nuevos. Se incrementa únicamente la identidad funcional a r79 para evitar reutilizar checkpoints como si pertenecieran al mismo motor.

## Rendimiento: lo que se puede y no se puede concluir

Con las cifras reportadas, Small promedia 137.33 s por audio (3158.57/23), superior por sí solo a los 57.6 s/audio de la meta 62.5/h. Medium promedia 383.76 s por invocación si las 16 reportadas corresponden a sus 6140.19 s. No se suman tiempos inclusivos de intérprete/MiniLM ni se confunde la suma por etapa con wall de lote. Sin eventos, duración de llamadas y hardware no se acredita causa del aumento ni una mejora de rendimiento. Ya existían carga reutilizada de modelos, caché de ventanas dentro de una llamada y filtros contra relectura terminal; no se anuncian como mejoras nuevas de r79.

## Pendiente y bloqueado

- Validar los cambios con las trazas originales anonimizadas y adjudicación humana. Cero falsas aprobaciones, mejora causal y máximo 1/23 REVISAR no están acreditados.
- Comprobar acústicamente hablantes en dudas materiales. Repetir ASR no lo sustituye; no se elimina REVISAR para alcanzar un objetivo numérico.
- Validar aprendizaje nuevo sobre planes de varias parcialidades/reestructuras. Este cambio no amplía la capacidad del modelo ni autoriza reestructuras.
- Medir Windows 11 físico, Small/Medium real, CPU/RAM y 500/8h. No se pide otra corrida completa antes de superar y revisar la validación focal.
- El paquete portable es de REANÁLISIS, no de operación desde audio. No usa aprobación de baseline como autorización r79 ni solicita aprobar una baseline distinta.

Los resultados de pruebas y el comparativo estructural se publicarán con su alcance; las llamadas privadas permanecen fuera de GitHub.
