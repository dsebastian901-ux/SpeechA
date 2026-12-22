> Auditoría correctiva independiente: ver ../r78-auditoria-real01/INFORME.md.
> La cabeza principal exige el SHA autorizado por la usuaria, no solo manifiestos.
> INICIAR usa ahora el controlador real de 23. El registrador antiguo no acredita
> procesamiento ni cierre operativo. Las copias contaminadas permanecen intactas;
> se utiliza una carpeta nueva, indicada en el informe. No se reinstalan dependencias.

# Validación portable r78 — un solo paquete, un solo entorno

No es instalador y no modifica la instalación actual; trabaja en su carpeta.
No hay que descargar un paquete por cada dependencia faltante: el reparador
identifica **todos** los bloqueos en una sola ejecución.

## Orden de uso

1. Doble clic en `REPARAR_PREFLIGHT_R78.cmd`.
   - El Python inicial (`py -3` o `python`) es solo *bootstrap* sin
     dependencias: localiza los entornos virtuales previos
     (`mrs-r76-venv-py312` junto a `mrs-r76-privado` y variantes r75-r78 en
     Documentos/Descargas/Escritorio, `C:\MRS_Desarrollo\SpeechA` y la carpeta
     del paquete), prueba cada candidato importando **todas** las
     dependencias de ambos motores (numpy, onnx, onnxruntime, tokenizers,
     ctranslate2, faster-whisper, av, openpyxl, jsonschema,
     huggingface-hub) con los pines autorizados para su Python x64, y
     reutiliza el compatible previamente validado.
   - La elección se persiste en `entorno_validado_r78.json` y se revalida en
     cada arranque: `INICIAR_VALIDACION_R78.cmd` usa exactamente el mismo
     entorno, sin depender del PATH.
   - Localiza MiniLM y la cabeza ONNX en instalaciones anteriores (privado
     r76 `models\mini` y `models\incremental\real01`, respaldos ZIP solo
     listados), explica rechazos (los `config.json`/`tokenizer.json` de
     Whisper no son MiniLM), copia/ensambla solo archivos con SHA-256
     verificado a `modelos_reparados_r78` sin sobrescribir originales ni
     descargar, y localiza Whisper small/medium sin tocar sus líneas base.
   - Si ningún entorno está completo, busca primero ruedas locales
     (wheelhouse/caché pip). Solo con ruedas locales verificadas y tu
     confirmación crea un venv aislado nuevo junto al paquete e instala con
     `--no-index` (sin Internet). Sin ruedas locales no descarga nada: el
     informe deja la acción exacta.
   - Prueba inferencia real de ambos motores en el entorno elegido (MiniLM +
     cabeza y Whisper small/medium sobre silencio local). COMPLETO solo si
     entorno, modelos e inferencia verifican.
   - Informe: `INFORME_REPARACION_PREFLIGHT_R78.json` con Python bootstrap
     (`sys.executable`), candidatos y motivos de rechazo, rutas, versiones,
     hashes, bloqueos completos e inferencia.
2. Solo con estado COMPLETO, doble clic en `INICIAR_VALIDACION_R78.cmd`.
   El CMD es bootstrap mínimo: no captura rutas ni concatena argumentos
   (corrección de los hallazgos sobre 7661dba: con comillas
   `No se esperaba Noviembre.xlsx""==""` y sin comillas
   `unrecognized arguments: Noviembre.xlsx`). Delega en `lanzar_r78.py`,
   que revalida el mismo entorno, corre el preflight como fase separada
   (si da DEGRADADO se detiene sin procesar audios) y abre un selector
   gráfico Windows (Tkinter estándar) para audio, carpeta o ZIP, Excel
   opcional, modalidad A, B, C o ABC y carpeta de resultados, con
   alternativa de consola si no hay interfaz gráfica. Las rutas se
   normalizan y validan en Python (espacios, comillas, acentos y
   paréntesis se conservan) y viajan como argumentos estructurados sin
   shell. Durante el procesamiento muestra progreso (total, actual,
   porcentaje, tiempos, motores y checkpoints). Solo anuncia la
   evidencia si el procesamiento termina con código 0 y el archivo es
   válido; ante error muestra el motivo exacto, deja
   `DIAGNOSTICO_LANZADOR_R78.json` y la ventana queda abierta.
   - Prioriza los 23 históricos; piloto único de 23, no 20+23.
   - Genera `EVIDENCIA_VALIDACION_R78.json` anonimizada en la carpeta de
     resultados elegida. Si se interrumpe, reejecutar reanuda desde
     `checkpoint_validacion.json`.
   - Comparte solo la evidencia anonimizada; nunca audios, notas ni datos
     de clientes.

Identidad de la cabeza ONNX (hallazgo crítico posterior a 4632676): el
localizador podía seleccionar `incremental/semillas` (etapa intermedia
sintética) en vez de `incremental/real01` (etapa `real` entrenada con
llamadas reales; backbone -> semillas -> real01). Ahora solo real01
autoriza COMPLETO, validando conjuntamente ONNX, `version.json`
(hashes, schema de etiquetas, encoder, cadena `previous` desde
semillas, conteos), `learning.json` y `reconstruction.json`, sin
hardcodear el hash privado. Semillas se reporta rechazada y nunca se
presenta como real01; si solo existe semillas, DEGRADADO explícito. La
identidad verificada se propaga a inferencia (hash contrastado antes de
cargar), evidencia y checkpoint; una copia contaminada previa en
`modelos_reparados_r78` o un checkpoint de otra cabeza se apartan
preservándolos (sufijo `.contaminado-*`) y la corrida usa identidad
separada, sin borrar ni sobrescribir originales.

Actualización consolidada sobre un paquete ya reparado (lanzador +
identidad, sin repetir la reparación del entorno): reemplazar solo
`INICIAR_VALIDACION_R78.cmd`, `REPARAR_PREFLIGHT_R78.cmd`,
`lanzar_r78.py`, `validar_r78.py`, `entorno_r78.py`,
`localizar_modelos_r78.py`, `reparar_preflight_r78.py` y `README.md` en
la carpeta del paquete. Conservar `entorno_validado_r78.json` y el
entorno validado; ejecutar una vez `REPARAR_PREFLIGHT_R78.cmd` para que
revalide la identidad real01 y aparte cualquier copia de semillas en
`modelos_reparados_r78` (no se repite la reparación de dependencias).
Solo con COMPLETO e identidad real01, `INICIAR_VALIDACION_R78.cmd`.

Causa raíz corregida (bfa2961): los CMD ejecutaban `py -3` del sistema, sin
numpy, en vez del venv r76 validado, y la puerta de dependencias era parcial;
por eso la inferencia no se ejecutó. Ahora el bootstrap solo localiza y
prueba entornos, y todo el trabajo corre en el entorno validado.

- Espacio requerido: el paquete ocupa menos de 1 MB; deja al menos 2 GB
  libres para evidencia, checkpoints, modelos reparados (~118 MB si se
  ensambla MiniLM) y un eventual venv aislado. Los modelos existentes no se
  copian ni descargan.
- Tiempo estimado de preparación: 2 a 5 minutos (extraer, doble clic,
  diagnóstico e inferencia), distinto del procesamiento de los audios.
- Objetivo 62.5 audios/hora (500 en 8 h) no se declara alcanzado sin
  medición real en Windows 11 Ultra 7/32 GB.
- Detalle de modelos, metodología y piloto de 23:
  `validacion/r78-segunda-etapa/PREPARACION_PILOTO.md`.
