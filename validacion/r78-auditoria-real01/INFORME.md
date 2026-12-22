# Auditoría independiente r78 — real01

Base: `4bee4ce8b347d4afcec0b41c1e9f54098f72054e`, `muse/r78-cierre-operativo`. Corrección en rama independiente `codex/r78-auditoria-real01`. **No se declara cierre operativo.**

## Qué se puede acreditar sobre la entrega anterior

La petición aporta un extracto del informe, no el ZIP entregado ni el JSON completo. No es posible acreditar que Windows ejecutó el paquete correspondiente a 4bee4ce. Tampoco se puede distinguir retrospectivamente entre un ZIP anterior, archivos mezclados, bytecode antiguo o un informe conservado de otra ejecución.

La lectura del commit sí permite concluir que, con manifiestos honestos, su localizador no elige una carpeta `semillas`; además, `_copy_identity` aparta un destino con hash distinto. Por ello la combinación descrita (semillas seleccionada + destino distinto conservado como `ya_existia_no_sobrescrito` + COMPLETO) **no se reproduce en una ejecución limpia de esos controles de 4bee4ce**. No se atribuye sin evidencia a un fallo del modelo.

Se encontró además un riesgo concreto de empaquetado: el constructor heredado `validacion/r78-windows11/crear_paquete.py` fija `VERSIONS['r78']='9f67cb3'`. Un ZIP generado con ese constructor contiene ese motor antiguo, aunque los scripts externos sean más recientes. Sin el ZIP original no se afirma que ese fuera el constructor utilizado en la entrega cuestionada.

El nuevo auditor `identificacion_paquete.py --anterior RUTA` compara los scripts críticos y el código completo del motor contra 4bee4ce, y muestra el commit declarado en PAQUETE.json. No ejecuta el paquete anterior ni extrae sus modelos. Una coincidencia de algunos scripts no certifica todo el paquete ni qué código ejecutó Windows.

## Defectos independientes comprobados y corregidos

| Hallazgo | Corrección |
|---|---|
| La identidad dependía del nombre real01 y de manifiestos auto-declarados | Se exige también el SHA real01 autorizado por la usuaria: `a479b4dbc3bc011742f01c224f9e7b322f83f091eb8d91beae3abf88d0b5bf49`. Copiar privacy y ajustar un manifiesto no acredita real01 |
| MiniLM reparado podía aceptarse por existir el archivo | Se verifican nuevamente todos los SHA efectivos en el destino; no basta origen ni presencia |
| El reparador podía alterar la copia contaminada existente | Se conserva toda la carpeta existente y se utiliza otra carpeta nueva `-verificado-...`; las rutas efectivas se propagan a la inferencia |
| Comprobar el hash antes de abrir la ruta en ORT no prueba los bytes realmente cargados | La sesión se construye con los mismos bytes comprobados. El recibo nace después de `run()` real y contiene hash, tamaño y sesión; privacy es auxiliar y no cuenta como cabeza principal |
| El CMD podía anunciar éxito por una salida 0 incluso de `--help` | La consola ya no infiere COMPLETO de un código de salida; el estado pertenece al informe Python y su recibo |
| El padre confiaba en `ok` del subproceso sin exigir salida 0 y recibo | Ambos son obligatorios; también las pruebas de MiniLM y Small/Medium. Un booleano aislado no acredita inferencia |
| El registrador portable no transcribía ni calificaba audios | Su salida no acredita procesamiento y devuelve bloqueo para una corrida real. INICIAR apunta al controlador genuino existente, BatchService, configurado para 23 audios |
| El piloto genuino estaba fijado a 20 | Se conserva ese contrato para sus usuarios y se añade la cantidad explícita 23, con entradas reales, copias/hash de originales, perfil aislado, evaluación, exportación y comprobación final |
| La ruta productiva podía cargar una cabeza distinta de la comprobada | También se instrumentan las sesiones realmente usadas por BatchService y se guardan recibos por audio. Si falta ese recibo, no se acredita el especialista |
| Riesgo de scripts mezclados o pyc conservado | Paquete fijado a un commit, SHA de todos los archivos, identificación visible y prefijo de bytecode nuevo/no escrito antes de importar los módulos operativos |
| Pines de entorno discordantes con el lock distribuido | Se acepta CTranslate2 4.8.5 del lock intacto y se conserva 4.9.3 admitido antes; ninguna otra versión se autoriza. Se mantiene la prueba de inferencia. No se cambia el binario ni el primer motor |
| Reparación del entorno incompatible con la instrucción actual | Los puntos de entrada solo reutilizan el venv validado. No ofrecen instalación, no ejecutan pip ni crean un venv durante esta operación |

Semillas rechazada: `1bc193a5bc7ee2a4206dc934a9d960162db526b4ba7cc076e6ee9b16cc766420`. Las otras comprobaciones conjuntas de version.json, etiquetas, estado, registro, learning y reconstruction se conservan. No se modifican pesos.

## Evidencia y límites

Las regresiones recrean el escenario estructural: original real01 disponible, semillas disponible y copia contaminada en `modelos_reparados_r78/incremental/real01`. Verifican selección, destino nuevo, preservación de originales y bloqueo ante recibos falsos/incompletos. Se demuestra también un caso que 4bee4ce aceptaba por manifiesto auto-declarado y la reproducción de bytecode obsoleto con igual tamaño y fecha.

Los originales privados cuyos hashes se facilitaron no están presentes en este entorno; los fixtures de esos tests NO son esos pesos. Se prueba la topología del escenario y el anclaje a los hashes autorizados, sin pretender reproducir sus bytes ni obtener sus SHA por simulación.

Hay una prueba con una sesión ONNX Runtime real y un grafo mínimo Identity: su recibo sigue identificando los bytes cargados aunque cambie después el archivo. Es prueba de integridad/instrumentación, **no inferencia semántica con pesos MRS entrenados ni procesamiento de clientes**. Muestrear 23 archivos en un test tampoco equivale a procesar 23 audios reales.

La operación real usa el controlador existente `validar.py`, con BatchService y recibos por audio. Se mantiene separado r77 como referencia y r78 con sus pesos existentes. No cambia el cálculo normativo, la dictaminación, calificación, reportes productivos ni Whisper. Las fuentes completas del producto se contrastan contra 4bee4ce; el detalle y los resultados finales de regresión se publican en RESULTADOS.json.

No están aquí los 23 audios reales, Whisper Small/Medium ni el MiniLM/cabeza completos necesarios. El único archivo MiniLM encontrado en la raíz privada documentada es config.json. No se descargan ni reconstruyen modelos para esta auditoría. **El cierre operativo sigue bloqueado por falta de esos archivos en este entorno y por la ejecución verificable de los 23 en Windows 11.** No se inventa esa ejecución, precisión, rendimiento 500/8h ni aceptación física.

## Entrega y operación

Un solo ZIP correctivo, sin dependencias, modelos, datos ni instalador. Su manifiesto fija el commit del código y todos sus SHA. Extraer en carpeta nueva y seguir LEEME.md. REPARAR comprueba componentes; INICIAR usa el controlador real de 23. PAQUETE VERIFICADO es integridad del código, COMPLETO es solo preflight técnico con inferencia acreditada; ninguno significa cierre operativo.

No se fusiona ni sobrescribe la rama de origen. No se modifican modelos originales, respaldos, checkpoints ni venv. Las pruebas y reportes privados se mantienen fuera de GitHub; solo se publican código, hashes de referencia y evidencia estructural/sintética identificada como tal.
