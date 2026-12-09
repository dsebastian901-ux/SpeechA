# Preparación Windows 11 x64 r72

**Configuración de compilación y candidato de validación; no es una certificación de producción.** El EXE, instalador y ZIP portable se generaron y comprobaron en Windows Server. Descarga, evidencias y límites: [candidato r72](../../validacion/r72-candidato-20261209/README.md). Windows 11 físico sigue pendiente.

El destino usa PyInstaller onedir y CPython 3.10 x64 incluido. El usuario final no necesitará instalar Python. Inno Setup 6 genera acceso directo y desinstalador. No hay pip, descargas de modelos ni actualización por red en el programa instalado. No se incluye MRS Academy ni se agrega Auditoría de gestiones.

## Entradas y compilación

En un equipo de compilación Windows x64, preparar un entorno Python 3.10 con `python -m pip install -r packaging/windows/requirements-build.txt`. Esto es una preparación del equipo de desarrollo; el runtime final se distribuye dentro del programa.

Proporcionar una carpeta local con `small/` y `medium/`, archivos CTranslate2/Faster-Whisper completos, sin enlaces, correspondientes a la arquitectura indicada. Se valida su contenido; no se renombran pesos de otro tamaño. El equipo de compilación no descarga modelos.

```powershell
.\packaging\windows\Build-Release.ps1 -Mode Check -ModelsDir 'D:\ModelosMRS'
```

`Check` verifica las entradas y no genera EXE. `Build` necesita un informe de regresión del código exacto, sin defectos críticos abiertos; genera la aplicación y un inventario SHA256 de todo el candidato. La plantilla `release-evidence.template.json` **no supera** esos controles.

`Installer` recibe una distribución previamente instalada y probada, su inventario completo y su evidencia de instalación sin Python, sin Internet, actualización, desinstalación y regresión instalada. No recompila el EXE después de probarlo: empaqueta exactamente los archivos verificados. La carpeta de distribución de `Build` debe ser nueva. La versión procede del código, no de una etiqueta manual.

## Persistencia y actualización

- Datos: `%LOCALAPPDATA%\MRS_Speech_Analytics\data`; logs y reportes en el mismo perfil. Cuentas existentes: `%LOCALAPPDATA%\MRS_Speech_Analytics\acceso_r58`, sin cambio de formato, contraseña ni clave de confianza.
- Las instalaciones desde código conservan sus rutas originales. Al ejecutar un paquete congelado se copian datos, logs, reportes y preferencias de una instalación heredada junto al EXE. Si el origen está en otra carpeta, `MRS_LEGACY_DIR` debe apuntar a esa instalación antes del primer arranque. Nunca se borra el origen ni se sustituyen archivos de destino existentes. No se ejecuta el Python antiguo para recuperar preferencias de duración.
- El guardado de preferencias es atómico y conserva claves desconocidas de versiones anteriores. Una configuración corrupta no se sobrescribe silenciosamente.
- El instalador no copia perfiles, cuentas, checkpoints ni reportes desde el equipo de compilación. Los modelos se instalan en el perfil únicamente si la carpeta de ese modelo no existía al iniciar Setup. No mezcla ni sobrescribe archivos de un modelo existente. Una carpeta incompleta debe corregirse expresamente; no se oculta mediante descargas.
- El desinstalador no contiene borrados recursivos de datos operativos. Los modelos tienen `uninsneveruninstall`; las cuentas y archivos operativos no pertenecen al programa instalado. El comportamiento real aún debe probarse con el candidato en Windows 11.
- La huella del motor congelado se incluye como recurso de compilación. No se calcula una huella vacía por ausencia de fuentes `.py`; actualizar código invalida dictámenes antiguos, conservando las transcripciones compatibles. La política personalizada de duración también participa en la vigencia del dictamen.

## Verificación nativa pendiente

Windows CI comprueba las pruebas sintéticas y el parser PowerShell; no contiene datos de clientes ni modelos reales. No reemplaza Windows 11 físico. Las versiones de runtime están fijadas y las ruedas Windows deben verificarse por CI; cualquier cambio requiere repetir la regresión.

Antes de autorizar el instalador hay que ejecutar el mismo candidato con red deshabilitada y sin Python en PATH, instalar en perfil limpio, actualizar sobre un perfil con cuentas/permisos/preferencias/reglas/modelos/proyectos, interrumpir y recuperar un lote, generar sus Excel/dashboard/etiquetas y desinstalar. Comparar hashes de todos los datos operativos antes/después. La compilación no declara esas pruebas como superadas por inspeccionar esta receta.

## Herramientas administrativas empaquetadas

Las 12 herramientas existentes se ejecutan dentro del EXE, con autenticación y permiso de revisiones antes de importar y ejecutar su entrada. Los accesos están en `Herramientas_administrativas`; conservan las opciones de los lanzadores anteriores y no invocan Python del sistema. El paquete no incorpora scripts operativos de la máquina de compilación ni perfiles de usuario.

`Build-Candidate.ps1` prepara exclusivamente el candidato solicitado para validación física, con regresión completa del código exacto y límites declarados. `Build-Release.ps1` conserva sus controles de producción. La comprobación con perfil sintético y Python fuera de PATH no sustituye una instalación física limpia sin Python ni una actualización desde un instalador histórico real.
