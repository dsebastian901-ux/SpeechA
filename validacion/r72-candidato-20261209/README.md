# r72 — candidato Windows x64 generado para validación física

**Candidato disponible; no listo para producción.** Misma rama `codex/r72-cierre-empaquetado`. Código compilado `28f94e68b6d3305df693d632f56daf52eee7d91d`.

[Descargar el artefacto Windows x64](https://github.com/dsebastian901-ux/SpeechA/actions/runs/48367446501/artifacts/16317127738) — aproximadamente 4 GB, contiene el instalador EXE, el ZIP portable y los informes. Requiere sesión GitHub con acceso al repositorio. Extraer el artefacto descargado; para instalar, ejecutar `MRS-Speech-Analytics-Candidato-r72-Setup.exe`. Para portable, extraer el ZIP interno y abrir `MRS-Speech-Analytics.exe`. Los modelos Small y Medium están incluidos. Los accesos administrativos están en `Herramientas_administrativas` y exigen el acceso local existente. El artefacto tiene retención de siete días; expiración exacta y SHA256 del archivo de descarga en [RESULTADOS.json](RESULTADOS.json).

| Comprobación real | Resultado |
|---|---|
| Suite completa Windows Server 2025 | 3780 pasaron, 2 omitidas; 0 fallos/errores |
| Suite completa Windows Server 2022 | 3780 pasaron, 2 omitidas; 0 fallos/errores |
| Módulos afectados Linux | 235 pasaron, 0 fallos |
| Gramática Inno candidato y normal | Ambas ramas compiladas por ISCC con archivos de prueba; esos instaladores de prueba no se entregan |
| PyInstaller / Inno / ZIP portable reales | Generados; inventario SHA256 y CRC ZIP comprobados |
| EXE portable e instalado | Cargaron y reutilizaron Small/Medium reales CPU INT8; Python fuera de PATH; conexiones Python bloqueadas |
| Instalar, reinstalar, desinstalar | Conservaron hashes e identidad de archivos de un perfil sintético con cuentas firmadas, contraseñas, permisos individuales, reglas, preferencias, checkpoint y modelos existentes |
| Referencia independiente de 22 | 11 REVISAR, 7 FALLA_GRAVE y 4 aprobaciones; 0 recuperaciones nuevas; 20/22 calidad y 14/22 estatus |

[Ejecución completa y artefactos](https://github.com/dsebastian901-ux/SpeechA/actions/runs/48367446501). Los dos casos omitidos en Windows son pruebas GUI antiguas que exigen DISPLAY; no se cuentan como aprobados. La validación física sigue [pendiente](VALIDACION_FISICA.md).

[Qué cambió](CAMBIOS_Y_ALCANCE.md). La última aclaración de ARCO se aplica al tercero que desconoce al titular, no como guion obligatorio del titular ordinario. El ejemplo histórico positivo solo se actualizó al correo privacidad1 indicado por la usuaria; su expectativa de calidad no se cambió.

El diagnóstico nativo reprodujo el fallo de handles de Tcl: redirección fd completó una inicialización y falló en la siguiente; canales estables completaron 60 sin errores. Se cambió la captura de pytest a sys, conservando los casos y aserciones. [Defecto upstream](https://github.com/python/cpython/issues/161620). El comentario inválido del bloque Pascal de Inno fue corregido y probado con el compilador real. Los dos fallos anteriores permanecen documentados; no fueron considerados éxitos.

La comprobación del perfil utiliza datos y contraseñas sintéticos, nunca cuentas de la usuaria. Comprueba conservación, no un inicio de sesión interactivo en Windows 11 físico. Quitar Python de PATH en un runner que tiene Python instalado no equivale a una máquina limpia sin Python. Bloquear sockets Python no equivale a deshabilitar la red del sistema. No se realizó escucha humana ni se resolvieron las dos discrepancias de calidad y ocho de estatus del lote real. El reanálisis local fue sobre `0e455fa`; sus módulos de servicios no cambiaron al código compilado y se conservaron ASR/relecturas sin nuevas inferencias.

El candidato tiene AppId, carpeta de programa y accesos distintos de la instalación estable. Los datos operativos permanecen en `%LOCALAPPDATA%\MRS_Speech_Analytics`; los modelos existentes no se sobrescriben ni mezclan. La compilación de producción sigue bloqueada por los controles originales; el alcance autorizado es exclusivamente la validación física de este candidato. No se agregaron MRS Academy, Auditoría de gestiones ni diseño nuevo.
