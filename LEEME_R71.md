# MRS Speech Analytics r71 — validación operativa

Rama independiente `codex/r71-validacion-operativa`, desde r70 `8ed7504`.

Validación completada sobre las transcripciones disponibles: 20→11 REVISAR, cuatro aprobaciones justificadas y siete fallas graves. Regresión: 3712 pruebas aprobadas, cero fallos; ocho pruebas CMD ejercidas por CI Windows aparte de Linux. Persisten discrepancias de calidad y estatus contra las expectativas independientes. **No se declara reparación integral completada ni disponibilidad para producción.** No se compiló EXE.

La explicación, resultados finales y limitaciones se registran en [validacion/r71-validacion-operativa](validacion/r71-validacion-operativa/README.md). No se publican transcripciones, audios, checkpoints ni Excel de clientes. La matriz anónima conserva el resultado inicialmente esperado aunque no coincida con el motor.

## Actualización única

Cierra el programa. En PowerShell, dentro de SpeechA, ejecuta cada línea por separado:

```powershell
git status --short
git fetch origin
git switch codex/r71-validacion-operativa
git pull --ff-only origin codex/r71-validacion-operativa
.\INICIAR_PROGRAMA.bat
```

Si hay cambios propios, consérvalos antes de cambiar de rama; no uses `reset --hard`. El arranque reutiliza Python y modelos locales. Se conserva Small primario y Medium de recuperación, CPU/INT8. No se añade MRS Academy.
