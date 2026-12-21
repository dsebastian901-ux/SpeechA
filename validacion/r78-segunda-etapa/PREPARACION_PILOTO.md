# Preparación final del piloto Windows r78

## Detector ONNX del segundo motor

Dos piezas locales, sin Internet y sin sustituir modelos autorizados:

1. **Encoder MiniLM**: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`,
   revisión `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`, licencia Apache-2.0
   (manifest en `app/conversation_core/sequential/manifest.json`). Archivos y
   SHA-256 esperados: `config.json`
   `6300193cb75e01cf80c96decef7187dfb33094d97cc1490b7ead6ff134476e4e`,
   `tokenizer.json`
   `2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8`,
   `onnx/model_quint8_avx2.onnx`
   `98a01d88b7de996cdea58c32ca71208c09968d143798814b2ea09d3439dc334f`.
   Ya descargado por Daniela; no se vuelve a descargar. Tamaño exacto: el
   preflight lo reporta en bytes al localizarlo (no consta en el repo).
2. **Cabeza especializada** `hechos.int8.onnx` + `version.json`: entrenada en
   la computadora de Daniela (r76, entrenamiento completado y respaldado);
   pesos privados, **no están en el repositorio** y no se publican. Su
   SHA-256 se verifica contra `version.json` al cargar (`detector.py`
   rechaza incompatibilidad). Función: clasifica por segmento los campos
   semánticos del contrato (actor, intención, acción, tiempo, condición,
   aceptación, negación) con márgenes, sobre embeddings MiniLM de 384 dims.

Compatibilidad Ultra 7: ONNX Runtime CPU x64 con modelo quint8 AVX2; sin
aceleración gráfica asumida. Consumo estimado: encoder cuantizado de decenas
de MB en disco y RAM del orden de cientos de MB por instancia; medición real
pendiente en Windows (el preflight y la evidencia registran RAM/CPU).
Dependencias: `onnxruntime`, `tokenizers==0.23.3`, `numpy`, además de
`faster-whisper==1.2.1`, `ctranslate2==4.9.3`, `av==15.1.0`,
`openpyxl==3.1.5` para el lote completo.

**COMPLETO vs DEGRADADO**: el paquete portable ejecuta preflight antes de
procesar audios. COMPLETO solo si dependencias con pines, Whisper
small/medium, MiniLM con SHA correctos y `hechos.int8.onnx` verificado están
presentes. Si falta algo: estado DEGRADADO explícito en pantalla y en la
evidencia JSON, lista de faltantes, y detención antes de audios salvo
aceptación expresa de continuar degradado. Sin pesos, el segundo motor no
interpreta y ningún resultado puede declararse completo.

## Metodología de la ablación (14 casos sintéticos)

- **Resuelto**: resultado determinado y distinto de REVISAR. No implica
  correcto.
- **Acierto**: resultado igual al esperado etiquetado.
- **Error**: resuelto con resultado distinto del esperado (resuelto ≠
  correctamente resuelto: B resolvió 11/14 con 9 aciertos; C 11/14 con 12
  aciertos porque también acierta casos que deja en REVISAR correctamente,
  p. ej. indeterminado).
- **REVISAR**: sin determinación suficiente; destino correcto cuando la
  evidencia no alcanza.
- **Falsa aprobación**: aprobar calidad con resultado distinto del esperado
  o cuando lo esperado era FALLA_GRAVE/REVISAR. Hubo 0 en las 4
  configuraciones sintéticas; no garantiza 0 en producción.

Matriz por caso y configuración: `ABLACION_REVISAR.md` §2 (A normativo
4/14, B conversacional 11/14, C integración 11/14, D +fragmento simulado
13/14). B partió de etiquetas correctas (detector ONNX no ejecutado por
pesos ausentes en este entorno) y D usó fragmento simulado etiquetado.

## Piloto histórico de 23 audios

Preferentemente los 23 que generaron 22 REVISAR. Por audio, la evidencia del
paquete reserva la comparación: histórico, normativo, segundo motor,
integrado, tras escuchas adicionales, evidencia recuperada, causa de
REVISAR restante y segundos de procesamiento. Sin modificar reglas para
reducir REVISAR y sin inventar resultados: los campos se llenan solo en la
corrida Windows real.

## Modalidades y rendimiento

Mismo lote en A (Excel), B (sin Excel) y C (manual), mismo núcleo;
evidencia acústica/transcripción reutilizada entre modalidades cuando es
seguro, sin retranscribir. Sin Excel no penaliza ni desactiva reglas
verificables por audio; cobertura visible. La evidencia registra tiempo
total, por audio, por motor, escuchas adicionales, RAM máxima, CPU, audios
por hora y minutos de audio por minuto de ejecución (estos dos últimos solo
con duraciones reales). Objetivo 500 audios/8 h (62.5/h) no declarado sin
medición Windows 11 Ultra 7/32 GB.

## Regresión definitiva (tras las tres correcciones)

Corrida completa local 2026-12-21, 4 shards, 171 archivos, 1,073.7 s,
fuentes sin cambiar durante la corrida: **4,283 únicas: 4,252 aprobadas,
0 fallidas, 0 errores, 31 omitidas**. Sin nuevas regresiones; el defecto de
mapeo de modalidad y el pin `av==15.1.0` quedan cerrados en esta corrida.

Las 31 omitidas, individualmente por motivo (ninguna cuenta como aprobada):
Tk/display real (17: medium_settings_gui 2, individual_permissions_gui 5,
historical_reports_ui 3, recado_batch_review 2, privacy_confirmation 5).
CMD/Python Windows (8, test_startup_windows), Inno nativo (2),
llama.cpp opcional (2), ChangeTime Windows (1), `onnx` ausente en este venv
(1, specialist_receipts). Para validación Windows deben ejecutarse: las 8 de
arranque CMD, las 17 de Tk/display y ChangeTime (26); `onnx` debe estar en el
entorno productivo. Inno solo aplica al instalador (no autorizado aún) y
llama.cpp es opcional fuera de la ruta autorizada.

## Corrección del preflight Windows (hallazgo real e533300)

En la computadora Windows 11 el paquete dio DEGRADADO: MiniLM
`config.json` presente con `sha256_ok=false` (2,257 bytes),
`tokenizer.json` presente con `sha256_ok=false` (2,203,239 bytes),
`model_quint8_avx2.onnx` ausente, cabeza `hechos.int8.onnx` ausente y
`version.json` no detectado. No se autorizó continuar degradado.

**Causa raíz (error de configuración de búsqueda, no integridad):** el
preflight buscaba `config.json`/`tokenizer.json` genéricos bajo
`data\models` de Whisper y tomaba los de Whisper como MiniLM (esperados
645 y 9,081,518 bytes según `minilm_manual/archivos.json`), y nunca
buscaba en el directorio privado r76 (`models\mini`,
`models\incremental\real01`), donde el lanzador r76 instaló MiniLM con
`verificar_importar.py` y exportó la cabeza entrenada.

**Corrección:** `localizar_modelos_r78.py` + `REPARAR_PREFLIGHT_R78.cmd`
(doble clic, sin PowerShell): búsqueda acotada en privado r75/r76,
Descargas/Documentos/Escritorio, `C:\MRS_Desarrollo\SpeechA` y respaldos
ZIP (solo listados), sin symlinks ni venv; un genérico solo cuenta como
MiniLM con contexto (`mini`/`minilm*`, hermano ONNX o partes, o tamaño
exacto) y SHA-256 exacto, y los de Whisper se reportan rechazados con
ruta y motivo. Localiza el modelo o sus cinco partes `.part000`-
`.part004` y nombres compatibles verificando identidad por SHA; localiza
la cabeza con su `version.json`. Repara solo lo recuperable copiando/
ensamblando archivos verificados a `modelos_reparados_r78`, sin
sobrescribir originales ni descargar. COMPLETO solo con todo verificado
**y** inferencia real MiniLM + cabeza correcta; el informe
`INFORME_REPARACION_PREFLIGHT_R78.json` lista rutas detectadas/esperadas,
hashes esperado/obtenido, faltantes con acción, inferencia y estado
final. Si falta un modelo y no aparece en instalaciones/respaldos, no se
descarga: se documenta origen/licencia/versión/tamaño/hash y se requiere
autorización. Si la cabeza nunca fue generada pero existe `estado.npz`/
respaldo r76, se regenera la exportación desde el estado entrenado sin
reentrenar desde cero, previa autorización. No continuar con los 23
audios hasta COMPLETO con inferencia.
