# MiniLM r75: instalación manual

Repositorio: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`. Revisión inmutable: `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`. Licencia: Apache-2.0. Se conserva el ONNX cuantizado AVX2 previsto por r75; no se sustituye la arquitectura.

| Archivo remoto | Bytes | SHA-256 |
|---|---:|---|
| [config.json](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/resolve/e8f8c211226b894fcb81acc59f3b34ba3efd5f42/config.json?download=true) | 645 | `6300193cb75e01cf80c96decef7187dfb33094d97cc1490b7ead6ff134476e4e` |
| [tokenizer.json](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/resolve/e8f8c211226b894fcb81acc59f3b34ba3efd5f42/tokenizer.json?download=true) | 9,081,518 | `2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8` |
| [onnx/model_quint8_avx2.onnx](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/resolve/e8f8c211226b894fcb81acc59f3b34ba3efd5f42/onnx/model_quint8_avx2.onnx?download=true) | 118,453,870 | `98a01d88b7de996cdea58c32ca71208c09968d143798814b2ea09d3439dc334f` |

Las huellas coinciden con el manifiesto versionado del motor. El SHA-256 del tokenizador y del ONNX corresponde al identificador LFS del contenido; no al hash Git del puntero. config.json ya fue descargado y verificado. Los dos archivos grandes siguen pendientes de importación; no se afirma haberlos verificado localmente.

## Descarga externa e importación

1. Extraer este kit en una computadora Windows con Internet y ejecutar `powershell -NoProfile -File .\Descargar.ps1`. También se pueden descargar los tres enlaces de la tabla y comprobar tamaño y SHA-256 manualmente. Las URL fijan revisión y siguen las redirecciones del distribuidor; no usar enlaces CDN temporales como identidad.
2. El script verifica los tres archivos y divide exclusivamente el ONNX en cinco partes de hasta 24 MiB. Adjuntar a este chat `config.json`, `tokenizer.json` y `model_quint8_avx2.onnx.part000` a `.part004`. No adjuntar corpus ni transcripciones para esta operación. Conservar el ONNX completo original en la computadora externa.
3. Codex guardará los siete adjuntos en `/workspace/mrs-r75-importacion/`, conservando sus nombres, sin incorporarlos a Git. Si se dispone de transferencia directa al entorno, se pueden colocar los tres archivos completos allí y omitir las partes.
4. Ejecutar desde este directorio del kit:

```bash
/workspace/SpeechA/.venv/bin/python verificar_importar.py /workspace/mrs-r75-importacion /workspace/mrs-r75-reconstruccion/models --compatibilidad
```

El verificador no usa red. Reconstruye las partes en temporal, exige tamaño y SHA-256 exactos de los tres archivos, carga el tokenizador y ejecuta inferencia ONNX CPU sobre una frase técnica sin datos de clientes. Exige salida finita de dimensión 384 y rechaza archivos locales distintos. Esta sonda acredita compatibilidad técnica, no comprensión semántica ni precisión del motor.

## Estructura instalada

```text
/workspace/mrs-r75-reconstruccion/models/
└── mini/
    ├── config.json
    ├── tokenizer.json
    └── model_quint8_avx2.onnx
```

El código existente aplana el directorio remoto `onnx/`. No requiere pesos PyTorch, sentencepiece, AutoModel, otro modelo ni resolución remota. Los documentos de identidad/licencia ya locales pueden conservarse en esa misma carpeta. La licencia del repositorio es Apache-2.0; conservar atribución y avisos al redistribuir. Ficha: https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/blob/e8f8c211226b894fcb81acc59f3b34ba3efd5f42/README.md

## Continuación pendiente

Se parte de `3d7f80f7177fccbaa37dbd6019716f91f0690b58`. Se preservan 1,541 conversaciones, 3,475 fragmentos provisionales y el respaldo verificado de 809 archivos. No se reconstruyen corpus ni anotaciones. Una vez admitido el codificador, se ejecutará el entrenador existente por fases con respaldo privado inmediatamente después de cada éxito, seguido de restauración e inferencia comparativa. Los pesos reconstruidos no serán declarados idénticos a los perdidos. Las muestras históricas sin trazabilidad de inspección no acreditarán independencia. No hay entrenamiento nuevo exitoso ni comparación r75/r74 nueva por la mera preparación de este kit.
