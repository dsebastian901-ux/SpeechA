# Corrección funcional de calendario contextual

Base: `adddae86`, rama `fix/r68-calendario-contextual`. Se enlazan propuesta, calendario y recapitulación aceptada con sus posiciones originales; se comprueban día de semana y mes explícitos. La aceptación entra en el mismo ciclo cronológico que las demás decisiones: la duda sobre transferencia no revoca el convenio, pero una cancelación o una condición financiera posteriores sí se conservan. Al modificar una parcialidad se mantiene el origen de las demás. No se cambia Analytics, su puntuación, sus políticas, la GUI, los usuarios ni Whisper.

**Checkpoint real de 22 llamadas:** REVISAR **22 → 21**; **0** aprobaciones nuevas; **1** FALLA_GRAVE. En C01 se recupera CONVENIO con sus tres parcialidades; la última fecha queda fuera del plazo permitido y su destino operativo es NEGOCIACION_INVALIDA. Todas las calificaciones originales se conservan. `COMPARATIVO_22.csv` explica cada caso pendiente sin identificar clientes ni gestores; C01–C22 conservan el orden del checkpoint adjunto.

El reanálisis usa la ruta productiva `checkpoint_reanalysis.reanalyze_checkpoint → AnalyticsService`, con `acoustic=False` y ejecución de Whisper prohibida durante la comprobación. Conserva las 22 transcripciones y las 281 relecturas originales. Verifica igualdad entre dictamen, metadatos y Excel. No se copian ni modifican audios.

Los originales de estas llamadas no están disponibles localmente: los registros acústicos se preservan, pero no se elimina la comprobación de huella para consumir su corroboración favorable. No se realizó escucha humana ni prueba en Windows físico. Los resultados son de las transcripciones disponibles, no una certificación acústica.

Desde `proyecto/MRS_Speech_Analytics_v3.6.19_Revision`: `python -m pytest -q tests/test_distributed_schedule_r68.py` o `python -m pytest -q --tb=short`. `PRUEBAS.json` registra las ejecuciones finalizadas y las huellas del código comprobado. El checkpoint y los Excel reales se mantienen fuera de Git.

Para repetir únicamente reglas sobre el archivo real, sin nuevas inferencias: `python tools/reanalyze_checkpoint.py --checkpoint RUTA_CHECKPOINT.json --output-dir CARPETA_NUEVA --no-acoustic` (desde el proyecto).
