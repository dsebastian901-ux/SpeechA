# Reproducción y validación humana

Los pesos derivados de conversaciones privadas, la página con textos reales, los archivos de revisión y los vectores quedan fuera de GitHub. Solo se publica la plantilla vacía. Se requiere Python 3.12 y las dependencias del proyecto y de requirements-hybrid.txt. Para entrenar añadir requirements-train.txt. La ejecución de referencia usó torch 2.6.0+cpu y onnx 1.19.1, con dos hilos para entrenamiento. La inferencia usa ONNX Runtime en CPU y no requiere PyTorch.

## Déficit y cola de revisión

Hay cero adjudicaciones humanas completas verificables en los campos inspeccionados de los dos checkpoints. Para completar los 496 textos faltan 496 etiquetas humanas de intención, 496 de rol, 496 citas decisivas y hasta 3968 respuestas por indicador, incluidas las respuestas que determinen que un criterio no es evaluable. Dentro de los 311 grupos de entrenamiento corresponden 311 de cada una de las tres primeras y 2488 respuestas. Además, 48 entradas carecen de texto. No se conoce el número mínimo de ejemplos necesarios para alcanzar precisión operativa. Estos recuentos describen cobertura, no una obligación de revisar todas las llamadas.

La cola inicial propone solo 24 casos de entrenamiento (7.7 %). Se priorizan cuatro por cada una de cinco clases débiles, usando desacuerdo sobre pago firme, discrepancia de categoría, margen entre clases, divulgación y contradicción. Cuatro adicionales se seleccionan por similitud semántica con pagos realizados. Son candidatos a revisar, no positivos confirmados. El modelo usado para priorizar vio estos textos durante el entrenamiento. Es una primera ronda dirigida, no una muestra imparcial. No se usa para calcular precisión.

1. Abrir el HTML privado generado en Chrome o Edge. La página está preparada para funcionar sin red. Guardarla en un equipo autorizado. No compartirla en GitHub.
2. Leer el contexto, pulsar una línea decisiva y escoger intención e interlocutor. Los segmentos se muestran con numeración desde 1. El archivo guarda índices desde 0. El foco inicial es una sugerencia de navegación. No se muestran los estatus ni las predicciones.
3. Marcar solo indicadores evaluables. «Sin evaluar» se excluye de la pérdida. Usar INCIERTO si no hay cierre verificable. Se puede saltar un caso. No suponer identidad acústica ni convertir una sospecha en una sanción.
4. Indicar un identificador del revisor, confirmar y exportar. El archivo contiene citas privadas. Se puede importar el avance en la misma página y reconfirmar antes de exportar. La identificación es declarativa, sin autenticación criptográfica. Custodiar y verificar al revisor por el procedimiento interno.
5. Importar el JSON mediante el argumento de revisión opcional de entrenar.py. Solo acepta claves de entrenamiento, texto íntegro con la misma huella, cita exacta, etiquetas y campos válidos y confirmación expresa. La revisión sustituye la señal débil para ese caso. La aplicación no concede validez acústica a la revisión textual. Las 14 conversaciones reservadas quedan separadas para otro ensayo, sin emplearlas para ajustes.

## Ejecución

Desde esta carpeta definir PRIV como carpeta privada nueva, MODELOS como directorio con mini/ según el [manifiesto previo](../hibrido/manifest.json), P1 y P2 como los gzip de 107 y 437 filas. El paquete descargable ya incluye el codificador MiniLM original bajo Apache 2.0. Configurar permisos privados y no usar el repositorio como destino. Las variables de ejemplo corresponden a Bash.

```bash
umask 077
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python datos.py "$PRIV" "$P1" "$P2"
python preparar.py "$PRIV" "$MODELOS"
python entrenar.py "$PRIV" "$MODELOS" "$PRIV/heads"
python desarrollo.py "$PRIV" "$MODELOS"
python revisar.py "$PRIV" "$MODELOS" "$PRIV/heads" "$PRIV/revision.html"
python pares.py "$MODELOS" "$PRIV/heads"
python evaluar.py "$PRIV/heads" "$MODELOS" "$P1" "$P2"
python resumen.py
python -m unittest test_especializado
```

La salida de evaluar.py corresponde al protocolo ya consumido. resumen.py usa el registro publicado prueba.jsonl. Conservar resultados nuevos en otra carpeta. La reproducción del entrenamiento depende de versiones y plataforma. Los tiempos no tienen por qué coincidir. Se verificó la integridad de cada peso del paquete al construirlo. El ZIP privado original tiene SHA-256 `04f1f1dc34639861e4198a5a2b39b26e47c1be4904a028f88ed1855156cdffdc`.

Para una segunda ronda con anotaciones confirmadas y otro directorio de salida, ejecutar el siguiente comando.

```bash
python entrenar.py "$PRIV" "$MODELOS" "$PRIV/heads-ronda2" "$PRIV/revision-privada-r75.json"
```

Desde la raíz del proyecto Python para llamadas nuevas ya transcritas, usar el ejecutor local.

```bash
python tools/run_specialist.py "$PAQUETE_DESCOMPRIMIDO" "$CHECKPOINT" "$SALIDA_PRIVADA_NUEVA" --cache "$CACHE_PRIVADA"
```

Se aceptan JSON y gzip con items y result.texto. El parámetro opcional --heads admite otro conjunto compatible de pesos. Los JSON de salida incluyen la cita literal, la predicción y sus puntuaciones no calibradas, el resultado original y la vista en sombra. No se copian audios ni se sobreescribe el checkpoint. Los modelos, caché y citas contienen o derivan de información privada. La página no se conecta a servicios externos.
