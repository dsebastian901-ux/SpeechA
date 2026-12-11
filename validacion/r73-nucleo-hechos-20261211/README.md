# r73 — cambios del núcleo, validación parcial

Este documento conserva la primera validación r73. La continuación, correcciones funcionales y evaluación de modelos locales se registran en [r73-semantica-local-20261211](../r73-semantica-local-20261211/README.md), con resultados nuevos y límites explícitos.

Base intacta: `codex/r72-cierre-empaquetado`, `c66ac2c129ea8419664cb3522b36c080a69ee6ce`. Desarrollo separado: `codex/r73-nucleo-hechos`. No se compiló ni liberó instalador. La reducción operativa de REVISAR todavía es insuficiente.

## Cambios productivos

- `conversation_facts.py` y `conversation_cache.py`: extracción compartida durante una evaluación, claves por contenido/roles/tiempos, copias independientes y limpieza al terminar. Los principales extractores de pagos, negociación, contacto, privacidad y recados consumen los mismos resultados. El registro cronológico conserva origen, certeza, vigencia y vínculos. La traza no sustituye las reglas ni constituye un nuevo clasificador semántico completo; una segunda transcripción no certifica una voz.
- `payment_lifecycle.py`, `speech_scope.py`, `contextual_identity_evidence.py`: separar instrucciones para repetir al cajero de una aceptación financiera propia; conservar decisiones reales posteriores y cambios de interlocutor. Evitar parentesco falso cuando se habla de una persona presente que ayuda a contestar.
- `message_workflow.py`, `contact_dialogue_resolution.py`, `AnalyticsService`: compartir recepción dirigida para un ausente entre identidad y recados; distinguir recepción del mensaje, parentesco y disponibilidad de contacto. La recepción puede quedar acreditada mientras el contacto pendiente sigue bloqueando calidad.
- `document_request_facts.py`, `death_followup_evidence.py`, `payment_reference_validation.py`: vincular acción de entrega y documento con sus negaciones/actores; separar canal documental de llamada de regreso sin completar dígitos. Un seguimiento de defunción no exime privacidad. Reconocer aclaración documental y resolución reportada como pendiente sin convertirlas en confirmación bancaria.
- `AnalyticsService`: determinar gestión antes de comparar la etiqueta Excel; retirar dependencia de la etiqueta en selección de recados, excepción de aclaración y promesa vencida. Conservar CONVENIO / FALLA_GRAVE / NEGOCIACION_INVALIDA ante acuerdo vencido acreditado. La API básica conserva dudas que sus validadores ya produjeron.
- `recovery_requests.py`, planificación y servicio Whisper: distinguir recuperación textual, validación externa, atribución humana y revisión de escuchas terminadas. No volver a ejecutar ASR cuando todas las solicitudes pertenecen a categorías no resolubles por transcripción. Los hallazgos y bloqueos permanecen en el dictamen; las escuchas legítimas siguen disponibles.
- `excel_rows.py` y exportadores: escritura literal sin buscar repetidamente dimensiones de toda la hoja; mismo hecho/ruta en checkpoint y Excel. Se corrigió el recorrido cuadrático observado en una exportación real. Guardado de checkpoints por flujo a temporal, conservando validación, respaldo y reemplazo atómico. Se añadieron tiempos de etapas no superpuestos del análisis.

## Comprobación del flujo completo

Se ejecutó `reanalyze_checkpoint(..., acoustic=False)` en r72 y en el código final r73, con red e inferencias nuevas prohibidas. Incluye dictaminación, relación Excel, checkpoint, Excel de calidad y motivos de no pago. Las clasificaciones de RESULTADOS y el número de filas de hechos/rutas coinciden con el checkpoint. Originales, transcripciones y 315 lecturas guardadas permanecieron iguales.

| Lote | Evaluaciones | REVISAR r72 → r73 | Aprobaciones totales r72 → r73 | FALLA_GRAVE r72 → r73 | Tiempo r72 → r73 |
|---|---:|---:|---:|---:|---:|
| B22 | 22 | 11 → 11 | 4 → 4 | 7 → 7 | 148.1 → 23.6 s |
| B100 | 100 | 47 → 47 | 29 → 29 | 4 → 4 | 103.7 → 47.9 s |
| B79 | 79 | 19 → 19 | 25 → 25 | 8 → 8 | 237.5 → 60.5 s |
| N103 | 103 | 71 → 70 | 21 → 22 | 10 → 10 | 64.6 → 56.8 s |
| Total | 304 | 148 → 147 | 79 → 80 | 29 → 29 | 554.2 → 189.1 s |

Cada lote se cuenta separado, como indicó la usuaria; no son 304 conversaciones únicas. Los 103 textos de N103 son distintos de los 201 anteriores. B79 conserva 19 SIN_RELACION_EXCEL. Nueve conversaciones cambian gestión/contacto/calidad; todas las puntuaciones y las aprobaciones anteriores se conservan. La nueva aprobación es un recado dirigido y aceptado por tercero con contacto, no un convenio ni identificación del titular. Fue revisada textualmente después de observar el cambio: cuenta como caso de desarrollo, no como aceptación reservada.

Tiempos: una ejecución por revisión en el mismo entorno Linux cloud, reutilizando ASR. No equivalen al tiempo de nuevos audios, ni al rendimiento del i5-6500T/8GB/Windows10. El pico RSS aumentó de 373260 a 556472 KiB y los checkpoints crecieron con la traza; no se demuestra reducción de memoria total. El guardado por flujo no eliminó el pico de validación JSON.

## Aceptación y regresión

- **3832 pruebas aprobadas, 10 omitidas, 0 fallos**, de 3842 nodos recogidos, sin deselecciones. Cuatro procesos de pruebas; módulos GUI en un grupo serial. Código congelado por SHA256 durante las pruebas y contrastado con el reanálisis final. Los 10 omitidos requieren CMD/Python Windows (8) o compilador Inno nativo (2).
- La prueba GUI emitió dos mensajes Tcl de callbacks al cerrar widgets; se reprodujeron también en r72 intacta (102 pruebas GUI aprobadas, 8 omitidas). No constituyen evidencia de estabilidad física Windows.
- Las 33 llamadas a penalización conservan su AST. 57 archivos de GUI, configuración, autenticación, permisos, decisión final y modelos permanecen idénticos a r72; esto es evidencia de conservación de código, no de instalación física probada. Ninguna aprobación tiene menos de 80.
- Dos audios históricos con ASR y relecturas genuinas, originales presentes: procesamiento BatchService, copia idéntica del audio, Excel/checkpoint/carpeta y dashboard coherentes; recuperación de estado interrumpido simulado sin inferencia nueva. No fue corte eléctrico Windows.
- Inferencia nueva real sobre un fragmento histórico de 12 s con Small y Medium locales, CPU INT8: sin red, modelos reutilizados y hashes conservados, texto no vacío consumido por AnalyticsService. No es escucha humana ni retranscripción de los 22 audios. Las conversiones locales disponibles no certifican identidad binaria con los modelos Windows.
- Aceptación textual preexistente de 22: **20/22** coincidencias de calidad y **14/22** de gestión; sin nuevas aprobaciones, aceptación incompleta. Las discrepancias y la falta de verdad acústica no se ocultaron.
- De N103 se promovieron 12 muestras a desarrollo y también la aprobación nueva observada. Quedaron 90 conversaciones reservadas. Se fijaron hipótesis de seis transcripciones completas antes de consultar sus resultados individuales; no se ajustó código con esos seis resultados. De cuatro hipótesis de calidad especificadas coinciden dos; de tres hipótesis de falla grave el motor confirma una y conserva dos en REVISAR, ninguna aprobada. Hay discrepancias de contacto/gestión que siguen abiertas. No hay tasa global demostrada de falsas aprobaciones ni precisión de hablante medida.
- Treinta grabaciones genuinas históricas inspeccionadas: todas mono; no permiten separar interlocutores por canal. No hay modelos de diarización ni anotaciones de voz independientes disponibles. No se activó atribución acústica ficticia.

Se actualizaron solamente dos expectativas históricas: la versión literal del motor y la prueba de promesa vencida, que ahora exige CONVENIO/FALLA_GRAVE/NEGOCIACION_INVALIDA conforme a la instrucción expresa r66 en AGENTS.md, conservando prohibición de aprobar. No se cambiaron otras expectativas para ocultar fallos.

## Archivos y reproducción

- `RESULTADOS.json`: medidas, invariantes, hashes JUnit, pruebas reales y límites.
- `COMPARATIVO_304.csv`: salida por alias, puntuación, gestión, contacto, hipótesis independientes disponibles y bloqueos; sin nombres originales ni fragmentos personales.
- `ACEPTACION_RESERVADA.csv`: seis hipótesis de validación y resultados, con discrepancias conservadas.

En un entorno autorizado con dependencias locales, desde el proyecto: `python -m pytest --capture=sys tests` (Linux GUI requiere DISPLAY). Reanálisis sin Whisper: `python tools/reanalyze_checkpoint.py --checkpoint <entrada_privada> --output-dir <carpeta_privada_nueva> --no-acoustic`; la herramienta conserva la autenticación administrativa existente. Las entradas reales y reportes con información personal se conservan fuera de GitHub. Los hashes JUnit no sustituyen los resultados de los casos reales.

## Pendientes que impiden liberación

Los dos adjuntos nuevos de los lotes de 544 audios exceden 32 MiB y el descargador los rechazó: no se leyeron ni procesaron. Se necesitan sus ZIP de menos de 32 MiB por adjunto. No están disponibles los originales del lote 22/544 ni anotaciones acústicas humanas. No se verificó la meta de 500 audios nuevos/8 horas en el equipo de referencia, la precisión generalizable ni una reducción suficiente de REVISAR. Persisten dudas de autoría, contacto, gestión y seguridad descritas por código en el comparativo.

No se realizó validación física Windows10/11, instalación limpia, actualización/desinstalación ni paquete r73. El instalador definitivo Setup.exe para operadores queda pendiente de aceptación; no se entrega ZIP portable ni herramientas de desarrollo al personal operativo. No se modificaron MRS Academy ni otras funcionalidades ajenas al núcleo.
