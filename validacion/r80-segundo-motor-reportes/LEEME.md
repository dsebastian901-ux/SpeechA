# r80 — segundo motor y reportes (actualización sobre instalación existente)

Candidato de desarrollo, **no instalador ni aprobación de producción**. No
contiene modelos, audios, checkpoints ni datos de clientes. No acredita
cierre operativo, REVISAR ≤5%, cero falsas aprobaciones ni 500 audios/8 h;
eso requiere evidencia en tu Windows y adjudicación humana.

## Qué cambia

- El segundo motor consume planes aceptados de 2–3 parcialidades
  (multipartes/reestructuras) vinculados a fuente; importes, fechas,
  ventana, comprobante y lugares los validan las reglas MRS existentes.
  Sin evidencia completa no hay promoción y queda REVISAR. No se infiere
  autorización de reestructura.
- Titular cuelga solo con anuncio atribuido al titular (o metadatos
  acústicos); nunca por último hablante ni texto entre corchetes.
- Reportes: modalidad A/B/C detectada, sin MAL DICTAMINADO sin
  dictaminación original, auditorías completas separadas de parciales,
  denominadores concluyentes declarados, causas REVISAR agregadas,
  conciliación y auditoría normativa legibles, nota de gestión con texto,
  afirmaciones y fragmento de respaldo.

## Actualizar

1. Verifica el SHA-256 del ZIP entregado (`Get-FileHash -Algorithm SHA256`).
2. Extrae en una carpeta nueva, fuera de la instalación.
3. Ejecuta `ACTUALIZAR_R80.cmd`. Selecciona la carpeta del programa
   existente (la que contiene `app` y `main.py`); las rutas con espacios
   o comillas se aceptan.
4. El preflight verifica intérprete, dependencias, identidad de modelo
   (real01 vs semillas) y la aprobación baseline r78 existente **sin
   crearla ni extenderla**. Si bloquea, no escribe nada y la ventana
   queda abierta con el motivo y el código de salida.
5. Antes de reemplazar crea `respaldos_r80\respaldo_antes_r80_*.zip` en la
   instalación y verifica cada archivo por SHA-256 al terminar. Conserva
   modelos, checkpoints, venv, baseline, resultados y revisiones humanas.
6. Si el estado final dice DEGRADADO, el programa se actualizó pero el
   modelo o la baseline no se localizaron en las rutas acotadas: no
   proceses hasta resolverlo con las rutas ya validadas.

Para solo verificar sin escribir:
`ACTUALIZAR_R80.cmd --destino "C:\ruta\al\programa" --verificar-solo`
