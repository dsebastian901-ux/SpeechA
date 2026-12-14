# r75 · Núcleo experimental con evaluación local generativa e híbrida

[Entrenamiento especializado en cobranza MRS](especializado/README.md). Tres cabezas ONNX INT8 evaluadas en sombra. Sin promoción a producción.

[Resultados de la arquitectura híbrida ONNX](hibrido/README.md). El nuevo ejecutor funciona en sombra y mantiene r74 en producción. El registro inicial que sigue documenta etapas anteriores.

[Comparación de Qwen 1.5B, 3B y SmolLM2 en muestra común](comparacion/README.md) — se recomienda validar un enfoque híbrido. Producción sigue en r74.
[Piloto con ocho transcripciones reales de desarrollo](PILOTO_REAL.md) — cero interpretaciones admisibles. El comparativo reservado permanece pendiente.
Actualización posterior a 44defeb — [inferencias locales de Qwen sobre controles nuevos](INFERENCIA_QWEN.md). La comparación reservada sigue pendiente.

Rama `codex/r75-inteligencia-conversacional`, desde r74 `69b68d8`.
**No se acredita todavía un motor nuevo superior a r74. No hay modelo de lenguaje seleccionado ni instalador r75.**

## Código implementado

La aplicación normal conserva r74. Se añadieron módulos independientes en `app/conversation_core/` y un ejecutor explícito de evaluación `tools/run_conversation_core.py`:

- `acoustics.py`: Whisper local CPU INT8 reutilizable, marcas por palabra para audios nuevos y métricas ASR; diarización mono local con conteo libre de voces, silencios y superposiciones. Los grupos de voz no se convierten por alternancia en gestor/titular. Los enlaces de rol requieren contexto y conservan su incertidumbre; no son identidad acústica confirmada.
- `local_language.py`: backend llama.cpp compilado localmente, JSON restringido por esquema, conversación completa y rechazo explícito de exceso de contexto/generación incompleta. Modelo y licencia locales vinculados por SHA256; sin descargas al iniciar ni APIs de inferencia. No admite vocabularios GGUF sin pesos.
- `contract.py`: personas, intenciones y eventos estructurados con citas exactas únicas, índices y tiempos conservados. Una cita contextual no atribuye todas sus palabras al actor ni adelanta el acontecimiento: cada evento tiene su propio anclaje. Importes/fechas no presentes, dígitos parciales, referencias inventadas y campos de puntuación/permisos se rechazan.
- `resolution.py`: orden de ofertas y respuestas, aceptación posterior a negativa inicial, términos distribuidos y reemplazos explícitos; separación de áreas tras transferencia y de medio de pago frente a aceptación. Dictamen conversacional antes de comparar con Excel. No calcula importes que no consten en las fuentes ni confunde dictamen con calidad.
- `compliance.py` y `financial_policy.py`: evaluación experimental mediante el motor MRS sin cambiar ponderaciones. Los hechos de actor llegan a una vista de evidencia separada; el original sigue intacto. El plan simple estructurado consume la política MRS existente de fechas y la puerta común de calidad: CONVENIO fuera del plazo/vencimiento conserva CONVENIO, FALLA_GRAVE y NEGOCIACION_INVALIDA, sin añadir puntos nuevos. La admisión financiera tipada de planes múltiples aún no está validada; se mantiene la evaluación heredada.
- `service.py`: orquestación, caché privada persistente de interpretación por fuente/modelo/prompt/esquema/configuración/acústica, validación al reutilizar y escrituras atómicas; sin promoción operativa. `datasets.py` agrupa duplicados y variantes antes de particionar.

La vista semántica es un candidato experimental, nunca se hace pasar por Whisper original ni por confirmación humana. El resultado productivo sigue siendo el de r74. No se copian ni reetiquetan audios desde esta herramienta. No se modificaron usuarios, contraseñas, permisos, GUI, reglas, reportes o código productivo existente; no se incorporó MRS Academy.

## Qué se ejecutó realmente

**Regresión completa del núcleo inicial: 4008 aprobadas, 11 omitidas por plataforma y cero fallos, de 4019 pruebas; 29 pertenecen al núcleo experimental.** Las modificaciones posteriores tienen comprobaciones focalizadas separadas; no se presenta aquella suite como ejecutada sobre código posterior.

[PRUEBAS.json](PRUEBAS.json) contiene la regresión Linux completa y sus huellas. Las pruebas nuevas de contrato/integración usan respuestas sintéticas **identificadas como fixtures**, además del compilador real de gramática llama.cpp: no son precisión de un modelo de lenguaje. Se corrigió una pérdida de atribución por incluir voces con solapamiento de duración cero. Se ejecutó la suite completa final después de reforzar entradas locales y validar los archivos de modelo; no se repitieron los lotes históricos completos por modificación.

[RECONOCIMIENTO_REAL.json](RECONOCIMIENTO_REAL.json): dos grabaciones históricas originales, 196.7 segundos de audio, una carga Small CPU INT8; 24.71 y 19.85 segundos de transcripción, más 2.02 segundos de carga inicial, 464 palabras con alineación de origen conservada. Pico RSS 914624 KiB, cero conexiones. Son tiempos de reconocimiento en Cloud, **no** precisión humana ni tiempo completo de r75. Los modelos de prueba locales no se declaran idénticos a los autorizados en Windows ni se redistribuyen.

[DIARIZACION_REAL.json](DIARIZACION_REAL.json): tres alternativas ONNX reales, una carga por variante y reutilización comprobada, sobre una composición pública controlada, dos llamadas y tres fragmentos previamente anotados por la usuaria. Resultados en las llamadas originales:

| Variante | Inferencia aproximada por llamada | Pico RSS KiB | Grupos detectados en las dos llamadas |
|---|---|---:|---|
| CAM++ | 9–10 s | 265888 | 7 / 7 |
| WeSpeaker | 18–19 s | 265552 | 2 / 4 |
| ERes2Net | 18–20 s | 438000 | 10 / 15 |

Todos dividieron G03 en dos voces pese a su etiqueta humana de un gestor. WeSpeaker también fusionó las dos voces de la composición controlada en esta ejecución. No hay RTTM humano de las conversaciones completas ni muestra acústica independiente: no se selecciona ninguno como identificación fiable de roles. No se ajustó el número de voces a dos ni se afinó el umbral para corregir G03. Los pesos no se añaden a una distribución sin verificar sus licencias.

## Comparación independiente preparada

Se agruparon 1659 registros con texto en 1641 grupos mediante identidad de fuente, texto exacto y similitud de secuencias de cinco palabras. Se excluyeron todos los grupos conocidos de r74: quedaron 177 grupos reservados nuevos. Se escogieron ocho conversaciones completas por longitud y se fijaron expectativas textuales antes de consultar las salidas individuales de r74. Sin hashes de los audios, una variante muy distinta y renombrada todavía puede escapar al agrupamiento; no se oculta esta limitación.

[PARTICIONES.json](PARTICIONES.json) documenta el procedimiento. [COMPARATIVO_RESERVADO.json](COMPARATIVO_RESERVADO.json) conserva cada expectativa, resultado r74 y bloqueos restantes. r74 dejó las ocho en REVISAR y coincidió con dos de siete hipótesis de estatus especificadas. Una hipótesis independiente espera FALLA_GRAVE por divulgación de mora detallada; r74 la dejó en REVISAR. Las expectativas no se copiaron de esas salidas ni se cambiaron después. Las calificaciones totales no adjudicables se dejaron sin expectativa.

**La columna r75 dice NOT_EVALUATED_LANGUAGE_WEIGHTS_UNAVAILABLE.** No hubo inferencias Qwen, Gemma o Llama; su precisión, falsos aprobados, velocidad y RAM figuran sin valor, no como cero ni como una mejora. Ocho hipótesis textuales tampoco bastarían por sí solas para acreditar generalización o precisión acústica.

## Impedimento y límites de liberación

[MODELOS.json](MODELOS.json) distingue bibliotecas, modelos acústicos y candidatos de lenguaje. Se compiló llama-cpp-python 0.3.16 CPU AVX2 sin AVX512, con licencia de biblioteca MIT. Sus 17 archivos GGUF de ejemplo son vocabularios de cero tensores, no pesos de inferencia. La licencia de una biblioteca no verifica la de sus modelos.

La solicitud HTTP a Hugging Face fue rechazada por el proxy (CONNECT403). El permiso temporal de red fue concedido, pero el entorno sigue con su lista de dominios sin el servicio. Se guardó el borrador de acceso a Hugging Face y sus dominios de descarga conservando las reglas actuales; aún requiere revisión, aplicación y publicación desde la configuración del entorno. No se sorteó el filtro mediante otro servidor ni se enviaron datos privados.

La verificación de notas de gestión ya tiene una tarea local independiente: recibe la conversación original y la nota, sin la primera interpretación ni el dictamen esperado del Excel. Cada afirmación necesita citas verificables; no puede cambiar la conversación congelada ni aprobar una llamada. Comparte pesos y caché con separación por tarea; no constituye un segundo modelo independiente ni una escucha acústica. Su capacidad semántica sigue sin medirse por falta de pesos completos.

La integración contextual distingue una atribución semántica de una identidad acústica confirmada. Una segmentación que divide o mezcla voces no elimina por sí sola una atribución contextual; se conservan las contradicciones textuales y se registran las discrepancias acústicas. El motor normativo consume esa vista conservando íntegra la transcripción original. La ejecución de referencia anterior queda limitada a la opción explícita `--compare-mrs`.

[PRUEBAS_FOCALIZADAS_CONTINUACION.json](PRUEBAS_FOCALIZADAS_CONTINUACION.json) documenta **41 pruebas focalizadas superadas, cero fallos, en 1.28 segundos**, incluidos el aislamiento de notas, la caché, la interacción de roles y el consumo normativo. Son pruebas de contrato e integración con fixtures identificados; no resultados de precisión de Qwen, Gemma ni Llama. No está habilitada la resolución favorable general de bloqueos mediante hechos semánticos.

Faltan inferencias reales y selección de modelo de lenguaje, evaluación integral de hechos de cumplimiento (incluida admisión financiera de parcialidades y evidencia alternativa de escuchas), aceptación independiente suficiente, benchmark completo/sostenido y validación física en ambos equipos Windows. Los límites de contexto producen un error explícito, nunca una conversación truncada silenciosamente.

No se suman tiempos de procesos separados para presentarlos como latencia total. No se acredita la meta de 500 audios en ocho horas ni se extrapola Cloud al i5-6500T/8GB/Windows10 o al Ultra7/32GB/Windows11. No hay compilación, instalación ni prueba física de r75.

## Reproducción para desarrollo

Instalar explícitamente `requirements-conversation-core.txt` en un entorno separado; no se añade a la instalación normal. Un modelo local completo requiere un manifiesto privado con `model_file`, `sha256`, `license_file`, `license_sha256`, `license_id` y `model_id`. La herramienta rechaza rutas remotas, hashes distintos y vocabularios sin pesos. No existe un manifiesto de modelo seleccionado listo para producción.

Con los artefactos locales validados, `python tools/run_conversation_core.py --checkpoint <copia-privada.json> --local-model-manifest <manifiesto-local.json> --private-output <carpeta-nueva> --compare-mrs` reutiliza la transcripción. Para audio nuevo admite `--audio <archivo-local> --whisper-model <carpeta-local>` y un manifiesto opcional de diarización. La salida privada y la caché no se publican en Git. La herramienta no habilita el núcleo en la GUI ni modifica las carpetas operativas.

[MANIFEST.json](MANIFEST.json) mantiene la activación productiva y el instalador deshabilitados. El código y las pruebas de componentes se entregan; **la nueva generación semántica solicitada todavía no está acreditada**.
