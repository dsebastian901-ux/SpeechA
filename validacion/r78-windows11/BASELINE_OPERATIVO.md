# Desbloqueo documentado de Whisper sin inventar historia — r78 / PR #7

## Referencias recuperadas y sus límites

El registro versionado `validacion/r72-cierre-empaquetado/PRUEBAS_FUNCIONALES.json`,
introducido en `b12e4892bf669a8d5051d4cb389ac266f1834ae6`, contiene dos huellas
históricas de **model.bin**, no un manifiesto completo:

| Archivo | SHA-256 registrado |
|---|---|
| Small/model.bin | `ca732cb1379efc49417d028465f543d83a39de2c61f3027678de103dc404ce73` |
| Medium/model.bin | `8593ab622e7686ae1e8adc115fda11005fd2b2c854474e00b10212cf1ef614aa` |

No se localizaron en esas fuentes referencias históricas de `config.json` y
`tokenizer.json` para ambos modelos. Las 22 entregas ZIP locales examinadas no
contenían los manifiestos/inventarios buscados. El artefacto r72 registrado como
`16317127738` devuelve 404 en la API; la consulta de logs del job `148530152174`
redirige a `productionresultssa8.blob.core.windows.net` y devuelve 403. No se
recuperó su inventario y no se descargaron pesos. El detalle trazable y SHA del
informe fuente están en `REFERENCIAS_WHISPER.json`. Una huella de todo un ZIP,
una revisión upstream o una huella de código **no sustituyen** las seis huellas.

El nuevo registro comparará cada `model.bin` actual con esas dos referencias y
mostrará coincidencia o diferencia. Como aquí no se proporcionaron las seis
huellas de Windows, **no se afirma que sus modelos coincidan con las históricas**.
Dos copias actuales iguales acreditan consistencia, no autenticidad histórica.

## Procedimiento de línea base NUEVA, con aprobación separada

Use el paquete de piloto actualizado extraído en una carpeta nueva. No cree
`mrs_model_manifest.json` en los modelos ni cambie sus archivos originales.
No pegue las huellas recién medidas en `trusted_hashes` como si fueran historia.

1. Revise `config.local.json` del piloto: `small` y `medium` deben contener solo
   carpetas existentes. Si migró la configuración del piloto anterior, corrija
   primero cualquier ruta contaminada por una columna `Length`.
2. Ejecute **REGISTRAR_BASELINE.cmd**, indique el mismo Python compatible y
   elija **1 — crear propuesta**. Proporcione las carpetas de la segunda copia
   de Small y Medium. Se recalculan tamaño y SHA de las dos copias; se exige
   coincidencia de los tres archivos necesarios y de los opcionales utilizados
   (`vocabulary.json`, `vocabulary.txt`, `preprocessor_config.json`) si existen.
   No se aceptan como testigo la misma carpeta ni el mismo archivo físico.
3. La propuesta queda bajo `REGISTROS_BASELINE/baseline-.../proposal.json`.
   Revise las rutas, todos los SHA/tamaños, los resultados de comparación
   histórica y las declaraciones `historical_authenticity_proven: false` y
   `historical_manifest_reconstructed: false`. Su estado es **PROPOSED**, no
   aprobado; por sí sola **no desbloquea** el piloto.
4. Tras esa revisión, vuelva a ejecutar **REGISTRAR_BASELINE.cmd**, elija **2**,
   indique la propuesta y capture el nombre de quien aprueba y el motivo.
   Escriba la frase completa que se muestra:

   `APROBAR BASELINE NUEVA <SHA-256 exacto de proposal.json> ORIGEN HISTORICO NO ACREDITADO`

   No hay aprobación por Enter, casilla preseleccionada ni opción `--yes`.
   Antes de registrar se vuelven a medir ambas copias para detectar cambios
   posteriores a la propuesta. La propuesta no se modifica.
5. Se crea **approval.json**, sin sobrescribir aprobaciones anteriores, con
   decisión, operador declarado, motivo, fecha UTC actual, alcance exclusivo
   del piloto r78 y SHA de la propuesta exacta. **No es un manifiesto histórico,
   una firma digital ni identidad autenticada del operador.** Respalde los dos
   JSON y la huella de la aprobación en un lugar controlado para su auditoría.
6. El programa imprime dos claves. Agréguelas a `config.local.json` **del piloto**:

```json
{
  "approved_baseline": "D:\\MRS_Piloto\\REGISTROS_BASELINE\\baseline-ID\\approval.json",
  "approved_baseline_sha256": "SHA256_REAL_DE_APPROVAL_JSON"
}
```

   Son campos adicionales a sus seis rutas. No use los marcadores del ejemplo.
   No cambie la configuración ni modelos de la instalación operativa.
7. Ejecute **INICIAR_VALIDACION.cmd**. El piloto congela copias de ambos registros
   en la carpeta nueva de ejecución, comprueba la huella de aprobación, su vínculo
   con la propuesta y los archivos actuales. Después mantiene **todas** las
   comprobaciones CT2 de arquitectura, compatibilidad y ejecución técnica real.
   La aprobación no convierte archivos incompatibles en modelos válidos.

Si todo pasa, `modelos.json` registra
`NEW_CURRENT_BASELINE_EXPLICITLY_APPROVED`, el identificador de aprobación,
operador, UTC y `historical_authenticity_proven: false`. El resumen y el Excel
conservan la referencia usada. Cualquier cambio de pesos, JSON, archivo opcional,
propuesta o aprobación obliga a detenerse y revisar; no se acepta otra huella
silenciosamente. Una propuesta o registro histórico parcial no autoriza capturas.

Estos registros privados quedan excluidos de Git. Este desarrollo **no ha
aprobado los modelos reales**: la decisión la realiza la persona responsable en
Windows después de revisar sus archivos. No se cambian reglas ni ponderaciones.

## Corrección de rutas

Se rechazan explícitamente, sin recortar ni adivinar:

- `D:\MRS\medium 1527906378`
- `D:\MRS\medium\1527906378`
- `"D:\MRS\medium" 1527906378`
- un número JSON en lugar de una cadena de ruta;
- filas con tabuladores/saltos de línea de una tabla PowerShell.

Los espacios válidos de una carpeta y una fecha de ocho dígitos no se confunden
con ese sufijo. La ruta exacta debe existir. La captura interactiva repregunta
antes de guardar; una configuración ya guardada con error se rechaza antes de
copiar muestras o iniciar el lote. No se elimina automáticamente el tamaño: la
persona confirma la carpeta correcta.

## Pruebas y límites

Las pruebas usan bytes sintéticos explícitos para comprobar propuesta, aprobación,
mutaciones, referencias parciales, rutas y copias de registros. No son pruebas de
calidad de Whisper ni aprobaciones reales. La prueba física en Windows y con los
modelos del piloto sigue siendo independiente. No se descarga, entrena, fusiona
el PR ni genera un instalador con este procedimiento.
