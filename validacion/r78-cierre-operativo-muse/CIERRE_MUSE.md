# Cierre operativo r78 — continuidad Muse (sin Codex)

Rama de trabajo: `muse/r78-cierre-operativo`, desde `codex/r78-pipeline-evidencias`
en `e0c73a5961537c6cb102692d0315be3b22ede65e` (punto de restauración verificable;
r77 `0eef59c` es ancestro directo, +31 commits r78). Ninguna rama existente se
sobrescribe ni elimina. Sin entrenamiento, descarga de modelos, cambio de
reglas/penalizaciones/ponderaciones ni instalador.

## Diagnóstico heredado (verificado por lectura y ejecución local)

- r78 conserva r77 completo y añade: especialista congelado en lote/reanálisis,
  notas y conciliación de penalizaciones, política Bradescard/CCC por fecha,
  piloto Windows aislado, baseline Whisper nueva aprobable, Reportes históricos
  con identidad verificable.
- Evidencia Reportes heredada: 4,248 pruebas, 4,218 aprobadas, 30 omitidas
  (plataforma/capacidades; no cuentan como aprobadas), 421 archivos protegidos
  idénticos. No es aceptación Windows 11 ni audio real.
- Limitaciones heredadas: sin checkpoint privado de 544, sin desglose de 371
  REVISAR, sin precisión semántica ni 500/8 h medidos, sin referencias humanas
  nuevas. El cierre operativo **no** estaba acreditado.

## Causas raíz corregidas en esta continuación

1. **Piloto r78 `INCOMPLETE_OR_ERROR` (salida 3)**: dos defectos.
   a) Un audio sin texto útil (`SKIPPED_NO_TEXT`, comportamiento correcto)
      contaba como especialista no probado y convertía la corrida en salida 3.
      Ahora se reporta aparte (`specialist_skipped_no_text`) sin ocultar
      errores reales; códigos de salida intactos.
   b) Una dependencia ausente (`faster_whisper`) tumbaba el preflight antes de
      escribir `modelos.json`. Ahora cada bloque importa dentro de su `try` y
      siempre emite `BLOCKED_MODELS` con causa.
2. **Modalidad C inexistente**: no había captura manual ni ingesta ZIP/carpeta
   en el lote productivo. Nuevo `app/services/audit_context.py` +
   `BatchService.set_manual_context` (lote y por audio) y
   `add_audio_sources` (individual/carpeta/ZIP con anti zip-slip).
3. **Cobertura no visible**: cada resultado lleva `audit_coverage` con
   CUMPLE/NO_CUMPLE/NO_APLICA/NO_VERIFICABLE/EVIDENCIA_INSUFICIENTE,
   % de cobertura, criterios no verificables, causas REVISAR clasificadas,
   quién termina la llamada (solo con evidencia, nunca último hablante) y,
   sin Excel, dictaminación autónoma con `mal_dictaminado=None`. La ausencia
   externa no penaliza; sin Excel no se genera SIN_RELACION_EXCEL ni REVISAR
   automático. Columnas nuevas en el Excel del lote.

## Matriz

| Área | Estado |
|---|---|
| Con Excel (A) | Operativo heredado + cobertura |
| Sin Excel (B) | Operativo; dictaminación autónoma y cobertura visibles |
| Manual (C) | Nuevo: contexto lote/por audio alimenta el mismo motor |
| ZIP/carpeta | Nuevo, extracción segura |
| Motor conversacional | Heredado r78 (secuencial, evidencia, contradicciones) |
| Negociación/dictaminación/motivo | Heredado; multiparte aprendido sigue en revisión |
| Quién cuelga | Explícito en cobertura; físico sigue indeterminado sin señalización |
| Notas | Heredado literal/contextual; sin certificación semántica |
| Reportes | Heredados + modalidad/cobertura/causas/quién cuelga |
| Checkpoints | Heredados; modalidad y contexto manual en identidad de corrida |
| Rendimiento lote | Secuencial productivo (lock Whisper); concurrencia multi-instancia no acreditada |
| REVISAR ≤5% | No acreditado: falta checkpoint privado y referencias humanas |
| 500/8 h | No medido en Ultra 7 |

## Procedimiento único de validación en Windows (sin Internet)

1. Actualizar a `muse/r78-cierre-operativo` en carpeta nueva; no tocar la
   instalación ni una corrida en curso. Conservar checkpoints/resultados.
2. Piloto: paquete `validacion/r78-windows11` (20 audios + Excel) con
   `INICIAR_VALIDACION.cmd`; compartir solo `RESUMEN.json` y conteos
   anonimizados (sin audios, notas ni datos de clientes).
3. Modalidades: mismo lote pequeño en A (Excel), B (solo audios/ZIP) y
   C (manual); verificar cobertura y que B/C no generen SIN_RELACION_EXCEL.
4. Escalonado: 23 históricos si existen, 100 representativos, 300+ operativo;
   interrupción y reanudación desde checkpoint; Small/Medium/híbrido con los
   mismos audios y desglose por etapa, RAM/CPU reales.
5. Referencias humanas ciegas para REVISAR, falsas aprobaciones y dictaminación.

## Dictamen

**No listo para declarar cierre operativo.** Código y contratos verificados
localmente; falta evidencia real Windows 11 con audios/modelos, referencias
humanas, REVISAR medido y rendimiento completo. Sin instalador hasta esa
evidencia y autorización de liberación.
