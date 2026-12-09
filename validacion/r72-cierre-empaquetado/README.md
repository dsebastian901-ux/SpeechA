# r72: código consolidado, aceptación todavía incompleta

Código probado: `88babd23a14ba70ba46d6fb56e88d855a6e516cc`. Rama `codex/r72-cierre-empaquetado`, base r71 `f1d5561`. No se modificaron r70 ni r71.

| Comprobación | Resultado real |
|---|---|
| Suite completa Linux | 3756 pasaron; 8 omitidas por requerir Windows; 0 fallos |
| Suite completa Windows Server 2022 | 3762 pasaron; 2 omitidas; 0 fallos |
| Parser PowerShell | Correcto en Windows nativo |
| Tres lotes históricos | 22 + 100 + 79 = 201 evaluaciones; 186 transcripciones distintas; 0 errores técnicos |
| Conservación de evidencia | 315 relecturas guardadas intactas, incluidas las 281 del lote de 22; ninguna nueva inferencia en esos reanálisis |
| Lote real de aceptación de 22 | r71 → r72: 11 → 11 REVISAR; 7 → 7 FALLA_GRAVE; 4 → 4 aprobaciones (3 directas y 1 con etiqueta corregida) |
| Recuperaciones adicionales de REVISAR en r72 | **0**; no atribuir a r72 la mejora previa de r71 |
| Comparación con referencia independiente | 20/22 calidad, 14/22 estatus; 0 aprobaciones inesperadas; expectativas conservadas |

[Regresión nativa](https://github.com/dsebastian901-ux/SpeechA/actions/runs/48338430373). [Resultados y fuente exacta](PRUEBAS.json). [Comparativo individual de 22](COMPARATIVO_22.csv). [Lotes históricos](LOTES_HISTORICOS.json). [Cambios productivos](CAMBIOS.md). [Alcance de los 15 requisitos](ALCANCE_VALIDACION.csv).

La regresión nativa usa datos sintéticos y Python instalado, no audios de clientes ni un instalador. No es una prueba sobre Windows 11 físico. Los lotes históricos comprueban compatibilidad, conservación y ejecución, no precisión contra etiquetas verdaderas.

La ruta productiva BatchService y la ruta de reanálisis completaron una tercera escucha pendiente en pruebas de integración con decodificador controlado. Además, una llamada histórica con audio y lecturas genuinas pasó por la API real de WhisperService con Medium CPU/INT8: solo una nueva tercera lectura, 26.11 s de inferencia y 30.00 s totales; finalizó INSUFICIENTE y mantuvo REVISAR. Su estado intermedio fue simulado recortando la lectura tercera del registro privado; no fue una interrupción real de Windows. La relectura automática habría omitido ese fragmento histórico porque la dependencia primaria ya estaba resuelta; no se presenta esta prueba como recuperación automática de aprobación.

Small y Medium decodificaron realmente un fragmento histórico de 12 s en Linux con conexiones Python bloqueadas y flags offline. Los métodos de carga/transcripción probados permanecen iguales; el motor final evaluó también esas salidas guardadas. No hubo escucha humana ni prueba de red deshabilitada a nivel de sistema. La medición de SHA para un archivo de 16 MiB bajó el pico de asignación Python de 16,781,754 a 2,102,398 bytes; no es una medición de RAM total del programa instalado.

Dos audios históricos con sus transcripciones y relecturas reales pasaron por BatchService con los originales presentes: checkpoint, Excel, dashboard, etiquetas/carpetas y SHA de copias coincidieron. Se simuló un estado interrumpido guardado y se recuperó sin inferencias nuevas ni intentos de red. Esto no sustituye instalación, actualización o corte eléctrico en Windows.

Las credenciales firmadas, permisos individuales y preferencias se comprobaron con cuentas sintéticas. Las 33 llamadas a add_penalty y 43 archivos de GUI/autenticación/seguridad/entrada se conservaron idénticos. No hay diseño nuevo, MRS Academy ni Auditoría de gestiones agregada.

**No está lista para producción ni autorizada para compilar.** Persisten las discrepancias y recursos de [INCIDENCIAS.md](INCIDENCIAS.md). Falta el checkpoint discrepante de Windows, los originales del lote de 22 y la validación instalada en Windows 11 sin Python/red. La configuración [Windows](../../packaging/windows/README.md) incluye runtime y protege datos/modelos, pero los controles bloquean Build/Installer por aceptación operativa incompleta. No se fabricaron resultados acústicos, aprobaciones o pruebas de instalación.

Los nombres originales, fragmentos ASR, checkpoint y Excel detallados se entregan fuera de GitHub. Los CSV públicos usan alias C01–C22. Para reproducir la suite: instalar las dependencias fijadas en entorno de pruebas, entrar al proyecto y ejecutar el comando de PRUEBAS.json. El reanálisis requiere los archivos privados exactos y la herramienta de administración existente; la suite sintética no sustituye esos datos.
