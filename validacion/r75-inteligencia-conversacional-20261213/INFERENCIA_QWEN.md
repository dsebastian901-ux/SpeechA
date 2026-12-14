# Primera evaluación local de Qwen en r75

Base de GitHub `44defeb`. El registro previo de MODELOS.json corresponde a la etapa sin pesos. Se conservan las expectativas, las particiones y la comparación previa de r74 sin cambios.

## Acceso y artefactos

La versión activa coincidió con la última publicada (`cecfgver_6b1f48cbb99c819c91456819257c5c63`). Los siete dominios estaban en la política efectiva. La consulta HEAD a la raíz obtuvo HTTP 200 en huggingface.co y us.aws.cdn.hf.co, 404 en cas-server.xethub.hf.co y 403 en cas-bridge.xethub.hf.co y transfer.xethub.hf.co. El proxy rechazó CONNECT con 403 para cdn-lfs.huggingface.co y cdn-lfs-us-1.huggingface.co. Una respuesta de la raíz no acredita acceso a todos los recursos.

Se descargaron [Qwen2.5-0.5B-Instruct Q4_K_M y su licencia Apache 2.0](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/tree/9217f5db79a29953eb74d5343926648285ec7e67). El GGUF coincide con el tamaño publicado de 491400032 bytes y el SHA-256 de LFS. El ejecutor fija ambas huellas. Los pesos oficiales de google/gemma-3-270m-it y meta-llama/Llama-3.2-1B-Instruct respondieron HTTP 401 GatedRepo. Se requiere acceso concedido y autenticado para evaluarlos.

## Método

Tres diálogos sintéticos nuevos con expectativas fijadas en el ejecutor antes de la inferencia. Se ejecutan dos tareas por diálogo con los mismos pesos y sin pasar la predicción a la tarea de notas. Se valida el esquema y el anclaje antes de aceptar una respuesta. Cada tarea se mide por separado, incluyendo la carga inicial en la primera. El pico RSS es acumulado del proceso Linux.

Para reproducir en CPU con llama-cpp-python 0.3.16 y jsonschema 4.23.0, colocar el archivo qwen2.5-0.5b-instruct-q4_k_m.gguf como q.gguf junto a LICENSE y ejecutar desde esta carpeta `python controles_qwen.py /ruta/al/directorio`. Se usaron dos hilos, contexto de 8192 y límite de salida de 2048 tokens.

Los ocho textos reservados no estaban disponibles en este entorno. Se necesitan las fuentes privadas para cotejarlas con PARTICIONES.json antes del comparativo. Sin evaluación acústica adicional, medición de falsos aprobados ni selección productiva.

## Resultado

Una carga y seis inferencias locales. Ninguna produjo una salida admisible. Las tres conversaciones y la tercera nota citaron segmentos desconocidos. En las dos primeras notas el validador no pudo localizar una cita única. Los errores impidieron obtener dictámenes y verificar las notas. No se recomienda seleccionar esta configuración. El resultado mide la validez de la evidencia en estos controles y no estima precisión sobre llamadas reales.

| Control | Conversación (s) | Nota (s) |
|---|---:|---:|
| Aceptación | 27.582 | 19.998 |
| Negativa | 25.952 | 35.873 |
| Desconocimiento | 23.796 | 11.709 |

[Registro por tarea](QWEN_CONTROLES.jsonl) y [ejecutor](controles_qwen.py). El verificador de notas abortó antes de entregar métricas internas, por lo que para ellas se conserva solo la medición externa.
