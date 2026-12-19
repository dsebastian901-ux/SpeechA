# Paquete operativo de validación aislada Windows 11 — PR #7, r78

Entrada entregable: **INICIAR_VALIDACION.cmd**. Instrucciones para la operadora:
[LEEME.md](LEEME.md). Estado y alcance de pruebas:
[VALIDACION_PREPARACION.json](VALIDACION_PREPARACION.json).

El ZIP se construye con `crear_paquete.py --output /ruta/fuera/del/repositorio/paquete.zip`.
Incluye dos copias de `app` extraídas de Git: r77 `0eef59c` y r78 `46f1c27`.
No incluye pesos, preferencias privadas, grabaciones, Python ni dependencias
instaladas; requiere un Python compatible existente. No es un instalador.

`validar.py` lanza cada versión en un proceso distinto con perfil, temporales,
caché y checkpoints propios. Verifica el paquete, copia 20 entradas sin sus
JSON/checkpoints previos y congela las preferencias para ambos motores. Los
modelos son referencias locales de solo lectura, no instalaciones/importaciones.
El preflight usa los validadores existentes de CT2/ONNX y sondas técnicas reales.
Una ausencia o incompatibilidad bloquea el lote; no hay opción de simulación.

La instrumentación delega a las funciones originales. La comprobación de
especialista exige llamadas satisfactorias de embeddings y una sesión ONNX
Runtime real, modelo correcto y fuente vinculada. Se registra aparte el consumo
de propuestas y cambios de score/calidad. El comparativo usa ASR fresco en cada
versión y marca divergencias de transcripción: no atribuye todo cambio al modelo.
Los tiempos inclusivos y la exportación del lote se identifican explícitamente.

Pruebas de preparación: `python -m pytest -q validacion/r78-windows11/test_validar.py`.
Incluyen contratos, bloqueo ante modelos ausentes, registro explícito de nueva
línea base, rutas inválidas y preservación del historial de política, con
archivos/resultados sintéticos identificados. **No validan modelos entrenados, 20 audios reales ni Windows 11.**
La política Bradescard autorizada por la usuaria amplía el producto de forma
condicional; su regresión completa y revisión exacta se documentan en el informe
de política. La evidencia previa de `bdf035a` permanece como antecedente.
La prueba física y la adjudicación se realizan después con los archivos locales.

Los resultados privados quedan exclusivamente bajo `EJECUCIONES/`, excluido de
Git junto con `config.local.json`. No se envían datos a servicios externos.
No cambian reglas, ponderaciones, modelos o controles. El PR sigue borrador,
sin fusión automática y sin instalador definitivo.

Actualización: [línea base nueva, referencias históricas y aprobación](BASELINE_OPERATIVO.md) y [política CCC por fecha](POLITICA_BRADESCARD.md).
