# Continuación de r75 desde 96694ad

**Avance de código comprobado; aprendizaje y generalización reales pendientes.** Se conserva la arquitectura especializada, la proyección congelada y el padre de privacidad descritos en RESOLUCION.md. No se entrenó otro modelo, no se amplió todavía el corpus y no se acredita superioridad frente a r74 ni capacidad para 500 audios en ocho horas. No se generó instalador.

## Cambios funcionales

`memoria_financiera.py` añade a la memoria existente una representación estructurada y citada de ofertas, contraofertas, total declarado, anticipo, parcialidades numeradas, fechas, alternativas, condiciones, aceptaciones, rechazos y modificaciones. Conserva el acuerdo aceptado anterior frente a una oferta posterior sin aceptar. Separa los pagos anteriores y las gestiones de comprobante. Las citas conservan posiciones del texto original.

Las cuotas pueden llegar en distintas intervenciones. Los límites ordinales explícitos separan cuotas dentro de una misma intervención. Una lista ambigua de importes o fechas queda pendiente; no se empareja por proximidad ni se calcula un total ausente. Un total declarado incompatible impide marcar el plan como completo. Un cambio de cuota conserva los otros componentes y exige aceptación del cambio. Las condiciones no desaparecen por un «sí» posterior. Las transferencias y voces proporcionadas distintas no heredan una aceptación.

La representación se guarda en `trace.memory.financial`. **Es auxiliar y no alimenta todavía la dictaminación favorable.** El adaptador financiero productivo conserva sus restricciones previas para planes multipartes. Las fechas siguen sujetas a las reglas MRS existentes: una aceptación fuera del plazo no convierte la negociación en válida. Las pruebas operativas de plazos se conservaron.

`privacidad.py` registra emisor, receptor y contenido protegido en cada acontecimiento. El filtro anterior de asistencia solo revisaba acciones `MORA_DETALLADA`. Ahora se examinan también importes, deuda explícita y tarjeta completa utilizando los extractores existentes y un complemento para importes expresados en palabras. La información aportada por un familiar se registra aparte. Se conserva el aviso genérico permitido de saldo pendiente/vencido. Una transferencia reinicia el receptor; una identidad posterior puede cambiarlo aunque el rol global MRS fuera titular.

Las citas del contenido protegido usan offsets **normalizados**, declarados como tales, junto a la intervención original íntegra. Una atribución incierta permanece visible como pendiente. Las alertas son posibles divulgaciones, **no confirmaciones ni sanciones PEN003**. El aumento de cobertura en los controles no demuestra todavía mayor sensibilidad en conversaciones reales y puede aumentar falsos positivos; hace falta medir ambos.

`aprendizaje_real.py` admite anotaciones asistidas separadas sobre conversaciones completas de DEVELOPMENT. Comprueba partición, huella, cita y esquema y rechaza campos de calificación, salidas del modelo, duplicados y contaminación exacta con las reservas. Mantiene la evidencia contextual original. No importa las anotaciones asistidas por la vía de confirmaciones humanas. La rama de ajuste conserva el peso experimental 0.5 ya utilizado por `ajustar_corpus.py`, sin tocar ponderaciones operativas; no sobrescribe aportes humanos del padre.

El ajuste codifica y proyecta una vez cada conversación completa, en lugar de repetirlo por fragmento. Exige por defecto al menos 200 conversaciones y 1,000 fragmentos **nuevos o corregidos**, conserva el padre de privacidad y no selecciona automáticamente el candidato. Esos mínimos definen una ampliación sustancial para esta herramienta, no una garantía de precisión. **La ruta de entrenamiento/exportación no se ejecutó en esta continuación por falta de los activos privados.** Los controles de admisión sí se probaron.

`validacion_independiente.py` exige el historial original y las cuatro reservas anteriores completas antes de seleccionar otra muestra. Reutiliza la agrupación de variantes cercanas existente y congela código, pesos y entradas. Las referencias se sellan antes de crear los tres destinos de predicciones. Una referencia modificada después no se acepta. La independencia conserva la limitación documentada para variantes ASR extremas sin identificador de audio/llamada.

El comparador informa por categoría VP/VN/FP/FN, precisión, sensibilidad, exactitud, cobertura, referencias indeterminadas y categorías no soportadas. Informa convenios omitidos, compromisos falsos, fallas graves omitidas, falsos aprobados, REVISAR innecesarios, errores, tiempo y pico de memoria. La precisión queda indefinida cuando no hay positivos emitidos. Cero compromisos falsos con todos los compromisos verdaderos omitidos no acredita mejora. El proyector de trazas deja como no soportadas las categorías que el motor histórico no emite; no las convierte en negativos. En particular, almacenar cuotas no certifica por sí solo una reestructura o su aceptación. Las alertas de privacidad se comparan como detección asistida, no como PEN003 confirmada. No hay promoción automática.

## Comprobaciones ejecutadas

[Registro agregado y huellas del código](CONTINUACION_COMPROBADA.json).

- 42 pruebas focalizadas correctas de memoria, privacidad, admisión y métricas. Los nuevos casos son ficticios y no entran al corpus de entrenamiento ni sirven de evidencia semántica real.
- 187 pruebas operativas correctas y cinco omitidas en el subconjunto de ciclo de pagos, cronología, escuchas, fechas, privacidad y roles. Una prueba falló inicialmente porque faltaba faster-whisper; tras instalar las dependencias declaradas pasó al repetirla. No fue una corrección de reglas.
- Los 139 archivos del manifiesto normativo r74 coinciden con sus huellas. No se cambiaron PEN003, puntos ni reglas operativas.
- En `test_integral.py` se completó el campo de entrada `speaker_role` de un fixture ya existente. No se cambiaron sus resultados esperados.
- No se ejecutaron las 4,008 pruebas ni se reutilizaron las 107 conversaciones como inéditas.

Desde esta carpeta, con el entorno del proyecto y requirements-hybrid.txt:

```sh
python -m pytest -q test_aprendizaje_real.py test_finanzas_privacidad.py test_validacion_independiente.py test_memoria.py test_integral.py
```

Desde la carpeta de la aplicación:

```sh
python -m pytest -q tests/test_payment_lifecycle.py tests/test_r67_chronology_and_listening.py tests/test_r66_listening_and_deadlines.py tests/test_privacy_confirmation_window.py tests/test_privacy_disclosure_review.py tests/test_r75_roles.py
```

## Continuidad que falta recuperar

Se recuperó la rama remota correcta y se revisaron las 77 referencias de ramas accesibles, el historial obtenido, los ZIP de entrega, las releases y los artefactos de Actions de `dsebastian901-ux/SpeechA`. No se localizaron el corpus de continuidad ni los pesos especializados. La API devolvió cero releases y 22 artefactos, ninguno de continuidad r75. Los documentos existentes indican expresamente que esos archivos quedaron fuera de Git. Tampoco estaban en las carpetas de datos o descargas del entorno recién iniciado.

Son necesarios el directorio histórico con DEVELOPMENT/VALIDATION/RESERVED_TEST, las particiones privadas originales, los registros de inspección anteriores, el codificador MiniLM, la proyección secuencial congelada y el estado/registro/ONNX especializado seleccionado con su padre de privacidad. RESOLUCION.md identifica el ONNX seleccionado con SHA-256 `73d8e0815100771116390577a3fe1459669d487e341123fae65055f709a341ef`. Para la fase acústica también faltan los audios originales y los pesos Whisper locales.

El bloqueo actual es la localización de esos activos, **no una descarga Hugging Face fallida**. No se sustituyeron por pesos genéricos ni se reconstruyeron conversaciones desde los informes. No se publicaron datos de clientes. Hace falta el enlace exacto al paquete/repositorio de continuidad para ejecutar las rondas reales restantes.

## Ejecución al recuperar los activos

Usar siempre destinos privados nuevos fuera del repositorio. Los ejemplos siguientes son comandos de continuación, **no ejecuciones ya realizadas**. H es el histórico ampliado, O las cuatro particiones privadas originales, M el directorio del codificador, A el JSONL de nuevas lecturas asistidas y P el modelo padre seleccionado. Las lecturas deben hacerse sin ver predicciones ni etiquetas de gestión y conservar su carácter asistido.

```sh
python aprendizaje_real.py prepare "$H" "$A" "$SALIDA_PREPARACION"
python aprendizaje_real.py train "$H" "$A" "$CANDIDATO" --models "$M" --base "$PROYECCION_SECUENCIAL" --previous "$P"
python validacion_independiente.py freeze "$H" "$O" "$RESERVA_NUEVA" --models "$M" --previous "$P" --candidate "$CANDIDATO" --count 100
```

El entrenamiento anterior conserva toda la conversación, aunque solo algunos fragmentos estén anotados. Ampliar las lecturas de las categorías débiles, no generar etiquetas de las predicciones. Confirmaciones humanas nuevas siguen entrando por el mecanismo de auditoría autorizado existente, con procedencia separada.

Tras leer y fijar referencias de la nueva reserva, exportarlas como JSONL con `key`, `categories`, `origin` y `human_verified`. Cada categoría es booleana o null; no adjudicar campos indeterminados. Sellar las referencias y los destinos antes de las tres inferencias:

```sh
python validacion_independiente.py seal "$RESERVA_NUEVA" "$REFERENCIAS" "$OBS_R74" "$OBS_ANTERIOR" "$OBS_CANDIDATO"
```

Ejecutar el lote local existente con cada versión de código/pesos fijada y los mismos inputs, sin reutilizar cachés de decisiones entre versiones. El control r74 permanece en el flujo pareado. Proyectar cada carpeta real de trazas y comparar:

```sh
python validacion_independiente.py project "$RESERVA_NUEVA" "$TRAZAS_R74" "$OBS_R74"
python validacion_independiente.py project "$RESERVA_NUEVA" "$TRAZAS_ANTERIOR" "$OBS_ANTERIOR"
python validacion_independiente.py project "$RESERVA_NUEVA" "$TRAZAS_CANDIDATO" "$OBS_CANDIDATO"
python validacion_independiente.py compare "$RESERVA_NUEVA" "$REFERENCIAS" "$OBS_R74" "$OBS_ANTERIOR" "$OBS_CANDIDATO"
```

Conservar el padre si hay regresiones o cobertura insuficiente. Las categorías no emitidas por un motor requieren completar su instrumentación y adjudicación antes de afirmar mejora integral. Todavía faltan ciclos de lectura real, ajuste, contraste independiente, integración favorable del calendario multipartes y medición desde audio en los equipos objetivo. Las duraciones de pruebas de software no se extrapolan a 500 audios.
