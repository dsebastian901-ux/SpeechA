# r74: código corregido, aceptación operativa pendiente

Rama `codex/r74-estabilizacion-integral`. Base r73 `06d40fe`, con
`fix/r73-checkpoint-roundtrip` (`004a928`) integrado. No se generó instalador.
Esta entrega no acredita todavía una reparación integral ni liberación para producción.

## Cambios productivos comprobados

- Identificación: negar la entrega de información («no puedo dar cantidades») no constituye una dificultad de pago del titular. Las instrucciones al destinatario («para que pague») tampoco prueban que hable el titular.
- Interlocución: una respuesta breve afirmativa a una pregunta inmediata de parentesco o conocimiento puede acreditar al tercero conocido, sin inventar parentesco, recepción de recado ni identidad acústica.
- Privacidad: asociar el dato protegido con su cláusula, hablante contextual y receptor vigente. Reconocer meses de atraso vinculados a la deuda aunque los separen segmentos ASR. No confundir antigüedad de tarjeta, promociones o planes con mora; no arrastrar el tercero a una conversación posterior con el titular.
- Recuperación: un indicador general de escucha pendiente no crea otra inferencia cuando sus causas específicas requieren información externa, atribución o evidencia ya existente. Se conservan los bloqueos independientes.
- Checkpoints: los lectores reales de lotes restauran los metadatos canónicos omitidos por compactación; preservan conflictos y evidencias originales.
- Modelos: reutilizar Medium cargado sin sustituir Small; invalidar al cambiar los archivos. Una carpeta vacía no acredita disponibilidad. La regresión nativa descubrió que ChangeTime puede permanecer igual: Windows comprueba además el contenido mediante SHA256 en bloques. La mejora de caché medida en Linux no se atribuye a Windows.
- Empaquetado: aceptar el manifiesto legítimo del importador offline (`network_used: false`), manteniendo arquitectura, hashes y rechazo de metadatos extraños. Preparar el nombre `MRS-Speech-Analytics-r74-Setup.exe`, sin eludir las condiciones de liberación.

No se modificaron interfaz, cuentas, permisos, configuración operativa, reglas de puntuación ni el mínimo de 80. Se conservan las 33 llamadas a penalizaciones del motor; las expectativas históricas de calidad no se rebajaron. Solo se actualizó el literal de identidad de revisión en una prueba existente. No se incorporó MRS Academy.

## Resultado operativo disponible

707 evaluaciones históricas en cinco conjuntos; 692 transcripciones distintas no vacías.
Se cuenta cada lote por separado, como fue solicitado.

| Clasificación | r72 | r73 | r74 |
|---|---:|---:|---:|
| REVISAR | 403 | 401 | 400 |
| FALLA_GRAVE | 79 | 80 | 81 |
| Aprobaciones, todas las carpetas | 171 | 171 | 171 |

Frente a r73, un REVISAR se cierra como FALLA_GRAVE por divulgación de mora detallada a un tercero; **cero aprobaciones recuperadas**. Otras dos llamadas corrigen interlocutor o estatus, pero conservan bloqueos independientes. Las aprobaciones mantienen al menos 80 puntos. No hubo errores técnicos en el reanálisis.

[COMPARATIVO_707.csv](COMPARATIVO_707.csv) contiene las tres versiones por caso anónimo, puntuación, estatus, interlocutor y bloqueos restantes. [RESULTADOS.json](RESULTADOS.json) detalla los cambios y la procedencia del código. No contiene nombres de clientes, gestores, tarjetas, teléfonos ni transcripciones.

Las 707 evaluaciones se ejecutaron nuevamente con el código consolidado, reutilizando las transcripciones y las 315 relecturas almacenadas: mismos puntos, clasificación, estatus e interlocutor; originales y evidencias intactos. Se probaron la generación de Excel y los lectores reales. Esta ejecución no es una nueva escucha.

## Aceptación independiente

Se determinaron expectativas leyendo conversaciones completas antes de sus resultados individuales. Un caso que expuso un defecto pasó a desarrollo y fue reemplazado mediante selección ciega; su expectativa original se conserva.

De ocho casos finales, siete tienen una hipótesis de calidad definida: cinco coinciden y dos discrepan en ARCO. Una aprobación adicional necesita comprobar acústicamente los dígitos del contacto. Estas tres situaciones también aparecen en r72 y r73 y siguen pendientes. No hay escucha humana ni audios originales de esos casos para arbitrar los resultados; no se declara tasa de falsos aprobados ni exactitud acústica. Las expectativas no se cambiaron para ocultar desacuerdos. Véase [ACEPTACION_INDEPENDIENTE.json](ACEPTACION_INDEPENDIENTE.json).

## Pruebas y rendimiento

Linux: **3979 aprobadas, 11 omitidas, cero fallos**, de 3990 pruebas recogidas; GUI ejecutada en pantalla virtual. Una primera ejecución GUI carecía de servidor gráfico y falló; se corrigió el entorno y se repitió la suite completa. Las omisiones finales corresponden a CMD de Windows, Inno nativo y ChangeTime nativo.

Windows Server 2022: **3988 aprobadas, 2 omitidas, cero fallos**, de 3990 pruebas. La prueba nativa de modificación del modelo conserva su aserción original y pasó con la corrección; las dos ejecuciones previas que la descubrieron siguen registradas en la evidencia. [Ejecución final verificable](https://github.com/dsebastian901-ux/SpeechA/actions/runs/49015038892).

Los resultados exactos, omisiones por plataforma, huellas y ejecución de Windows constan en [PRUEBAS_LINUX.json](PRUEBAS_LINUX.json), [PRUEBAS_WINDOWS.json](PRUEBAS_WINDOWS.json) y [CODIGO_SHA256.json](CODIGO_SHA256.json). Las pruebas de Windows se ejecutan desde fuente en Windows Server 2022 con Python 3.10 x64; no equivalen a probar un instalador en Windows físico sin Python.

Se distingue expresamente:

- Reanálisis sin inferencia: 707 evaluaciones, sin conexiones ni nuevas transcripciones. Las bases de 403 casos de r72/r73 usan AnalyticsService; las demás bases y r74 pasan por reanálisis y exportación.
- Audio real: dos grabaciones históricas originales (196.7 segundos en total), con inferencia Small CPU INT8 nueva, 88.67 segundos de ejecución y aproximadamente 1.15 GiB de pico RSS. Ambas aprobaron con 100 en esa pasada; las transcripciones varían entre pasadas. No necesitaron recuperación Medium. Se verificó reanudación sin retranscribir y concordancia Excel/checkpoint/copias.
- Preparación de Medium real: cinco solicitudes, una carga; 4.69 GB leídos para hashes en r73 frente a 1.56 GB en r74, 12.01 frente a 8.40 segundos en Linux. Se desactivó explícitamente la decodificación: esto no mide reconocimiento acústico ni procesamiento completo.
- Reanálisis comparable de 304 registros: CPU r73 184.40 s y r74 188.04 s; pico RSS 414564 y 416832 KiB. No se demuestra mejora adicional de tiempo ni memoria en r74. No se atribuye a r74 la mejora previa de r73 frente a r72.

[RENDIMIENTO.json](RENDIMIENTO.json) conserva métricas y alcance por etapa. Las dos grabaciones reales se procesaron antes de las últimas correcciones de atribución y caché; luego se reutilizó su ASR intacto por el flujo productivo actualizado. No se presenta ese refresco como nueva inferencia.

## Impedimentos y liberación

Los ZIP solicitados `MRS_r72_lote_107.zip` y `MRS_r72_lote_437.zip` no están disponibles entre los adjuntos accesibles. Por ello no se ejecutaron los 496 registros específicos solicitados. Los históricos anteriores no los sustituyen.

Faltan aceptación representativa suficiente, arbitraje de las discrepancias, grabaciones de los casos pendientes, rendimiento en i5-6500T/8 GB y Core Ultra 7/32 GB, y validación instalada en Windows 11: offline sin Python externo, instalación limpia, actualización, desinstalación, preservación de estado y permisos ACL. No se acredita la meta de 500 audios en ocho horas. El instalador conserva actualmente `MinVersion=10.0.22000` (Windows 11): el equipo i5 mostrado tiene Windows 10, por lo que su instalación también requiere resolver y validar la compatibilidad de sistema operativo; no se cambió ese requisito sin probarlo.

Se preservaron las ramas base y los originales; los datos privados permanecen fuera de Git. El [MANIFEST_ENTREGA.json](MANIFEST_ENTREGA.json) mantiene bloqueada la distribución. **No existe EXE ni enlace de descarga del instalador r74.** El código está disponible en la rama indicada. No se declara ausencia universal de regresiones a partir de pruebas automáticas exitosas. [CAMBIOS_COMPROBADOS.csv](CAMBIOS_COMPROBADOS.csv) relaciona causas, funciones, pruebas y límites de cada corrección.

Para repetir el reanálisis privado, desde la carpeta de la aplicación y con su entorno de dependencias: `python tools/reanalyze_checkpoint.py --checkpoint <copia-privada.json> --output-dir <carpeta-nueva> --no-acoustic`. La suite completa se ejecuta con `python -m pytest --capture=sys tests`; Linux necesita una pantalla X para las pruebas GUI. El workflow `r72-windows-regression.yml` conserva su nombre histórico y ejecuta la rama seleccionada, incluida r74. Los datos reales no forman parte del repositorio.
