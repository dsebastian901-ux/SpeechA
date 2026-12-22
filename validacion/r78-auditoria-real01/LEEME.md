# Corrección independiente r78 — identidad real01

Paquete único de validación, no instalador. Extraiga en una carpeta NUEVA; no mezcle con el paquete anterior. No contiene modelos, audios, checkpoints ni dependencias. No requiere pip, reinstalación ni entrenamiento. El encabezado muestra versión de paquete, commit y verificación de integridad; `PAQUETE.json` contiene todos los SHA.

1. Cierre la ejecución anterior. Conserve sus carpetas, respaldos, modelos, checkpoints y venv. No copie semillas encima de real01.
2. Opcional: audite la carpeta/ZIP anterior con su Python existente: `python identificacion_paquete.py --anterior "RUTA_DEL_PAQUETE_ANTERIOR"`. Compara los archivos críticos con 4bee4ce. Sin el ZIP original no se puede acreditar qué entrega ni qué código ejecutó Windows.
3. Ejecute `REPARAR_PREFLIGHT_R78.cmd`. Reutiliza un venv existente validado; no ofrece instalar bibliotecas. Si no localiza las rutas conocidas, ejecute `python reparar_preflight_r78.py --raiz "RAIZ_DE_SUS_MODELOS" --sin-preguntar` con ese mismo Python. No modifica archivos existentes. Una copia reparada incompatible provoca una carpeta nueva con sufijo `-verificado-...`; la ruta efectiva y sus hashes quedan en el informe.
4. Solo con preflight técnico COMPLETO y recibo de sesión real01, ejecute `INICIAR_VALIDACION_R78.cmd`. Usa el controlador real `validar.py`, BatchService y los motores existentes; selecciona 23 audios reales y Excel. El registrador antiguo `validar_r78.py` no acredita procesamiento ni puede cerrar el piloto. La configuración se solicita por consola o se lee de `config.local.json`.
5. Para Whisper se conserva la exigencia de referencia histórica o baseline NUEVA aprobada. La mera coincidencia de dos copias no acredita autenticidad histórica. Si dispone de aprobación existente, inclúyala con sus campos `approved_baseline` y `approved_baseline_sha256` en la configuración; no se inventa otra aprobación.
6. Los resultados privados se escriben únicamente en `EJECUCIONES/piloto-...`: originales copiados/verificados, modelos.json, resultados de r77/r78, tiempos, recibos por audio, Excel comparativo y RESUMEN.json. No comparta transcripciones, audios ni notas en GitHub. Una corrida nueva no sobrescribe checkpoints anteriores.

SHA autorizado de la cabeza principal real01: `a479b4dbc3bc011742f01c224f9e7b322f83f091eb8d91beae3abf88d0b5bf49`.
Semillas rechazada: `1bc193a5bc7ee2a4206dc934a9d960162db526b4ba7cc076e6ee9b16cc766420`.
Un manifiesto auto-declarado, un nombre de carpeta o una copia privacy no sustituyen esa identidad. La cabeza se carga desde los mismos bytes cuyo hash se verificó; su recibo se emite después de `run()` real. Privacy conserva su función auxiliar y nunca cuenta como ejecución de la cabeza principal.

COMPLETO en preflight significa comprobación técnica de componentes, NO cierre operativo ni 23 audios procesados. No se declara cierre operativo en este paquete. Se requieren los 23 audios reales, su ejecución completa y la revisión de evidencia. Sin esos archivos/modelos no hay resultados reales nuevos ni certificación semántica. No se mide 500/8 horas por registrar nombres de archivos.

Operación local: sin descargas, red bloqueada en subprocesos de inferencia y piloto aislado. Se conservan reglas, ponderaciones, dictaminación, reportes productivos, primer motor y pesos originales.

El archivo PRUEBAS_DEL_CODIGO.json contiene las pruebas del commit empaquetado; no contiene ni sustituye resultados de los 23 audios reales. Verifique el ZIP recibido con Get-FileHash -Algorithm SHA256 y el SHA entregado en el chat.
