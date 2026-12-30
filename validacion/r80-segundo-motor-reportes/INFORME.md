# Informe r80 — segundo motor y reportes

Base: `codex/r79-integracion-normativa-rendimiento` en
`68e2ac0bbd984d62ba74cc0ee8042efa652ce56d`. Rama de trabajo local:
`muse/r80-segundo-motor-reportes`. Sin cambios a reglas MRS, ponderaciones,
criterios de aprobación ni políticas LEGACY_MRS/CCC; lector de Excel
probado intacto. PEN003 intacto.

## Causas raíz corregidas

1. El segundo motor solo consumía planes de un pago: un convenio aceptado
   en 2–3 parcialidades vinculado a fuente no llegaba a los validadores
   existentes y quedaba pendiente sin causa normativa. Ahora
   `accepted_plan` entrega las parcialidades (monto/fecha únicos, en orden,
   con evidencia y timestamps, titular confirmado, resolución FIRME sin
   conflicto, aceptación del titular; vetos por rechazo, transferencia,
   tentativo o condicional posterior) y `build_schedule` las parsea para
   que importe, fechas, ventana, comprobante y lugares los validen las
   reglas MRS existentes. Sin parseo completo no hay promoción y queda
   REVISAR con causa explícita. No se infiere autorización de
   reestructura. Planes de más de 3 parcialidades quedan pendientes de
   revisión: los validadores existentes solo soportan 2–3 y no se inventó
   un criterio nuevo.
2. Titular cuelga se detectaba por subcadena en cualquier hablante. Ahora
   exige anuncio atribuido al titular en la evidencia por oración (sin
   preguntas, corchetes ni condicionales) o metadatos acústicos; nunca
   último hablante. `acoustic_voice_confirmed` permanece falso: no se
   finge verificación acústica.
3. El aviso de recuperación a domicilio mantenía REVISAR aunque la frase
   estuviera atribuida independientemente al receptor; ahora esa
   atribución lo resuelve y una frase confirmada no borra otra sin
   atribuir.
4. El reporte de lote nunca detectaba Modo B/C (buscaba `SOLO_AUDIOS`
   mientras los productores escriben `SIN_EXCEL`/`SIN_EXCEL_MANUAL`), así
   que B/C recibían columnas de Modo A, hoja `SIN_RELACION_EXCEL` y MAL
   DICTAMINADO recalculado sin dictaminación original. Corregido de punta
   a punta: modalidad declarada, dictaminación autónoma separada,
   `NO APLICA — SIN DICTAMINACIÓN ORIGINAL`, sin hoja SIN_RELACION en B/C.
5. Completas y parciales se mezclaban y los denominadores incluían
   REVISAR. Ahora hay hojas `AUDITORIAS_COMPLETAS`/`AUDITORIAS_PARCIALES`,
   cobertura y criterios no verificables por modalidad, denominador
   concluyente declarado y causas REVISAR agregadas fuera de los
   indicadores definitivos. Igual en consolidado e histórico (la
   completitud se juzga dentro de su modalidad; B/C legítimo ya no cuenta
   como «sin relación Excel»).
6. Conciliación (`penalty_reconciliation`), auditoría normativa
   (`normative_change_audit`) y nota de gestión contra audio eran JSON
   crudo o invisibles. Ahora son columnas legibles: estado de conciliación
   (incluido `ESPECIALISTA_NO_EJECUTADO`), score antes/después,
   penalizaciones removidas/agregadas, códigos bloqueantes
   resueltos/agregados, texto de nota, afirmaciones y fragmento exacto de
   respaldo con offsets. El alias manual `nota` se reconoce.
7. El reanálisis de checkpoint no generaba cobertura ni comparativo;
   ahora registra clasificación/score/estatus antes y después en
   `COMPARATIVO_REANALISIS` sin declarar mejora (requiere adjudicación
   humana) y respeta B/C sin dictaminación original.

## Pruebas ejecutadas (conteos reales, no aprobación)

- Línea base r79 limpia antes de cambiar comportamiento: 4,322 pasadas,
  0 fallos, 0 errores, 33 omitidas, 4,355 pruebas, 177 archivos.
- Pruebas nuevas r80 (`tests/test_r80_segundo_motor_reportes.py`):
  multipartes positivo y vetos (sin par, duplicado, 4 parcialidades,
  condicional, rechazo posterior, contacto no confirmado, horario ya
  confirmado), consumo por la rúbrica existente con obligaciones cobradas,
  titular cuelga atribuido/no atribuido, aviso a domicilio resuelto/sin
  resolver, reportes B y C, separación completas/parciales y denominador
  concluyente, alias `nota`.
- Dirigidas de áreas tocadas: 345 pasadas, 1 omitida y 1 fallo inicial en
  la guarda AST de rúbrica, corregido declarando las adiciones r80 sin
  debilitar el resto de la comparación.
- Regresión completa r80 final: 4,337 pasadas, 0 fallos, 0 errores,
  33 omitidas, 4,370 pruebas, 178 archivos, fuente sin cambios durante la
  corrida. Dos corridas previas expusieron 1 y 2 fallos de reporte
  (modalidad en reanálisis y columnas financieras Modo B/C); se
  corrigieron y se re-ejecutó la regresión completa hasta verde.
- Exportaciones sintéticas anonimizadas generadas y abiertas con
  `verificar_reportes.py`: lote B (completa+parcial, sin hoja
  SIN_RELACION, denominador 1, causa REVISAR), lote C (MAL DICTAMINADO
  contra estatus manual), consolidado e histórico verificados en JSON.

## Limitaciones honestas

- No acredita cierre operativo, REVISAR ≤5%, cero falsas aprobaciones ni
  500 audios/8 h: requiere tu Windows y adjudicación humana.
- Causas que necesitan evidencia acústica/de metadatos
  (CONTEXT_AUDIO_*, UNCERTAIN_DISCLOSURE parcial) siguen en REVISAR sin
  esa evidencia; no se desactivó ningún control.
- La aprobación baseline r78 no se creó ni se extendió a r80.
- Sin instalador definitivo; paquete de actualización sobre la
  instalación existente con respaldo previo y verificación SHA-256.

## Criterio REVISAR confirmado 2026-12-28 (segunda entrega r80)

Danny confirmó: «REVISAR solo por duda de audio tras tercera
escucha», con permiso de modificar el reporte Excel de salida (el
lector de entrada probado no se tocó). Matriz completa en
`MATRIZ_REVISAR_TERCERA_ESCUCHA.md`.

- Nuevo `app/services/review_criterion.py`: clasifica cada hallazgo
  en duda de audio o no-audio. La tercera escucha focalizada ya se
  ejecutaba en el pipeline de recuperación antes de la decisión; si
  resuelve, no queda REVISAR; si la duda sigue (insuficiente,
  fallida, contradictoria o sin atribución, p. ej. privacidad
  PEN003), queda REVISAR con estado de tercera escucha y decisión
  humana requerida por hallazgo.
- No-audio (`SIN_RELACION_EXCEL`, `STATUS_NOT_CONFIRMED`,
  `ACCOUNT_SOURCE`, `OUTPUT_NAME_MISSING`, `INVALID_DURATION`,
  negociación cuyo único pendiente es un dato externo como el corte
  con importe/fecha/aceptación confirmados) queda `NO_VERIFICABLE`
  en cobertura parcial, sin penalizar al gestor, sin clasificación
  `SIN_RELACION_EXCEL` y sin MAL DICTAMINADO sin dictaminación
  original. Sin evaluación o con duración ilegible no se aprueba:
  clasificación `NO_VERIFICABLE`, no REVISAR.
- Excel: hoja `REVISION_PENDIENTE` solo con duda de audio, tipo de
  duda, estado de tercera escucha, fragmentos/tiempos, qué se
  entendió en cada pasada y qué debe decidir la persona; hoja
  `NO_VERIFICABLES` separada; denominador concluyente excluye
  REVISAR y NO_VERIFICABLE; causas REVISAR agregadas por código.
- El paquete anterior r80 (`9422f420…`) queda superado por esta
  entrega; usar solo el ZIP nuevo con su SHA-256.
- Pruebas del criterio: `tests/test_r80_revisar_tercera_escucha.py`
  (9 casos) + 6 pruebas históricas actualizadas al criterio con
  trazabilidad en el propio test. Baseline dirigido previo: 149
  pasadas. Primera regresión completa: 4,336 pasadas, 10 fallos
  (comportamiento anterior y una degradación mixta demasiado amplia,
  corregida: solo degrada si todos los motivos son el dato externo).
  Regresión completa final: **4,346 pasadas, 0 fallos, 33 omitidas**
  (4,379 pruebas). Exportaciones sintéticas verificadas con
  `verificar_reportes.py` (`ok: true`), incluida hoja
  `REVISION_PENDIENTE` con evidencia de tercera escucha y hoja
  `NO_VERIFICABLES`.

## Actualizador v3: autolocalización (primer fallo real, 2026-12-28)

Danny ejecutó `ACTUALIZAR_R80.cmd` del paquete v2 desde Descargas y
bloqueó sin escribir: el lanzador se quedó con `py -3` del sistema y
el destino elegido no contenía `app/`/`main.py`. Causa raíz: el
actualizador dependía de que la usuaria seleccionara la carpeta
correcta y de un venv junto al paquete, no junto a la instalación.

- `actualizar_r80.py` autolocaliza la instalación en rutas acotadas
  verificadas (`C:\MRS_Desarrollo\SpeechA\proyecto\
  MRS_Speech_Analytics_v3.6.19_Revision` primero y búsqueda acotada
  bajo `C:\MRS_Desarrollo`, profundidad limitada, sin enlaces,
  excluyendo venv/.venv/__pycache__/respaldos y la carpeta del
  paquete): una candidata se muestra y se confirma sí/no, varias van
  a selector gráfico con opción manual, ninguna cae al selector
  gráfico/manual. Nunca actualiza una carpeta sin `app`/`main.py` ni
  la carpeta del paquete.
- Localiza el venv validado junto al destino (destino, padre y
  abuelo; `venv`/`.venv` con `pyvenv.cfg`) y se re-ejecuta con ese
  intérprete, registrándolo; sin venv dice las rutas revisadas y, si
  faltan dependencias, bloquea sin instalar nada.
- Mensajes en español claro con motivo y siguiente acción; códigos
  de salida explicados en la ventana, que queda abierta.
- Pruebas: `tests/test_r80_actualizador.py` (12 casos: único/varios/
  ninguno, exclusiones, confirmación aceptada/rechazada, venv junto
  a destino/padre, enlace del intérprete, re-ejecución, paquete en
  Descargas sin venv, destino inválido y carpeta del paquete sin
  escribir). Dirigidas segundo motor/reportes/REVISAR + actualizador
  sin regresión. Regresión completa: **4,357 pasadas, 0 fallos, 33
  omitidas** (la corrección posterior del enlace del intérprete del
  venv se verificó con las dirigidas del actualizador, 12/12).
- Paquete v3 verificado extrayéndolo fuera de una instalación
  sintética en ruta con espacios, con venv junto al destino:
  `--verificar-solo` con destino entre comillas salió 0 sin escribir
  y la aplicación salió 0 con respaldo previo y 259 archivos
  verificados por SHA-256. El paquete v2 queda superado; usar solo
  el v3 con su SHA-256.

## Corrección v4 — dependencia opcional pptx (2026-12-29)

- Fallo real de Danny: el v3 autolocalizó instalación y venv
  (`C:\MRS_Desarrollo\SpeechA\.venv`), pero bloqueó sin escribir porque
  a ese venv le falta `pptx`. Causa raíz: el actualizador trataba
  `docx`/`pptx` como requeridas, cuando solo se importan
  perezosamente al exportar Word/PowerPoint; el reporte Excel central
  usa `openpyxl`.
- Actualizador: dependencias clasificadas por uso real. Solo
  `openpyxl` bloquea si falta. Si falta `python-docx` o
  `python-pptx`, la actualización procede con estado degradado
  declarado (salida 4), aviso en español de qué formato queda no
  disponible y cómo habilitarlo después en el venv con autorización,
  registrado en el reporte (`optional_export_imports_missing`). No se
  instala ni descarga nada. Mensaje de venv detectado ya no se
  duplica por la re-ejecución.
- Exportación histórica y consolidada: sin `pptx`/`docx` ese formato
  se omite y se reporta en `unavailable_formats` (y en el manifiesto
  histórico); los demás formatos sí se generan y la UI anuncia el
  formato no generado, nunca un éxito falso. Word como único formato
  sin `python-docx` da error claro en español.
- Chequeo de arranque (`tools/check_startup_environment.py`, ahora
  incluido en el paquete): `docx`/`pptx` son opcionales; su ausencia
  avisa y no declara inoperante el programa ni impide elegir ese
  venv. Los componentes del núcleo siguen bloqueando.
- Pruebas nuevas: falta pptx/docx degrada sin bloquear, falta
  openpyxl bloquea sin escribir, exportación sin pptx genera Excel y
  reporta PowerPoint no disponible, Word sin docx con Excel generado,
  arranque sin opcionales y mensaje de venv único. Dirigidas
  actualizador/arranque/reportes: 91 pasadas. Regresión completa:
  **4,365 pasadas, 0 fallos, 33 omitidas**.
- Paquete v4 verificado extrayéndolo fuera de una instalación
  sintética en ruta con espacios, con venv sin `pptx` junto al
  destino: `--verificar-solo` salió 4 degradado declarado sin
  escribir y la aplicación salió 4 con respaldo previo y 260
  archivos verificados por SHA-256, aviso PowerPoint no disponible
  y mensaje de venv una sola vez. El paquete v3 queda superado; usar
  solo el v4 con su SHA-256.


## Laboratorio Whisper (v5)

Perfiles `actual`/`calidad`/`rendimiento` detrás de configuración, sin
cambiar el comportamiento por defecto ni descargar modelos. Tras
actualizar, ejecuta `LABORATORIO_WHISPER.cmd`, elige hasta 3 audios de
muestra y comparte solo `RESUMEN_ANONIMIZADO.json`. Dictamen y riesgos:
`DICTAMEN_WHISPER.md`. Ninguna mejora se declara sin esa medición en tu
Windows y adjudicación humana.

## Venv validado por importación real (v6)

Fallo real de Danny (2026-12-29, laboratorio v5): autolocalizó la
instalación y `C:\MRS_Desarrollo\SpeechA\.venv`, creó la carpeta de
resultados y al cargar Whisper small falló con `ImportError: DLL load
failed while importing ctranslate2._ext: Una directiva de Control de
aplicaciones bloqueó este archivo`, salida 1, instalación intacta.
Causa raíz: actualizador y laboratorio elegían el venv por existencia
(`pyvenv.cfg`), no por capacidad real; ese mismo `.venv` ya carecía de
`pptx`. Corrección en una pasada: ambos buscan venvs candidatos
acotados (destino/padre/abuelo, `C:\MRS_Desarrollo\SpeechA` y
subcarpetas conocidas tipo `r76*`/`venv`/`.venv`, profundidad limitada,
sin seguir enlaces), prueban cada uno en subproceso con timeout
importando `ctranslate2`, `faster_whisper` y `openpyxl`, eligen el
primero que realmente carga y muestran el resultado exacto de cada
prueba. Si ninguno carga, bloquean sin escribir con mensaje en español:
qué DLL bloqueó Control de aplicaciones, qué entornos se probaron y la
siguiente acción segura (entorno ya validado en otra ruta, autorización
del administrador sobre el archivo firmado); nunca desactivar Control
de aplicaciones/Smart App Control ni instalar paquetes sueltos. El
laboratorio ya no crea carpeta de resultados antes de verificar modelo
local existente y Whisper cargado; si bloquea deja
`DIAGNOSTICO_LABORATORIO_WHISPER.json` junto al laboratorio. Paquete
acumulativo v6 sobre v5/`ff3c0c5` con todo lo de hoy.
