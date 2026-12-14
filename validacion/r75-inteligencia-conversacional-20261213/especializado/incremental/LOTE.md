# Procesamiento local por lote y evidencia de notas

La rama r75 incorpora una ejecución conjunta que comparte transcripción y análisis normativo. El resultado autoritativo sigue siendo el de r74. El detector ONNX v3 y la memoria producen una segunda lectura con promoción desactivada. Ninguna nota alimenta clasificación ni calificación. La CLI conserva los dos resultados con `--paired`. El modo por lote reutiliza el detector y Whisper local.

## Uso local

Desde esta carpeta con las dependencias de r75 instaladas, ejecutar en PowerShell con rutas privadas fuera del repositorio. Cada directorio de salida debe ser nuevo.

```powershell
python lote_integral.py $modelos $version $entrada $salida
python lote_integral.py $modelos $version $entrada $control --baseline
python lote_integral.py $modelos $version $entradaAudio $salidaAudio --whisper $whisper
```

Modelos apunta a la carpeta que contiene mini. Versión apunta a v3. La entrada JSONL lleva text y opcionalmente duration en segundos, segments, context y note. Para audio sustituir text por audio con ruta relativa dentro del lote. El contexto pasa por la lista autorizada. Las trazas privadas incluyen texto, posiciones, eventos, hipótesis y diferencias. Ante texto repetido se interrumpe el lote. Solo el resumen final indica ejecución completa.

La búsqueda de citas conserva signos, cifras y acentos. Compara tokens completos separados por espacios, con normalización Unicode NFC y de capitalización. Devuelve todas las posiciones y acontecimientos coincidentes y reserva la ubicación única para resultados inequívocos. Una frase copiada no acredita la intención, el interlocutor ni la veracidad de la nota.

## Ingesta previa

```powershell
python importar_corpus.py $privado $zip $miembro $destino $campoTexto $campoId
python test_importar_corpus.py $privado
python validar_citas.py $privado $modelos $version
```

El importador admite un miembro CSV UTF-8 o JSONL con identidad estable y texto en campos planos. Requiere el registro privado anterior de 496 llamadas. Conserva procedencia y posiciones por separado. Agrupa por identidad, texto normalizado y similitud de secuencias de cinco palabras según split_groups. Aísla duplicados, coincidencias históricas y registros sin identidad. Las particiones 60/20/20 son candidatas. Falta contrastarlas con otros históricos y variantes acústicas sin identificador común. No certifica independencia por sí solo. No incorpora etiquetas, no crea objetivos de aprendizaje y no activa altas automáticamente.

## Medición local

Ver medicion_lote.json. En este corte el archivo del corpus adicional se anunció en el chat pero no estuvo disponible en el sistema de archivos. Se comprobó el importador con diez entradas históricas, una repetida y una vacía. Las once con texto quedaron excluidas.

La prueba de ubicación usó las 311 conversaciones de entrenamiento conocidas y sus 16 089 fragmentos con posición de origen. Al consultar en mayúsculas, los aciertos únicos pasaron de 202 a 14 649. Con capitalización original pasaron de 14 881 a 14 649. Hubo 1 440 consultas ambiguas en cada modalidad nueva y cero asignaciones únicas incorrectas. Las consultas son transformaciones de texto, no notas de gestión auténticas. Se verificó el enlace a eventos en las cinco primeras llamadas.

Las posiciones 6 a 25 de train.jsonl se proyectaron a text sin contexto adicional. Se ejecutó primero el control y después el flujo conjunto en procesos separados en Linux. Tiempo desde inicio de lote con carga de modelos y escritura de trazas, sin importaciones ni ASR. Memoria máxima residente del proceso.

|Flujo|Segundos|MiB|REVISAR|Firmes|
|---|---:|---:|---:|---:|
|r74|4,84|53,81|18|0|
|r74 con r75|11,54|547,64|18|0|

Las 20 salidas de control con sus evidencias se conservaron idénticas en el flujo conjunto. Hubo 15 diferencias de estatus entre las ramas. Se trata de una comprobación de integración sobre datos conocidos. No permite medir precisión, falsos convenios, omisiones graves, aprobaciones incorrectas, revisiones innecesarias ni generalización. El presupuesto para 500 audios en ocho horas es 57,6 segundos por audio. Faltan mediciones acústicas y de Windows. No se entrenó ni se generó instalador. Para reproducir el antiguo ensayo congelado usar cd03f75 con sus fuentes originales.
