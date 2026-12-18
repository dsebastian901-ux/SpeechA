# MRS Speech Analytics r76 — entrenamiento local en Windows

Rama `muse/r76-continuidad-speech`, creada desde
`codex/r75-inteligencia-conversacional` (`073f830c`). Respaldo intacto:
`codex/r74-estabilizacion-integral` (`69b68d84`). No se modifican reglas
operativas ni ponderaciones MRS.

## Qué hace esta entrega

`ENTRENAR_R76.cmd` (raíz del repositorio) ejecuta `lanzador.py`, que orquesta
las piezas ya existentes en r75 sin crear una arquitectura nueva:

1. Localiza el directorio privado, el ZIP histórico o el respaldo, prepara
   automáticamente `corpus/` + `annotations/` fuera de Git (reconstrucción
   con los scripts existentes si faltan) y verifica conteos:
   DEVELOPMENT 2,149, VALIDATION 737, RESERVED_TEST 657; anotaciones asistidas
   3,475 fragmentos en 1,541 conversaciones, `RULE_ASSISTED_TEXT`,
   `human_verified=false`. Si los conteos difieren, se detiene: no reconstruye
   corpus ni usa datos sintéticos como sustituto.
2. Localiza MiniLM ya descargado por Daniela (`config.json`, `tokenizer.json`,
   `model_quint8_avx2.onnx` o sus cinco partes `.part000`–`.part004`) y lo
   verifica e importa con `minilm_manual/verificar_importar.py
   --compatibilidad` (tamaño, SHA-256 e inferencia ONNX CPU 384). **No descarga
   MiniLM.**
3. Ejecuta por fases el entrenador existente
   `reconstruccion_entrenar.py`: `backbone`, `seeds` y `real` (real01), con el
   respaldo privado síncrono que ese entrenador ya genera tras cada fase en
   `mrs-r75-respaldos/` junto al directorio privado. Las fases completadas se
   omiten al reanudar; una fase parcial se aparta con sufijo `-parcial-…`,
   nunca se borra.
4. Comprueba restauración e inferencia con `restaurar_reconstruccion.py`
   (`probe` + `verify`): estados incrementales, optimizadores y salidas ONNX.
5. Si existen rondas selladas en `<privado>/evaluation/<ronda>/`
   (`inputs.jsonl`, `references.jsonl`, `references.sha256`), evalúa control
   r74 y candidato real01 con `evaluar_reconstruccion.py` y resume conteos,
   convenios/compromisos, privacidad, tiempo y memoria en el informe privado.
   Si no hay rondas selladas, lo declara y no inventa referencias.
6. Genera un respaldo privado final `MRS_R76_Final_<fecha>.zip` fuera del
   repositorio y un `informe_r76.json` privado con conteos, fases, huellas y
   limitaciones.

La integración funcional r75 ya existente (interlocutores, intenciones,
memoria conversacional y financiera, convenios/parcialidades,
recados/negativas, privacidad, dictaminación y notas contra conversación) se
conserva tal cual; esta entrega no repite esos desarrollos ni los promueve a
producción. El candidato sigue siendo asistido hasta contrastarlo con
referencias independientes adjudicadas.


## Dependencias: conjunto compatible por Python y venv independiente

El conjunto original r75 (`onnxruntime==1.32.0`, `tokenizers==0.23.3`,
`numpy==2.5.5`, `jsonschema==4.23.0`, `torch==2.6.0`, `onnx==1.19.1`)
solo coexiste en **Python 3.12/3.13 x64**: `numpy 2.5.5` exige
Python >=3.12, `onnxruntime 1.32.0` no tiene wheel cp310 y
`torch 2.6.0`/`onnx 1.19.1` no tienen wheel cp314. Verificado contra PyPI
(`requires_python` + wheel `win_amd64` de cada pin) el 2026-12-16; los
conjuntos están en `requirements-win64.txt` con marcadores de entorno:

| Python x64 | onnxruntime | numpy | Resto de pines |
|---|---|---|---|
| 3.12 / 3.13 | 1.32.0 | 2.5.5 | tokenizers 0.23.3, jsonschema 4.23.0, torch 2.6.0, onnx 1.19.1 |
| 3.11 | 1.32.0 | 2.4.6 | iguales |
| 3.10 | 1.23.2 | 2.2.6 | iguales |

El lanzador detecta versión y arquitectura de los Python instalados
(`MRS_PYTHON`, intérprete actual, py launcher `py -3.12/-3.13/-3.11/-3.10`
y PATH), prefiere 3.12 x64 y **no instala Python**. Crea o reutiliza un
entorno virtual independiente `mrs-r76-venv-pyXX` junto a la carpeta
privada (fuera del repositorio y del programa operativo; un venv corrupto
se aparta con sufijo `-parcial-…`, no se borra). Antes de instalar verifica
la disponibilidad real del conjunto completo con
`pip install --dry-run --only-binary=:all:`; si ese conjunto no resuelve,
prueba el siguiente conjunto compatible definido y nunca da por buena una
instalación a medias. Después valida las importaciones de todas las
dependencias y una inferencia ONNX CPU de humo con un modelo mínimo
generado en memoria (sin descargar MiniLM ni usar datos reales), y continúa
automáticamente con la importación de MiniLM y el entrenamiento por fases
usando el Python del venv.

Si el corpus ya está reconstruido (1,541 conversaciones y 3,475
fragmentos), la preparación lo detecta y **no lo reconstruye**: conserva
corpus y anotaciones tal cual. Sin autorización de instalación (respuesta
N) no se crea ni modifica el venv y la ventana queda abierta.

## Qué debe ejecutar Daniela en Windows

1. Actualizar el repositorio a la rama `muse/r76-continuidad-speech` y cerrar
   el programa MRS.
2. Ejecutar seleccionando directamente el ZIP del corpus histórico y la
   carpeta MiniLM ya descargada (también puede arrastrar ambos, en ese
   orden, sobre `ENTRENAR_R76.cmd`):

   ```bat
   ENTRENAR_R76.cmd "C:\ruta\MRS_Corpus_Historico_Privado.zip" "C:\ruta\MiniLM"
   ```

   Opcionalmente, un tercer argumento fija dónde preparar el directorio
   privado (por defecto `Documentos\mrs-r76-privado`):

   ```bat
   ENTRENAR_R76.cmd "C:\ruta\MRS_Corpus_Historico_Privado.zip" "C:\ruta\MiniLM" "C:\MRS_privado"
   ```

   Sin argumentos busca `MRS_Corpus_Historico_Privado.zip` y MiniLM en
   Descargas, Documentos y Escritorio (y un nivel de subcarpetas); si no
   localiza el ZIP, pide su ruta en la ventana. También sigue aceptando el
   directorio privado ya restaurado como primer argumento.
3. La preparación es automática e idempotente: si falta el directorio
   privado, reconstruye las particiones reales con
   `reconstruir_corpus.py` y las anotaciones asistidas con
   `anotar_reconstruccion.py` + `reforzar_reconstruccion.py` (scripts
   existentes r75; `RULE_ASSISTED_TEXT`, `human_verified=false`, sin
   etiquetas históricas). Si solo faltan las anotaciones, reconstruye solo
   esa parte. Un ZIP de respaldo con `MANIFEST_BACKUP.json` se restaura con
   `respaldo_privado.py`. Todo ZIP se valida contra rutas fuera del destino
   (zip-slip) antes de extraer o leer miembros. Nada se borra: lo parcial
   se aparta con sufijo `-parcial-…`.
4. Preparados los archivos, continúa solo: importa MiniLM con
   `verificar_importar.py` (sin descargarlo) y ejecuta el entrenamiento por
   fases, la comprobación de restauración, la evaluación de rondas selladas
   si existen y el respaldo privado final.
5. Errores diferenciados y ventana siempre abierta al terminar (también si
   responde N): código **3** = dependencias Python (solo ahí el CMD ofrece
   instalar el conjunto compatible en el venv independiente r76), **4** = archivo faltante (ZIP, corpus,
   anotaciones o MiniLM), **5** = datos/conteos no válidos, **2** = otra
   configuración o etapa. `MRS_R76_SIN_PAUSA=1` omite la pausa para
   automatización.
6. Al terminar, conservar en privado `informe_r76.json`, la carpeta
   `mrs-r75-respaldos/` y `MRS_R76_Final_<fecha>.zip`. **No subir a GitHub**
   corpus, transcripciones, audios, notas, pesos ni respaldos.

## Validación y límites (sin declarar mejoras)

- Las referencias r75 disponibles son lecturas asistidas provisionales,
  `human_verified=false`, con inspección histórica desconocida; no acreditan
  independencia ni precisión poblacional. La comparación pareada contra r74
  solo es válida con referencias selladas antes de inferir y, para afirmar
  mejora, con adjudicación humana independiente.
- Métricas a reportar por ronda: precisión, sensibilidad, convenios omitidos,
  compromisos falsos, fallas graves, REVISAR, velocidad y memoria. Cero
  compromisos falsos omitiendo todos los convenios no es mejora.
- El objetivo de 500 audios en 8 horas (57.6 s/audio incluyendo ASR) **no**
  queda verificado por el entrenamiento textual; requiere medición desde
  audio con Whisper local en el equipo objetivo.
- Los pesos reconstruidos no son idénticos a los originales perdidos y el
  candidato no se selecciona automáticamente.

## Pruebas del lanzador

```bat
cd validacion\r76-continuidad-speech
python -m unittest test_lanzador -v
```

Las pruebas usan fixtures temporales de conteo/procedencia; no son corpus, no
entrenan y no evidencian comprensión semántica.

## Corrección de respaldo Windows/POSIX y reanudación

El respaldo por etapa fallaba en Windows con
`ValueError: Inventario del respaldo incorrecto`: las claves del manifiesto
se generaban con `str(p.relative_to(root))` (separadores invertidos) mientras
los miembros ZIP usan separadores POSIX. Ahora manifiesto y miembros se
escriben con `Path.as_posix()` y, al leer, los manifiestos antiguos con
separadores invertidos se normalizan sin invalidar respaldos ya creados.
Se conservan SHA-256, tamaños, inventario exacto y rechazo de rutas
absolutas, de unidad, `..` y duplicados tras normalizar. La restauración
extrae miembro a miembro validando cada destino (sin zip-slip) en Windows y
Linux, y `sync_code` filtra rutas POSIX igual en ambos sistemas.

Reanudación sin reiniciar: antes de entrenar, el lanzador inventaría y
verifica pesos/estados ya generados, gestiona los `.part` de respaldos
fallidos (promueve el que verifica completo; aparta con sufijo trazable el
incompleto; nunca borra un respaldo válido) y reporta en
`informe_r76.json` la recuperación y la etapa desde la que se reanuda. El
lanzador ya no aparta modelos parciales recuperables: el entrenador verifica
cada sub-etapa backbone (`media`/`secuencia`/`contraste`) y, si está
completa, carga pesos, estado del optimizador y RNG para continuar con la
siguiente; semillas y real01 completos se reutilizan tras verificar hashes
de `estado.npz`/`registro.json`/`hechos.int8.onnx`. Solo una etapa
incompleta no verificable se aparta con sufijo `-parcial-…` y se reentrena
esa etapa, sin reconstruir el corpus ni descargar MiniLM.

Pruebas: `test_respaldo_r76.py` (13) cubre creación/verificación/
restauración, manifiesto antiguo Windows, miembros con separadores
invertidos, inventario/SHA/tamaño alterados, rutas inseguras y duplicados,
`.part` válido/inválido, reutilización y reanudación tras interrupción;
suite completa del lanzador: 39 ejecutadas, 38 correctas, 1 omitida.

## Validación r76 tras el entrenamiento (VALIDAR_R76.cmd)

El entrenamiento local finalizó correctamente en Windows (1,541
conversaciones, 3,475 fragmentos, MiniLM verificado, backbone/seeds/real
completados, restauración verificada, cinco respaldos por etapa y respaldo
final). **No se repite el entrenamiento.**

Doble clic en `VALIDAR_R76.cmd` (raíz del repositorio), sin pedir rutas:
detecta el directorio privado ya entrenado, reutiliza el entorno Python
r76 ya instalado (`mrs-r76-venv-py312` si existe) y genera
`informe_validacion_r76.json` anonimizado en la carpeta privada. La ventana
queda abierta al terminar o ante error; códigos 3 dependencias, 4 archivo
faltante, 5 datos/modelos no válidos.

Qué hace `validar.py`:

1. **Aprendizaje:** inventario con SHA-256 de modelos, etapas verificadas
   por hashes, estados incrementales (`gram`/`rhs`), contenedores de
   optimizador/RNG, aportaciones de `registro.json`/`learning.json`,
   respaldos privados e inferencia real de humo. Sin textos en el informe.
2. **Muestras y referencias:** usa las 737 conversaciones de VALIDATION y
   las 657 de RESERVED_TEST (solo clave y texto; las etiquetas de gestores
   nunca entran). Construye referencias con
   `anotar_reconstruccion.annotate` y las sella con SHA-256 antes de
   predecir, en `evaluation/r76-validacion/<partición>/` del directorio
   privado.
3. **Comparación pareada:** control r74 (`integral.run` sin modelo
   aprendido) contra candidato r76 (`Detector` real01) con las mismas
   entradas. Métricas agregadas por partición y sistema: interlocutores,
   intenciones, convenios, pagos condicionados, negativas, recados,
   desconocimiento, divulgación, cambios de interlocutor, dictaminación
   (distribución de calidad), convenios omitidos, compromisos falsos,
   fallas graves omitidas, falsos aprobados y REVISAR innecesarios, con
   conteos evaluados/no adjudicados/no soportados y tiempos.
4. **Integración:** comprueba que los eventos aprendidos alimentan memoria
   conversacional (planes), memoria financiera y motor de resolución, sin
   cambiar reglas ni ponderaciones MRS.
5. **Audio:** si localiza audios reales y un modelo Whisper local
   (`MRS_R76_WHISPER` o `models/whisper`), mide ASR + semántica +
   normativa por audio y proyecta el objetivo de 500 audios en 8 horas
   desde la mediana; si falta algo, lo declara sin inventar cifras.

### Limitaciones de las referencias (leer antes de concluir)

Las referencias automáticas son `RULE_ASSISTED_TEXT`,
`human_verified=false`: salen de extractores heredados MRS que comparten
familia de reglas con el control r74, y el historial de inspección de
VALIDATION/RESERVED_TEST es desconocido. **No acreditan independencia ni
mejora funcional**, y parcialidades, reestructuras, fallas graves y
dictaminación quedan sin adjudicar. Cada partición genera
`plantilla_adjudicacion.jsonl` privada; si una persona la completa como
`referencias_humanas.jsonl` con `origin=HUMAN_CONFIRMED` y
`human_verified=true` para todas las claves, la siguiente ejecución la usa
y la etiqueta como humana. Sin eso no se declara mejora ni se genera
instalador.

Compartir solo `informe_validacion_r76.json`. No subir a GitHub corpus,
transcripciones, audios, referencias, predicciones, pesos ni respaldos.

Pruebas: `test_validar.py` (12) con fixtures y motor falso; suite completa
lanzador + respaldo + validación: 51 ejecutadas, 50 correctas, 1 omitida
(inferencia ONNX real del venv Windows).

## r77 — integración efectiva y diagnóstico (rama experimental)

Resultados reales de validación (1,394 conversaciones, referencias asistidas
`human_verified=false`): interlocutores 92.0%→98.2%, intenciones
49.1%→65.4%, negativas correctas 5→54, convenios correctos 2→9, convenios
omitidos 143→136, compromisos falsos 0→5, falsas alertas de divulgación
280→318, REVISAR 1,203→1,203 y distribución de calidad idéntica.

Causa raíz en código: el validador ejecutaba ambas versiones con contexto
operativo vacío (sin Excel) y duración cero, y `integral.decision()` copiaba
la clasificación de calidad r74 salvo una ruta crítica estrecha, así que la
evidencia aprendida no llegaba a la puerta de calidad. Además, divulgación
contaba atribución/receptor pendientes como falsas alertas y el receptor
inicial era el rol r74, no el interlocutor resuelto.

Correcciones r77 sin tocar reglas ni ponderaciones: la evidencia aprendida
con vínculo entra a la misma puerta `shared_quality_decision`; convenios
aceptan aceptación elíptica vinculada y planes multiparte
(parcialidades/reestructuras) con actor titular y sin condiciones ni
retractación posterior; privacidad actualiza el receptor con quien negocia
y solo `POSIBLE_DIVULGACION_DEL_GESTOR` cuenta como alerta de divulgación
(pendientes se cuentan aparte y siguen en REVISAR).

`DIAGNOSTICAR_R76.cmd` (doble clic) usa solo VALIDATION, detecta directorio
privado, Excel operativo y Whisper operativo, genera
`informe_diagnostico_r76.json` anonimizado con causas de REVISAR/convenios/
privacidad, muestra humana estratificada privada y registro de una nueva
muestra final independiente. RESERVED_TEST no se usa para ajustar. Sin
instalador hasta demostrar mejora con referencias humanas.

### Prueba operativa r77 (PROBAR_R77.cmd)

El diagnóstico local (737 conversaciones, 639 en REVISAR, 334 con falta de
integración, 363 con interpretación diferente y calidad idéntica, 63 con
errores de propagación) no cumplió el objetivo operativo: Excel localizado
con cero registros relacionados, Whisper no localizado y cero audios. Causas:
el diagnóstico buscaba el Excel junto al directorio privado y relacionaba por
clave histórica anonimizada, que no es identificador del Excel; y buscaba
Whisper junto al privado, no en `data/models` del programa operativo.

`PROBAR_R77.cmd` (doble clic, misma rama r77) corrige eso sin repetir el
entrenamiento ni modificar el programa operativo:

1. **Excel operativo** con el lector existente
   `app.services.relation_service.RelationService`. Formatos admitidos por
   Speech Analytics: libros `.xlsx`/`.xlsm` con una hoja de relación de
   columnas obligatorias `archivo_original/gestor/estatus_grabacion/
   nombre_final` (opcionales reales de MRS y hoja de catálogo de estatus
   opcional). La hoja se detecta por encabezados y contenido, con cualquier
   nombre de pestaña: normaliza acentos, mayúsculas, espacios y guiones,
   admite títulos antes de la fila de encabezados y, si hay varias hojas
   compatibles, permite elegirla por número o nombre (`--hoja-excel` en
   modo no interactivo; sin elección, la de mayor puntaje de forma
   determinista). Si ninguna hoja es compatible, muestra las columnas
   obligatorias faltantes por hoja. Selector manual si la detección
   automática no relaciona; mapeo explícito audio/checkpoint↔Excel por
   nombre de audio o `id_llamada`, con ambigüedades reportadas. Un Excel
   incompatible o con cero coincidencias se rechaza con error claro y
   permite elegir otro sin cerrar el proceso ni reseleccionar audios ni
   Whisper; nunca se acepta en silencio ni se asume que la clave histórica
   sea el identificador. El Excel original nunca se modifica.
2. **Whisper y audios**: localiza `small`/`medium` existentes en
   `C:\MRS_Desarrollo\SpeechA\proyecto\MRS_Speech_Analytics_v3.6.19_Revision\data\models`
   (y variantes), respeta `WHISPER_MODEL` de la configuración operativa y
   permite elegir modelo, carpeta/ZIP de audios y Excel. No descarga modelos.
3. **Comparación triple** r74/r76/r77 sobre las mismas entradas de
   VALIDATION: r76 desde sus predicciones reales guardadas (no emulado),
   trazabilidad por hashes del modelo entrenado y transiciones de calidad,
   midiendo por separado comprensión, dictaminación y calidad.
4. **Muestra humana ciega**: las 140 conversaciones seleccionadas se
   convierten en Excel privado de revisión con evidencias y campos de
   confirmación/corrección, sin predicción de ninguna versión; la clave de
   correspondencia va en archivo privado separado. Nunca se publica.
5. Genera `informe_prueba_r77.json` anonimizado con resultados comparativos,
   causas de REVISAR y tiempos reales ASR + semántica/normativa por audio.

6. **Dependencias, precarga y checkpoints**: la prueba real de 50 audios
   falló con `ModuleNotFoundError: faster_whisper` porque el venv r76 solo
   tenía el conjunto de entrenamiento y cada audio creaba un
   `WhisperRecognizer` nuevo. Ahora, antes de procesar, se verifica el
   inventario integral que la prueba importa (faster-whisper, ctranslate2,
   av, huggingface-hub, tokenizers, onnxruntime, numpy, openpyxl,
   jsonschema, onnx, torch) y, si falta algo, se ofrece instalar el
   conjunto compatible verificado (faster-whisper 1.2.1, ctranslate2 4.9.3,
   av 15.1.0, openpyxl 3.1.5 + conjunto r76) solo en el venv independiente,
   con resolución completa `--dry-run` previa. Whisper se importa y el
   modelo local elegido se precarga una sola vez y se reutiliza en todo el
   lote. Cada audio deja checkpoint privado bajo la identidad del lote
   (hashes de audios + Excel + modelo + configuración): al reejecutar se
   saltan los completados válidos, un lote distinto no mezcla checkpoints,
   un error por audio no pierde el lote y tras cada audio se guarda
   atómicamente `informe_prueba_r77_parcial.json` anonimizado; Ctrl+C deja
   el avance recuperable.

7. **Rendimiento, recuperación completa y validación operativa** (equipo
   objetivo Intel Core Ultra 7, 32 GB RAM; objetivo 500 audios en ocho
   horas sin sacrificar calidad): se eliminó la limitación fija
   `cpu_threads=4`. Se detectan núcleos físicos/lógicos y RAM y se derivan
   configuraciones de trabajadores concurrentes x hilos por instancia con
   presupuesto total de hilos (reserva 2 para SO/operativo) y de RAM
   (reserva 8 GB); una configuración pedida con `--trabajadores`/`--hilos`
   se valida contra esos presupuestos. Estrategias `--estrategia
   small|medium|hibrida` (híbrida = Small + segunda escucha focalizada con
   Medium solo ante segmentos de baja confianza o impacto normativo
   REVISAR/FALLA_GRAVE/convenio-recado sin confirmar, con activaciones
   registradas). `--comparar-rendimiento` mide las configuraciones
   candidatas con una muestra breve de audios reales sin caché ASR y elige
   por tiempo de pared; sin medición se usa la configuración conservadora
   documentada (2 trabajadores si caben). Una instancia precargada por
   trabajador se reutiliza en todo el lote. Se miden tiempo total de pared
   y por etapa, duración de audios, factor de tiempo real, RAM pico/promedio
   muestreada y rendimiento por lote/configuración; el objetivo 500/8 h se
   proyecta desde el tiempo total real y solo se declara verificado con
   500 audios completados en <= 8 h. Checkpoints atómicos también para las
   737 conversaciones históricas (no se repiten comparaciones verificadas),
   identidad con hashes completos del modelo aprendido, motor, versiones y
   configuración, y caché de transcripción separada de la evaluación
   normativa (reanalizar no retranscribe; solo invalida si cambia audio,
   modelo Whisper o configuración ASR). r74 y r77 usan la misma
   transcripción por audio; r76 se compara en el histórico con sus
   predicciones guardadas y en audio nuevo se declara no disponible, no se
   emula. El informe separa audios relacionados con Excel de los sin
   relación y reporta convenios, negativas, recados, fallas graves,
   falsos aprobados (histórico pareado; en audio sin referencia humana
   quedan no adjudicados) y REVISAR. `revision_humana_ciega.xlsx` nunca se
   sobrescribe perdiendo adjudicaciones: se conservan por id, se completa
   solo lo faltante y un cambio de estructura deja respaldo previo.
   Corregida la advertencia de openpyxl sobre `alignment.copy`.

8. **Comparabilidad benchmark/corrida e integración efectiva** (tras la
   prueba híbrida real: benchmark 44.23 audios/hora vs corrida completa
   7.67): la causa era de medición, no del equipo. El benchmark anterior
   solo transcribía Small en la muestra —sin evaluación normativa
   r74/r77, sin segunda escucha Medium, con la precarga fuera de la
   pared— mientras la corrida completa suma normativa por audio (y otra
   vez tras la segunda escucha), segundas escuchas **completas** con un
   solo Medium compartido y checkpoints. Ahora `--comparar-rendimiento`
   mide el pipeline completo (ASR + normativa + segunda escucha
   focalizada) y declara alcance incluido/excluido; la cifra solo-ASR
   se reporta como no comparable. El informe trae desglose exacto por
   etapa (Small, Medium/segundas escuchas, normativa primera/segunda y
   r74/r77, checkpoints/E/S, cola, precarga, identidad/hashes,
   histórico 737, benchmark) con trabajo vs pared y factor de
   concurrencia. `--comparar-estrategias` compara Small, Medium e
   híbrido con exactamente los mismos 3 audios y condiciones, caché ASR
   fría declarada. La segunda escucha re-escucha solo fragmentos
   inciertos con contexto acotado (±5 s, fusión trazable); completa
   solo si no hay timestamps, los fragmentos cubren >60% o el fragmento
   no decodifica, siempre registrado. RAM y CPU se miden de verdad
   (proceso y sistema, muestreo en segundo plano, pico/promedio; null si
   la fuente no existe, nunca estimación). Integración de calidad: la
   evidencia aprendida actualiza negociación/estatus/interlocutor/recado
   en el metadata de la misma puerta MRS (antes la negociación quedaba
   con bloqueos r74 y el histórico pasaba duración 0, que marcaba
   INVALID_DURATION en las 737); bloqueos de seguridad intactos,
   reglas/penalizaciones/ponderaciones sin cambio, ausencia de Excel
   marcada SIN_CONTEXTO_EXCEL sin penalizar ni inventar coincidencia.
   No se solicita otra prueba masiva: la validación siguiente es pequeña
   (3 audios, `--comparar-estrategias --comparar-rendimiento`).

Pruebas: `test_prueba_r77.py` (38) con fixtures de Excel operativo, cero
coincidencias, mapeo audio-checkpoint-Excel, Whisper small/medium, ZIP
seguro, comparación triple, Excel ciego sin fuga de predicción, hojas con
nombres distintos y reintento de Excel, dependencia faltante detectada
antes del lote con instalación compatible, precarga única y reutilización,
checkpoint/reanudación, cambio de lote sin mezcla, parcial atómico tras
error e interrupción recuperable, recursos/presupuestos Ultra 7 32 GB,
benchmark por pared real, concurrencia con instancias reutilizadas,
caché ASR separada, híbrida con segunda escucha registrada, histórico
737 con checkpoints sin repetir ni mezclar, hashes completos, resumen
operativo separado por Excel, revisión humana sin sobrescribir
adjudicaciones, benchmark de pipeline completo comparable, estrategias
con los mismos 3 audios, segunda escucha por fragmentos, monitor
RAM/CPU real, desglose de etapas e integración aprendida con
seguridad intacta; suite completa 102 ejecutadas, 101 correctas, 1 omitida (inferencia ONNX real del venv Windows). Compartir
solo `informe_prueba_r77.json`. Objetivo operativo todavía no demostrado;
sin instalador definitivo.
