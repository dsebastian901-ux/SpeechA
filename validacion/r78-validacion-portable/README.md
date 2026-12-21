# Validación portable r78

Un solo inicio: doble clic en `INICIAR_VALIDACION_R78.cmd`. No es instalador
y no modifica la instalación actual; trabaja en su carpeta.

1. Indica audios, carpeta o ZIP (prioriza los 23 históricos con exceso de
   REVISAR si están disponibles; piloto único de 23, no 20+23).
2. Excel opcional y modalidad A (con Excel), B (sin Excel), C (manual) o
   ABC sobre el mismo conjunto.
3. Genera `evidencia_r78/EVIDENCIA_VALIDACION_R78.json` anonimizada con
   dependencias, modelos detectados, tiempos y recursos. Si se interrumpe,
   reejecutar reanuda desde `checkpoint_validacion.json`.
4. Comparte solo la evidencia anonimizada; nunca audios, notas ni datos de
   clientes.

Autoprueba sin modelos: `py -3 validar_r78.py --autoprueba`.
Objetivo 62.5 audios/hora (500 en 8 h) no se declara alcanzado sin medición
real en Windows 11 Ultra 7/32 GB.
