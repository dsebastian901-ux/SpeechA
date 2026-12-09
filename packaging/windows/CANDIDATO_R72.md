# Candidato Windows x64 para validación física

Autorizado por la usuaria el 09/dic/2026. Se conserva la rama r72. `Build-Release.ps1` y su control de aceptación operativa/instalación mantienen sus requisitos de producción.

`Build-Candidate.ps1` usa un control separado que exige propósito explícito de validación, regresión completa del mismo código, manifiesto de fuentes intactas y limitaciones abiertas declaradas. Nunca pone aceptación operativa o producción en verdadero. Compila un único candidato con PyInstaller, sella SHA256 de todos sus archivos y genera ZIP portable e instalador Inno sobre esos archivos.

El instalador candidato tiene AppId y carpeta de programa distintos para no reemplazar una instalación estable. Conserva el perfil operativo existente y los modelos; se debe respaldar el perfil antes de una validación física. Sus accesos a herramientas administrativas usan el mismo EXE con los permisos locales existentes. No necesitan Python externo. No se incluye código Python arbitrario de herramientas del equipo de compilación: la lista contiene exclusivamente las 12 herramientas existentes protegidas por autenticación.

La comprobación `--mrs-runtime-check` adapta la comprobación local de dependencias al programa empaquetado. Importa módulos existentes, comprueba Small/Medium CPU INT8 locales y reutilización del modelo; bloquea conexiones Python. Es diagnóstica y no concede permisos, evalúa llamadas ni revela cuentas. No equivale a una certificación de red bloqueada a nivel de sistema.

CI Windows Server 2025 comprueba fuentes, compila, ejecuta el EXE sin Python en PATH y verifica instalación/reinstalación/desinstalación con un perfil sintético. No contiene clientes, audios, checkpoints reales ni credenciales de la usuaria. El ensayo con perfil sintético no es una actualización desde un instalador histórico real ni una prueba física Windows 11.

Los modelos oficiales públicos se obtienen expresamente como entradas del equipo de compilación desde Systran/faster-whisper-small y medium, fijando la revisión resuelta y registrando los SHA256 reales. No se descargan modelos en el programa instalado. Los existentes no se sobrescriben ni mezclan. Los artefactos tienen retención de 7 días y están marcados para validación, no producción.

La aclaración ARCO final se registra en AGENTS.md: procedimiento para desconocimiento del titular, identificación del propietario de la línea y comprobante de propiedad, correo privacidad1@bradesco.com.mx; derechos del titular atendidos por separado. Solo se actualiza el correo del fixture positivo antiguo para que represente esa instrucción; no se cambia su resultado esperado.

## Captura de pruebas y Tcl en Windows
La primera corrida completa Server 2025 sobre `a0a8eb8` se bloqueó por un error `init.tcl` de inicialización de GUI (3,780 casos: 0 fallos de aserción, 1 error, 2 omisiones); Server 2022 pasó los mismos 3,780 casos sin errores. No se ocultó ese resultado ni se compiló con él. Se incorpora un diagnóstico aislado de handles, vinculado al defecto upstream [CPython #161620](https://github.com/python/cpython/issues/161620), y se usa captura `sys` en lugar de redirigir descriptores nativos. Esto conserva todas las pruebas y aserciones; no modifica Tk, la GUI ni el motor de dictaminación. Los resultados reales del diagnóstico y de la nueva suite se entregan al terminar la ejecución.
