# MRS Speech Analytics r70 — validación pendiente de cierre operativo

Rama `codex/r70-correccion-integral`, basada en `fix/r69-consenso-contextual` (`43cb043`).

Esta revisión incorpora cambios productivos de consenso por regla, reconstrucción de importe/fecha, cronología de negociación, finalización coherente y arranque local. **No está certificada como reparación integral:** faltan los audios originales del lote de 22 y `checkpoint_reanalizado(4).json`.

El checkpoint original de 22 llamadas sí está disponible y se ha reutilizado sin ejecutar Whisper. El comparativo anónimo y las limitaciones están en [validacion/r70-correccion-integral](validacion/r70-correccion-integral/README.md). Los checkpoints y Excel de clientes se conservan fuera de Git.

## Actualización única desde PowerShell

Cierra el programa. En la carpeta del repositorio ejecuta cada línea por separado:

```powershell
git status --short
git fetch origin
git switch codex/r70-correccion-integral
git pull --ff-only origin codex/r70-correccion-integral
.\INICIAR_PROGRAMA.bat
```

Si `git status --short` muestra cambios propios, consérvalos antes de cambiar de rama. No uses `reset --hard`. El inicio utiliza el entorno local existente; no instala paquetes ni descarga modelos. No hace falta fusionar 224 commits con `entrega/revision-08` para usar esta rama.

No se compiló EXE. Se conserva Small como modelo primario y Medium local para recuperación, CPU/INT8. No se modifican los permisos, cuentas ni ponderaciones para obtener aprobaciones.
