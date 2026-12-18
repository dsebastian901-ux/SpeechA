# r78 — comprobación operativa del PR #7

> Captura histórica. La integración productiva pendiente en este informe fue
> desarrollada después; consultar [INTEGRACION_PRODUCTIVA.md](INTEGRACION_PRODUCTIVA.md).
> Las métricas reales y el resto de funciones pendientes no se dan por cerrados.

Continuación del mismo PR, sin nueva versión, entrenamiento, descarga, cambio de
modelos, reglas o ponderaciones. No se fusiona ni se genera instalador.

**La validación operativa no está cerrada.** Hay una integración real por API en
r78, pero eso no acredita que el lote estándar la invoque. Las pruebas de
transcripción, copias y reportes tampoco acreditan reconocimiento acústico real.

## Modelos: cinco faltantes reportados, cuatro necesarios para inferir

Se comprobaron los archivos locales y los índices de 98 ZIP disponibles en esta
instancia. Se encontraron 34 coincidencias nominales, todas de fixtures de
pruebas; ninguna coincide con los tamaños fijados de MiniLM. No se afirma que
los modelos falten en la computadora donde se entrenó o corre la prueba de 50.

| Componente | Resultado en esta instancia | Uso y verificación |
|---|---|---|
| `mini/tokenizer.json` | Ausente como activo real | Obligatorio; 9,081,518 bytes; SHA-256 fijado en el manifiesto MiniLM |
| `mini/model_quint8_avx2.onnx` | Ausente | Obligatorio; 118,453,870 bytes; SHA-256 fijado en el manifiesto MiniLM |
| `incremental/real01/version.json` | Ausente | Obligatorio; conserva identidad de codificador, esquema y SHA del readout original; no se inventa |
| `incremental/real01/hechos.int8.onnx` | Ausente | Obligatorio; su SHA debe coincidir con el `version.json` original |
| `incremental/real01/estado.npz` | Ausente | Estado incremental para aprendizaje; **no es dependencia de inferencia ONNX** |

`mini/config.json` sí está presente: 645 bytes, SHA verificado
`6300193cb75e01cf80c96decef7187dfb33094d97cc1490b7ead6ff134476e4e`.
MiniLM sigue fijado a `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`,
revisión `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`, Apache-2.0.
Las otras huellas fijadas son:

- Tokenizador: `2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8`.
- Codificador ONNX: `98a01d88b7de996cdea58c32ca71208c09968d143798814b2ea09d3439dc334f`.

La comprobación anterior mezclaba la necesidad de restaurar el entrenamiento
con la de ejecutar el readout congelado. Se corrigió ese bloqueo: no se exige
NPZ para comparar inferencias ni se reconstruye para hacer pasar la validación.
Su ausencia sigue impidiendo afirmar restauración del aprendizaje incremental.

## Cómo utilizar los modelos locales ya existentes

Ejecutar donde estén los modelos, con el **mismo venv que los entrenó**, desde
un worktree del PR #7. No actualizar el árbol de una prueba que siga ejecutándose;
crear worktrees separados conserva su código y sus checkpoints.

```powershell
# Ajustar únicamente estas rutas locales; no se descarga ni entrena.
$privado = "$env:USERPROFILE\Documents\mrs-r76-privado"
$modelos = Join-Path $privado "models"
$python = Join-Path (Split-Path $privado) "mrs-r76-venv-py312\Scripts\python.exe"
& $python .\validacion\r78-pipeline\modelos_locales.py --models $modelos --probe --output (Join-Path $privado "verificacion_modelos_r78.json")
```

`--models` admite la carpeta `models` o su raíz privada. No requiere que corpus y
modelos estén juntos. El verificador lee las huellas fijadas y el manifiesto del
modelo especializado, comprueba la reconstrucción declarada y abre el Detector
original con CPU. La sonda usa una frase técnica sin datos de clientes y verifica
MiniLM384/readout; **no mide comprensión semántica**. Código 0 significa
compatibilidad técnica; código 2 significa bloqueo o verificación incompleta.
No modifica modelos, no exporta pesos y no usa Internet.

Conservar la carpeta `models` completa, incluidos `reconstruction.json` y la
subcarpeta `privacy` si forman parte del entrenamiento. El manifiesto original
no se reemplaza ni se edita para sortear una incompatibilidad. Una coincidencia
interna entre archivo y SHA no acredita por sí sola su procedencia: conservar
los manifiestos y respaldos originales del entrenamiento.

Si MiniLM está solo en otra carpeta local, se puede usar el importador existente
`minilm_manual/verificar_importar.py` para copiar sus tres archivos exactos,
verificando huellas, sin red ni conversión. No se aceptan archivos vacíos, enlaces
simbólicos de archivos, otro modelo ni pesos generados. Si el codificador no es
compatible con `version.json`, usar el venv original; no cambiar su identidad.

## Comparación real de las mismas 737

Worktrees fijados: r76 `f634481`, r77 `0eef59c`, r78 el commit del PR #7. Las rutas
siguientes son ejemplos locales, no carpetas confirmadas en la computadora de
la usuaria:

```powershell
& $python .\validacion\r78-pipeline\comparar.py --private $privado --models $modelos --r76 "C:\MRS\r76" --r77 "C:\MRS\r77" --r78 "C:\MRS\r78" --cache none --output (Join-Path $privado "comparativo_r78_nuevo")
```

Añadir `--references` solo con un archivo existente de referencias selladas. El
comparador conserva SHA de datos/referencias, no reconstruye ni anota, carga el
Detector y `integral.run` reales de cada revisión en procesos separados, utiliza
el mismo modelo congelado y comprueba que sus archivos no cambien. No exige
`estado.npz`. `--models` permite usar directamente una carpeta distinta, sin
copiarla. Los resultados detallados se guardan fuera de Git.

`--cache none` incluye el codificador en el tiempo de texto; `--cache warm`
precalienta todas las entradas antes de medir. Ninguna modalidad mide Whisper,
traslado de audio, exportación del lote completo ni 500/8 h. No se trasladan
contextos Excel por parecido de nombre de una clave histórica. Las métricas
humanas se separan de referencias asistidas. El objetivo de cero falsos
compromisos exige verdaderos positivos, no basta detectar cero convenios.

Se ejecutó aquí la comprobación real de requisitos sobre las 737 entradas:
`BLOCKED_MISSING_MODELS`, cuatro archivos obligatorios ausentes, NPZ opcional,
cero inferencias comparadas. No se inventan resultados para completar la tabla.

## Estado de las seis funciones

| Función | Implementado | Probado ahora | Pendiente o bloqueado |
|---|---|---|---|
| Quién termina la llamada | `AnalyticsService.calculate_basic_compliance` detecta anuncios textuales de corte, propuesta de devolución y silencio por tiempos ASR | Pruebas productivas de anuncios; tres observaciones ejecutadas por `analyze_transcription` | No identifica quién envió la desconexión real. Se reprodujo `NO DETERMINADO - REVISION` con `review_required=False`; falta corregir y contrastar con audio/señalización. No se declara completa |
| Notas del gestor contra audio | Existe tarea experimental `NoteVerifier` sobre transcripción original; `integral.notes` localiza citas y mantiene `REQUIERE_VALIDACION` | Contratos de citas, separación de la nota y conservación del dictamen | `BatchService` no recibe ni valida la nota. No hay prueba de inferencia real ni comparación acústica; el backend generativo experimental no equivale al MiniLM especializado ni se activa como sustituto. Integración productiva pendiente |
| Parcialidades y reestructuras | Motor normativo productivo extrae ciertos planes de dos/tres pagos y valida fechas/importes; memoria financiera r78 conserva calendario | Regresión de negociación, copia, checkpoint y Excel con transcripciones controladas | El adaptador financiero aprendido solo admite un importe/fecha: multiparte retorna `MULTIPART_TYPED_POLICY_NOT_YET_VALIDATED`. No hay acción/tipo especializado completo de reestructura. Precisión real y cobertura general pendientes |
| Penalizaciones y puntaje | Base productiva suma descuentos únicos por ID y aplica `max(0,100-suma)`; r78 no elimina un descuento conservando el total anterior | Coherencia numérica en tres observaciones, regla de 20 puntos por lugares y conservación de penalizaciones en integración | No reconcilia semánticamente una falsa `PEN_SIN_INTENTO_NEGOCIACION` cuando el aprendizaje acredita el intento. Mantiene la penalización; corrección y contraste pendientes sin cambiar ponderaciones |
| Aprobadas con etiqueta corregida | Puerta común, nombre corregido en copia, carpeta `APROBADOS_ETIQUETA_CORREGIDA`, checkpoint y reportes; originales preservados | Pruebas de `BatchService.process_all`, copia binaria, exportación y entrada Windows de reanálisis | Ruta productiva de salida demostrada con fixtures/ASR controlado. No demuestra la precisión sobre la corrida actual de 50 audios ni instala/valida físicamente en Windows |
| Rendimiento por lotes | `BatchService.process_all` y etapas temporizadas; benchmark operativo r77 con caché explícita y segunda escucha | Contratos de lote, recuperación, reportes y medición del benchmark | El lote estándar procesa secuencialmente; el evaluador de prueba tiene su propio scheduler. Faltan audios/modelos Whisper/checkpoints de la corrida actual. No hay benchmark real nuevo ni 500/8 h demostrado |

**Integración transversal pendiente:** se inspeccionaron las dos llamadas
productivas a `AnalyticsService.analyze_transcription` en `BatchService`; ninguna
suministra `learned_observations`. El adaptador de r78 funciona por API y en
`integral.run`, pero no queda activado automáticamente en el lote estándar por
el simple hecho de colocar los modelos. Esta es una brecha de código separada
del bloqueo por archivos. No se presenta como una función terminada.

## Caché, evidencia y pruebas

Se corrigió la identidad del evaluador operativo para incorporar los archivos
Python de `app`: un cambio del adaptador/puerta productiva invalida dictámenes
recuperados, pero conserva la caché de ASR si audio, Whisper y configuración
siguen iguales. No se cambian reglas ni modelos. Una prueba confirma ambas
condiciones; no se necesita retranscribir todo el lote.

Pruebas ejecutadas en esta continuación:

- **198 aprobadas, 1 omitida**: cierre, negociación productiva, etiquetas,
  penalizaciones, notas, lote y r78. La omitida requiere `llama_cpp` opcional;
  no se instaló ni activó otro modelo. Son contratos/transcripciones controladas,
  no evidencia de inteligencia semántica ni velocidad de audio real.
- **110 aprobadas**: verificador local y herramientas operativas, incluida
  invalidación de caché de dictámenes sin invalidar ASR.
- Comprobación real del preflight JSON/Excel de 737: bloqueo explícito, métricas
  humanas no disponibles, modelos locales sin cambios. No se repitieron las
  4,080 pruebas productivas: no se modificó código productivo ni normativo.

Los registros detallados, inventario privado y Excel se entregan fuera de
GitHub. El resumen anónimo está en `CIERRE_OPERATIVO.json`. No hay adjudicaciones
humanas nuevas, inferencias reales de las 737, pesos sustitutos, instalador ni
fusión. Esta entrega distingue pruebas técnicas de validación operativa cerrada.
