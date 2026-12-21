# MRS r78 — piloto aislado de 20 audios en Windows 11

**Inicio: `INICIAR_VALIDACION.cmd`.** Este ZIP es un piloto de código fuente,
no un instalador ni una actualización de MRS. No contiene modelos ni datos de
clientes. No se descarga ni entrena nada. No necesita permisos de administrador.

1. Extraiga todo el ZIP en una carpeta nueva, por ejemplo `D:\MRS_Piloto_r78`.
   No lo extraiga sobre su instalación, modelos, audios o checkpoints actuales.
2. Prepare una carpeta con los **20 audios reales** elegidos antes de ver los
   resultados y su Excel `Relacion_Audios`. Si hay más de 20 se seleccionan los
   primeros por nombre y se conserva el inventario. No se leen subcarpetas.
   No use audios con el mismo nombre base y distinta extensión.
3. Tenga las rutas de los modelos **existentes**: Small y Medium en formato
   Faster-Whisper/CTranslate2; y `models` con `mini` e `incremental/real01`.
   No renombre Small como Medium. ONNX Whisper o archivos `.pt` no son CT2.
4. Ejecute `INICIAR_VALIDACION.cmd`. Indique `python.exe` **3.11/3.12 x64** de un entorno
   existente que tenga las dependencias de MRS, incluidos Faster-Whisper,
   CTranslate2, NumPy, ONNX Runtime, tokenizers, openpyxl y cryptography.
   Un `MRS.exe` congelado no es un intérprete Python. El archivo
   `DEPENDENCIAS_REFERENCIA.txt` es informativo: no se ejecuta pip ni una instalación.
   Si falta una librería o su versión no es compatible, se reporta el error;
   use el entorno original compatible, sin regenerar pesos o metadatos.
5. Pegue las seis rutas solicitadas. `data` es la carpeta de preferencias de
   su instalación actual, solo para **leer y copiar** `app_settings.json` y
   `approval_rules.json` cuando existan. Las demás reglas y ponderaciones son
   las de los motores congelados. Ambos usan Small/CPU/int8 para esta comparación,
   manteniendo las demás preferencias copiadas. Las rutas se guardan en
   `config.local.json`; puede corregirlas allí para la siguiente ejecución.
6. Espere el preflight y después las dos corridas. Abra
   `EJECUCIONES\piloto-...\COMPARATIVO_R77_R78.xlsx` y `RESUMEN.json`.

Los modelos se leen directamente por su ruta; **no se copian ni se importan a
la instalación**. Audios, Excel y preferencias se copian a una ejecución nueva.
Cada versión utiliza su propio perfil, carpeta de trabajo, caché y checkpoint.
No se carga un checkpoint anterior. Puede borrar la carpeta del piloto una vez
respaldados sus resultados privados; no es necesario desinstalar nada.

## Qué comprueba antes de procesar

- Integridad SHA-256 del paquete y revisión exacta de cada motor en `PAQUETE.json`.
- Small/Medium: cabecera y dimensiones CT2, JSON/tokenizer, SHA-256 contra
  `mrs_model_manifest.json` **preexistente**, referencia histórica aportada o
  **línea base nueva explícitamente aprobada**, carga y una inferencia técnica
  sobre silencio público. No se cuenta esa prueba como audio real o precisión.
- MiniLM: hashes fijados por el manifiesto del producto, revisión
  `e8f8c211226b894fcb81acc59f3b34ba3efd5f42` de
  `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (Apache-2.0).
- Incremental: versión, esquema, codificador, SHA del ONNX, reconstrucción y
  privacidad cuando estén declaradas; inferencia técnica real y dimensiones.
  `estado.npz` no es necesario para inferencia.
- Huellas de modelos y originales antes/después. La ejecución Python impide
  escribir fuera de su carpeta y bloquea conexiones Python de red; no modifica firewall
  ni configuración global de Windows. Los cargadores reales usan rutas locales.

Si Small/Medium no tienen un manifiesto previo ni una referencia aceptada, el
preflight **se bloquea**. El procedimiento de dos pasos para una línea base
**nueva**, sin atribuir autenticidad histórica, está en
[BASELINE_OPERATIVO.md](BASELINE_OPERATIVO.md); su inicio es **REGISTRAR_BASELINE.cmd**.
La propuesta sin aprobación no desbloquea nada.
Puede indicar en `config.local.json` la clave opcional `trusted_hashes` con la
ruta de un JSON que contenga hashes obtenidos de una fuente ya confiable:

```json
{"small":{"model.bin":"SHA256_REAL","config.json":"SHA256_REAL","tokenizer.json":"SHA256_REAL"},
 "medium":{"model.bin":"SHA256_REAL","config.json":"SHA256_REAL","tokenizer.json":"SHA256_REAL"}}
```

No copie esos marcadores como hashes ni use una medición recién hecha como
prueba independiente de identidad. La coincidencia con un manifiesto local
comprueba consistencia, no certifica por sí sola la autenticidad histórica.
El paquete nunca genera automáticamente un manifiesto para aceptar pesos.
Un modelo faltante, alterado o incompatible produce `BLOCKED_MODELS` o ERROR;
no se generan calificaciones, transcripciones ni comparaciones de reemplazo.

## Excel, notas y datos privados

Conserve las columnas habituales `archivo_original`, `gestor`,
`estatus_grabacion`, `nombre_final`, y el contexto financiero correspondiente.
Los nombres deben corresponder a los archivos seleccionados. El propio
BatchService valida/vincula las filas; el piloto no inventa relaciones por posición.
Las notas pueden estar en `Nota de gestión`, `nota_gestion`, `notas_gestion`
o `nota_del_gestor` de la misma fila. Las columnas incompatibles quedan explícitas.

El contraste de notas r78 usa el componente especializado existente **después**
de interpretar la conversación. Es literal/contextual sobre ASR y eventos,
no una certificación semántica, acústica o humana de cada afirmación. Sus citas,
SHA y límites se guardan en el metadata privado y Excel productivo.
No recibe autoridad para cambiar la calidad ni se activa un modelo generativo.

`r77/resultado.json`, `r78/resultado.json`, `r78/por_audio/*.json`, los checkpoints
y los Excel de cada motor conservan transcripción, interpretación, evidencias,
reglas, descuentos, dictamen y motivo de revisión. El comparativo identifica
cambios de calidad, etiqueta, score, penalizaciones y errores técnicos. No
suba estos archivos ni `config.local.json` a GitHub: contienen datos privados.

## Prueba de ejecución especializada y tiempos

Además de `EXECUTED`, se exige por audio r78 una llamada a embeddings MiniLM,
una llamada a una **sesión ONNX Runtime real**, identidad del modelo y SHA de la
fuente coincidente con la traza. Sin ello se marca `INCOMPLETE_OR_ERROR`.
Las sondas solo cronometran y devuelven los resultados originales; no
sustituyen predicciones. Se distingue ejecución de consumo de la propuesta y
de cambio de score/calidad. Ejecutar un modelo no implica que todas sus
propuestas deban aprobarse o cambiar una calificación.

Small se mide por llamada y Medium solo cuando el pipeline solicita segunda
escucha. Si no la requiere se registra `NOT_REQUESTED_BY_PRODUCT`, sin lectura
inventada o forzada. También se miden embeddings, head principal y privacidad, carga del especialista,
intérprete, rúbrica, puerta normativa y exportación del lote (incluidos parciales
si el pipeline los genera). Small/Medium incluyen carga/reutilización e IO; el tiempo
del especialista del metadata productivo puede incluir evaluación auxiliar:
**no sume medidas inclusivas como si fueran etapas excluyentes**.
La exportación es del lote, no un tiempo imputado artificialmente a cada audio.

El orden es r77 y después r78, con ASR nuevo e independiente en cada versión.
La caché de sistema operativo no se controla. Si las transcripciones difieren,
el Excel lo marca: un cambio no se atribuye exclusivamente al aprendizaje.
No se afirma precisión humana, mejora funcional, generalización ni cumplimiento
500/8 h solo por completar el piloto. Conserve los resultados para adjudicación.

## Estado de la entrega

El código de ambos motores conserva sus reglas, controles y modelos. Este
paquete no fusiona el PR #7 ni genera instalador. Las pruebas del paquete en
Cloud/Linux se documentan aparte; **no equivalen a ejecución física en Windows 11
ni a validación de sus modelos/audios locales**.

La evidencia actualizada de las pruebas de preparación y sus límites está en
`VALIDACION_PREPARACION.json`. No se aprueban automáticamente modelos reales.
Para activar la política CCC por fecha, sin tocar la instalación actual, consulte
[POLITICA_BRADESCARD.md](POLITICA_BRADESCARD.md).
No contienen resultados de audios reales. Puede realizar el piloto con la
conexión a Internet desconectada; los modelos y dependencias deben existir ya.
