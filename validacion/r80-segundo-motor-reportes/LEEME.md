# r80 v3 — segundo motor, reportes y criterio REVISAR

Actualización sobre la instalación existente. No es instalador ni
aprobación de producción; no contiene modelos, audios, checkpoints ni
datos de clientes. Los paquetes r80 anteriores (v1 y v2) quedan
superados: usa solo este v3 con su SHA-256.

## Qué contiene

- Segundo motor con multipartes/reestructuras de 2–3 parcialidades
  vinculadas a fuente, validadas por las reglas MRS existentes.
- Reportes con modalidad A/B/C, auditorías completas separadas de
  parciales, cobertura y no verificables, causas REVISAR agregadas.
- Criterio confirmado: REVISAR solo por duda de audio que sigue tras
  la tercera escucha focalizada; lo no-audio queda NO_VERIFICABLE sin
  penalizar al gestor.

## Actualizar

1. Verifica el SHA-256 del ZIP (`Get-FileHash -Algorithm SHA256`).
2. Extrae el ZIP en una carpeta nueva, por ejemplo en Descargas. No
   lo extraigas dentro de la instalación.
3. Ejecuta `ACTUALIZAR_R80.cmd`. El actualizador busca solo tu
   instalación existente en las rutas conocidas
   (`C:\MRS_Desarrollo\...`, verificando que contenga `app` y
   `main.py`):
   - Si encuentra una, te la muestra y te pide confirmar con sí o no.
   - Si encuentra varias, te deja elegir de la lista o manualmente.
   - Si no encuentra ninguna, te pide la carpeta con selector.
4. También localiza el venv ya validado junto a la instalación
   (carpeta `venv` o `.venv` en la instalación o en sus carpetas
   padre) y se re-ejecuta con ese intérprete; la ventana dice qué
   carpeta detectó y qué intérprete usa. Si el venv no aparece, dice
   qué rutas revisó; no instala nada.
5. Antes de reemplazar crea `respaldos_r80\respaldo_antes_r80_*.zip`
   dentro de la instalación y verifica cada archivo por SHA-256 al
   terminar. Conserva modelos, checkpoints, venv, baseline,
   resultados y revisiones humanas. La aprobación baseline r78 se
   reconoce sin crearla ni extenderla; real01 nunca se sustituye por
   semillas.
6. Si bloquea, no escribe nada, la ventana queda abierta y el mensaje
   dice el motivo exacto y la siguiente acción. Si termina con estado
   degradado declarado, revisa los avisos: si el modelo, la baseline o
   el venv no se localizaron, no proceses hasta resolverlo con las
   rutas ya validadas; si el aviso es solo que falta `python-pptx` o
   `python-docx`, la actualización sí se aplicó, puedes procesar y
   generar reportes Excel, y solo la exportación PowerPoint o Word
   queda no disponible hasta instalar ese paquete en el venv con tu
   autorización (el actualizador no instala ni descarga nada). Solo
   `openpyxl`, necesaria para los reportes Excel, bloquea la
   actualización si falta.

Para solo verificar sin escribir:
`ACTUALIZAR_R80.cmd --destino "C:\ruta\al\programa" --verificar-solo`


## Laboratorio Whisper (v5)

Perfiles `actual`/`calidad`/`rendimiento` detrás de configuración, sin
cambiar el comportamiento por defecto ni descargar modelos. Tras
actualizar, ejecuta `LABORATORIO_WHISPER.cmd`, elige hasta 3 audios de
muestra y comparte solo `RESUMEN_ANONIMIZADO.json`. Dictamen y riesgos:
`DICTAMEN_WHISPER.md`. Ninguna mejora se declara sin esa medición en tu
Windows y adjudicación humana.
