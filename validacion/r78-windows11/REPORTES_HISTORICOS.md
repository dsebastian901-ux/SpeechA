# Reportes históricos r78

La pestaña Reportes de la aplicación conserva «Proyecto actual» e incorpora
«Histórico de llamadas». No es otro motor ni una redictaminación.

1. Abra Reportes → Importar histórico de lotes. Seleccione varios
   `batch_checkpoint*.json` / `checkpoint_reanalizado*.json`.
2. La carga y las exportaciones se ejecutan en segundo plano; puede cancelarlas.
   Las tablas muestran 200 filas por página. Los indicadores y exportaciones
   usan la selección completa, no solo la página visible.
3. Filtre gestor, supervisor, mora y fechas de llamada (dd/mm/aaaa).
4. Edite los grupos de supervisores con el JSON visible. Lucía y Daniela están
   juntas por defecto; Isabel y Jovany están separadas. Los nombres ambiguos
   no se fusionan por una inicial o por semejanza.
5. Consulte General, Supervisores, Gestores, Dictaminación, Histórico, REVISAR
   y Fuentes. Las gráficas en pantalla muestran hasta seis personas; filtre
   para ver una persona concreta. El historial conserva todas las evaluaciones.
6. Exporte a una carpeta **privada**, fuera de GitHub. Se generan Excel, PowerPoint,
   Word por gestor, PDF de una página por gestor, candidatos para revisión humana
   y manifiesto SHA-256. No hay cargas a servicios externos.

Se distingue la fecha de llamada de la fecha de evaluación. La hora del archivo
copiado no determina el orden. Empates contradictorios o fechas faltantes hacen
ambigua la cronología y excluyen esa llamada del promedio concluyente.
Una copia idéntica de un checkpoint no agrega llamadas ni evaluaciones nuevas.
Una identidad insuficiente conserva registros separados con advertencia.

REVISAR y errores técnicos quedan fuera del promedio concluyente. La rúbrica se
conserva: una falla grave no convierte artificialmente sus puntos en cero.
Aprobaciones con falla crítica guardada se señalan como contradicciones y no
cuentan como aprobaciones concluyentes; no se altera su dictamen original.
Etiquetas corregidas se muestran por separado. Cambios entre versiones no se
presentan como mejoras verificadas sin adjudicación humana.

Los candidatos de aprendizaje llevan `ground_truth: null`, `training_eligible:
false` y `UNKNOWN_NOT_INDEPENDENT`. No se entrena con etiquetas automáticas.
El motivo oficial CCC, su evidencia y versión se exportan desde la evaluación
guardada; no se aplica la política nueva retroactivamente a archivos anteriores.

Dependencias de exportación: openpyxl, Pillow, python-docx y python-pptx 1.0.2.
Se incluyen en las referencias del empaquetado Windows; nada se instala al abrir
un reporte. La ausencia de una dependencia genera error y una carpeta marcada
INCOMPLETO, sin presentar una entrega parcial como validada.

No se localizaron los análisis originales por supervisor/gestor de noviembre y
diciembre de 2026. Se necesitan esos Word/PowerPoint/Excel para contrastar su
formato; los reportes nuevos no se anuncian como reproducciones de documentos
que no estuvieron disponibles.

## Diagnóstico del piloto ya ejecutado

Conserve `r78/resultado.json`, `RESUMEN.json` y los audios originales. Para examinar
las condiciones fallidas sin repetir la inferencia:

```text
python diagnosticar.py RUTA\r78\resultado.json --model-id SHA256_DEL_ESPECIALISTA --output RUTA_PRIVADA\diagnostico.json
```

Use el `model_id` registrado en el resultado, no un nombre inventado. La utilidad
registra cada comprobación fallida y detecta si la normalización monetaria
existente explica una diferencia de SHA. No acredita retroactivamente una
inferencia nueva ni cambia las siete llamadas a APROBADO. Una nueva ejecución
usa recibos de las sesiones ONNX reales por llamada, además de la vinculación
exacta entre texto original y texto efectivo.

Las pruebas de interfaz realizadas en Cloud/Linux con datos sintéticos no son
aceptación física de Windows 11 ni prueba semántica sobre los 20 audios reales.
El instalador definitivo sigue sujeto a la aceptación operativa y nativa.

La comprobación de sistema requiere Windows **cliente** (`product_type=1`) y
build >= 22000. Windows Server, incluido Server 2025, no se registra como Windows
11 aunque su número de compilación sea mayor. Las pruebas de CI en Server son
contratos técnicos y de interfaz; no sustituyen la aceptación física solicitada.
