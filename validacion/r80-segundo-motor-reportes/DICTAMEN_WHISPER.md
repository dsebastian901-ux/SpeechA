# Dictamen Whisper para ambos motores (r80, 2026-12-29)

## Cómo se usa hoy (código real)

- Primaria: Small por defecto, CPU, `int8`, beam 5, idioma `es`, VAD
  Silero `min_silence_duration_ms=700`, `speech_pad_ms=200`,
  `word_timestamps=False`, `condition_on_previous_text=False`, sin
  temperatura especificada (escalera de respaldo de faster-whisper),
  sin `initial_prompt`/`hotwords`, sin `cpu_threads`/`num_workers`
  explícitos en `WhisperService.load_model`. Instancia precargada y
  reutilizada; lote secuencial `workers=1` con candado de transcripción.
- Segunda/tercera escucha: ventanas focalizadas sin VAD, beams 5/10/8,
  Medium local reutilizado cuando existe; importes y bloques con
  temperatura 0 y timestamps por palabra; la recuperación de contexto
  no fijaba temperatura.
- La transcripción primaria **descartaba** `avg_logprob`,
  `no_speech_prob` y `compression_ratio` por segmento: ambos motores
  recibían texto sin evidencia de confianza. Corregido en v5 (solo
  conservar campos; no cambia dictaminación por sí solo).
- `requirements.txt` pide `faster-whisper>=1.0,<2` sin fijar
  ctranslate2; la versión real se registra en cada resultado
  (`versiones_asr`). En el entorno de desarrollo de Muse
  faster-whisper no está instalado: la API se verifica en tiempo de
  ejecución y los kwargs no soportados se omiten y se declaran.

## Mejoras candidatas ordenadas

### Calidad (dictaminación/REVISAR de ambos motores)

1. **Conservar confianza por segmento** (implementado): sin costo de
   inferencia; habilita detectar segmentos débiles y dirigir la
   tercera escucha a la duda real. Riesgo: ninguno de dictaminación
   hasta que un criterio autorizado la consuma.
2. **Perfil `calidad`** (implementado, explícito): timestamps por
   palabra, temperatura 0, VAD 500/300 y umbral anti-alucinación si la
   versión lo soporta. Impacto esperado: mejor evidencia de
   atribución/tiempos y menos texto inventado en silencios; costo:
   timestamps por palabra encarecen el decodificado. Riesgo: VAD con
   más colchón puede unir turnos; se mide, no se asume.
3. **Temperatura 0 en ventanas de contexto** (candidata en laboratorio):
   evita que la escalera de respaldo «resuelva» una duda inventando
   texto con temperatura creciente. Riesgo: en audio muy degradado
   puede dejar la duda en REVISAR, que es el comportamiento seguro.
4. **`initial_prompt`/`hotwords` de dominio** (solo propuesta): puede
   mejorar «convenio», «Bradescard», montos y fechas, pero también
   sesgar hacia términos no dichos y crear falsas aceptaciones.
   Requiere autorización y medición con adjudicación humana; no
   implementado.
5. **Medium como primaria** (solo propuesta): mejor exactitud probable
   a costo muy alto (reportado ≈383.76 s/invocación); incompatible
   con 62.5 audios/hora salvo muestra contraria. No implementado.
6. **Modelo distinto** (p. ej. large-v3-turbo destilado): exige descarga,
   tamaño/licencia/hashes y autorización expresa de Danny, además de
   nueva identidad de baseline. Solo propuesta.

### Rendimiento (meta 62.5 audios/hora = 57.6 s/audio)

1. **Perfil `rendimiento`** (implementado, explícito): beam 3 +
   temperatura 0. Ataca decodificado y reintentos; riesgo de exactitud
   en montos/fechas, se mide contra `actual` en la misma muestra.
2. **`cpu_threads` explícito según núcleos** (propuesta medida): hoy
   manda el defecto de ctranslate2; fijarlo mal puede empeorar.
   El laboratorio registra CPU de proceso para decidir con datos.
3. **Concurrencia de audios** (propuesta): el candado serializa; dos
   trabajadores con instancias separadas podrían acercar la meta en
   Ultra 7/32 GB, pero duplican memoria del modelo y exigen medir
   contención. No implementado sin medición previa.
4. **VAD más agresivo / recorte de silencios** (propuesta): menos audio
   decodificado, riesgo de recortar palabras cortas («sí», «no»)
   que deciden aceptación/rechazo. Solo con evidencia.
5. **`compute_type` alternativo** (`int8_float32`): en CPU suele ser
   más lento que `int8`; no recomendado sin medición.

## Medición

`LABORATORIO_WHISPER.cmd`: mismos audios (máx. 3 por defecto), perfiles
`actual`/`calidad`/`rendimiento`, precarga una vez, desglose ASR,
analítica (normativo + segundo motor sin aprendizaje forzado),
escritura de checkpoint, RAM/CPU, segmentos débiles, similitud de texto
y tokens numéricos contra `actual`. Sin referencia humana no se
inventa WER. Resumen compartible sin texto de clientes.

Ninguna mejora se declara hasta medir en la Windows Ultra 7/32 GB de
Danny con adjudicación humana de la muestra.
