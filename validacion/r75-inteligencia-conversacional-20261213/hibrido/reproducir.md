# Ejecución local y datos de referencia

El código experimental está en app/conversation_core/hybrid.py y hybrid_onnx.py. El ejecutor privado es tools/run_hybrid.py. Ninguno descarga pesos, llama a una API de inferencia, carga llama.cpp ni modifica carpetas de audio. Los archivos .jsonl de este directorio contienen resultados anonimizados. Los originales, la caché y los informes con citas permanecen fuera del repositorio.

## Preparación

Se usó Python 3.12 en Linux con dos CPU de cuota, límite de 8 GiB, ONNX Runtime CPU y las versiones de requirements-hybrid.txt junto a las dependencias existentes de MRS. No se ha comprobado este conjunto de dependencias en el entorno instalado de Windows. La compilación de la aplicación permanece sin cambios.

Se descargaron sin autenticación los tres modelos indicados en [manifest.json](manifest.json). Para prepararlos en un directorio privado, por cada entrada utilizar la URL de Hugging Face `https://huggingface.co/{repo}/resolve/{revision}/{ruta}` y guardar sus archivos bajo `{directorio}/{clave}/{nombre_base}`. Las claves son mini, xlmr y nli. El programa verifica los SHA-256 del modelo, configuración y tokenizador antes de crear la sesión. Usar el manifiesto publicado y pesos de los repositorios originales. El directorio puede trasladarse al equipo de operación offline.

| Componente | Artefacto | Licencia declarada |
|---|---|---|
| [MiniLM multilingüe L12](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/tree/e8f8c211226b894fcb81acc59f3b34ba3efd5f42) | QUInt8 AVX2, 118 MB | Apache-2.0 |
| [XLM-R multilingüe](https://huggingface.co/sentence-transformers/paraphrase-xlm-r-multilingual-v1/tree/c2e19453aae46f98a865abfdf173f35f2e119f5a) | QUInt8 AVX2, 278 MB | Apache-2.0 |
| [mDeBERTa v3 base MNLI/XNLI](https://huggingface.co/MoritzLaurer/mDeBERTa-v3-base-mnli-xnli/tree/8adb042d524ecd5c26d3e3ba0e3fbcf7e2d0864c) | ONNX cuantizado, 338 MB | MIT |

Apache-2.0 y MIT permiten uso comercial sujeto a sus condiciones, incluidos los avisos y licencias aplicables al redistribuir. Se verificaron las etiquetas de licencia de las fichas de modelo. No se realizó una auditoría jurídica de todos los datos de entrenamiento ni se redistribuyeron pesos. Los dos codificadores son variantes de sentence-transformers. No se ha validado un procesador sin AVX2.

## Uso con otro lote

Desde la raíz del proyecto Python, instalar las dependencias experimentales en un entorno separado. El parámetro MANIFEST apunta al manifest.json de esta carpeta. CHECKPOINT acepta JSON o gzip con items y result.texto. SALIDA debe ser una carpeta privada nueva y CACHE una carpeta privada reutilizable.

```bash
python tools/run_hybrid.py --models "$MODELOS" --manifest "$MANIFEST" --encoder mini --checkpoint "$CHECKPOINT" --private-output "$SALIDA" --cache "$CACHE"
python -m unittest discover -s tests -p test_r75_hybrid.py
```

Cada registro conserva por separado el estado r74, los candidatos semánticos, citas literales, offsets, conflictos, tiempos y el resultado MRS experimental. Las filas sin texto quedan como NO_TEXT. Un fallo no autoriza un dictamen y se registra por tipo. La caché guarda puntuaciones privadas con clave por fuente, código y modelo. Al reutilizar se verifican integridad y límites, se vuelven a vincular las citas y se ejecuta la política sobre el contexto vigente. No se considera una segunda escucha.

## Reproducción de la comparación

Desde esta carpeta, P1 y P2 son los dos checkpoints gzip originales, de 107 y 437 entradas, respectivamente. Ejecutar cada variante en proceso independiente con una caché nueva para medir inferencias frías. Conservar los archivos publicados y dirigir cualquier reproducción a otra carpeta. Los comandos siguientes imprimen el JSONL correspondiente por stdout.

```bash
python evaluar.py r74 "$MODELOS" "$P1" "$P2"
python evaluar.py mini "$MODELOS" "$P1" "$P2" --cache "$CACHE"
python evaluar.py xlmr "$MODELOS" "$P1" "$P2" --cache "$CACHE"
python control.py "$P1" "$P2"
python verificar_cache.py "$MODELOS" "$CACHE" "$P1" "$P2"
python lote.py "$MODELOS" "$P1" "$P2"
python informe.py
python auxiliar.py
```

informe.py y auxiliar.py leen únicamente registros anonimizados ya guardados y las expectativas. Se pueden ejecutar sin pesos ni datos personales. El resumen cuenta INCIERTO como acierto de clase solo donde se esperaba incertidumbre. decisive_correct lo excluye. Para supported se exige tanto clase como posición de evidencia fijada. Un acierto de línea no asegura que toda la atribución, cronología o cantidad sea correcta. Los códigos generativos proceden de la comparación anterior. La reserva H no se entregó a esos modelos.

Para auditar los contrastes de calidad y el lote adicional con las salidas guardadas, ejecutar `python resumen_lote.py` desde esta carpeta.
