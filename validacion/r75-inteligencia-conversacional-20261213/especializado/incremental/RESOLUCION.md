# r75 · Resolución experimental de la gestión

Descomprimir el paquete en una ruta corta. Con Python y las dependencias de requirements.txt y requirements-hybrid.txt activas, arrastrar un checkpoint privado a Auditar.cmd en Windows. Ver CORPUS_REAL.md en la carpeta incremental para las opciones de audio con Whisper local y JSONL. Conservar las salidas en almacenamiento privado. El programa muestra la propuesta en Auditoria.html y resultados_mrs.jsonl. El campo mrs conserva el control original. No se promueven decisiones ni se cambia PEN003.

## Qué cambió

La memoria conserva la oferta pendiente, separa cambios de interlocutor y enlaza respuestas con sus antecedentes. Registra condiciones, alternativas, rectificaciones y términos complementarios. La resolución distingue la intención de cada fragmento, el propósito principal y el cierre. Contrasta la evidencia con r74 y deja visibles los impedimentos para confirmar un convenio. Una fecha aislada no basta para aceptar. Los vínculos son hipótesis inspeccionables.

Se examinaron 2,149 conversaciones de desarrollo para seleccionar 45 con 54 anotaciones adicionales por lectura contextual asistida, provisionales y sin verificación humana. El desglose figura en integridad_resolucion.json. Se ajustó una vez la salida especializada con la proyección congelada, sin etiquetas de gestores o calificaciones automáticas. El estado incremental contiene 265 ejemplos, incluidos 154 sintéticos heredados sin generar otros. Se conserva el modelo padre para privacidad. El candidato INT8 tiene tres operaciones cuantizadas y SHA-256 73d8e0815100771116390577a3fe1459669d487e341123fae65055f709a341ef.

## Comparación pareada

Cada celda indica aciertos de r74, r75 anterior (e6afc84) y candidato de esa ronda, seguidos del denominador. Son cuatro muestras dirigidas distintas de la reserva. Se excluyeron textos vistos y se congelaron entradas, referencias y versiones antes de cada ejecución. Hubo ajustes del código entre rondas. Solo la cuarta evalúa la versión final. Las lecturas de texto del asistente se hicieron sin ver predicciones y carecen de arbitraje humano. Se omiten campos indeterminados y solo se puntúan dictámenes con correspondencia definida en contraste_resolucion.py.

| Ronda | Llamadas | Interlocutor | Intención final | Dictamen |
|---|---:|---:|---:|---:|
| d4f8696 | 39 | 16 / 18 / 18 de 35 | 15 / 10 / 11 de 24 | 9 / 3 / 5 de 16 |
| dd2f9f3 | 20 | 12 / 8 / 15 de 20 | 6 / 5 / 5 de 18 | 3 / 3 / 4 de 14 |
| a3991f8 | 24 | 11 / 14 / 20 de 24 | 4 / 3 / 10 de 16 | 2 / 2 / 8 de 14 |
| Cuarta | 24 | 17 / 12 / 17 de 24 | 9 / 5 / 10 de 18 | 5 / 2 / 7 de 14 |

En la cuarta ronda, el candidato acertó 7 de 7 tentativas y 3 de 4 pagos previos. Perdió los dos recados y la única negativa. Los tres motores omitieron los cuatro convenios y no marcaron compromisos falsos entre 14 negativos. La abstención completa impide acreditar precisión positiva. En 672 acontecimientos hubo cuatro respuestas enlazadas, dos no adyacentes, con distancia máxima de siete posiciones. Las comprobaciones de citas y orden no demuestran atribución correcta.

En dos convenios hubo un importe con dos fechas y en dos faltó un importe en los planes. Solo dos conservaron una señal de aceptación. La memoria exige un par inequívoco y no resuelve de forma fiable calendarios de cuotas o fechas alternativas. Faltan turnos acústicos atribuidos y referencias verificadas por oferta, cuota y aceptación para distinguir errores de transcripción, extracción y enlace. No se debe elegir una fecha por proximidad ni reducir las exigencias de evidencia.

El asistente de privacidad detectó 2 de 11 posibles divulgaciones y generó 0 alertas en 87 negativos entre las cuatro rondas, igual que la versión anterior. Nueve quedaron sin referencia de privacidad. La sensibilidad es insuficiente.

Los 24 textos finales ocuparon 4.39 s y 53.7 MiB de pico en r74, 10.23 s y 547.6 MiB en r75 anterior y 8.86 s y 548.6 MiB en el candidato. Una corrida por motor en Linux. No se acreditan rendimiento acústico, capacidad de 500 audios, notas, falsos aprobados ni mejora integral en producción. Se mantiene el uso asistido.

## Comprobación local

Con el histórico privado H y los archivos de resolución bajo H/resolucion, desde incremental se pueden verificar los resultados guardados sin repetir inferencias.

```sh
python contraste_resolucion.py H report
python evidencia_resolucion.py H
```

Comparar con comparativa_cuarta.json y evidencia_resolucion.json. El primero comprueba huellas, identidad de entradas y control r74, citas y enlaces. El segundo verifica unicidad entre rondas y alineación con privacidad. Las referencias, modelos y trazas privadas se mantienen fuera de Git. Para una nueva evaluación, usar otro directorio, excluir las cuatro muestras y congelar antes de inferir. No reutilizar estas 107 conversaciones como inéditas.

## Continuación desde 96694ad

Se conserva íntegra la evidencia anterior. [CONTINUACION_REAL.md](CONTINUACION_REAL.md) documenta la representación financiera estructurada adicional, el rastreo direccional de privacidad, la admisión de conversaciones completas y la congelación de otra reserva. [CONTINUACION_COMPROBADA.json](CONTINUACION_COMPROBADA.json) registra 42 pruebas focalizadas y 187 operativas correctas, cinco omitidas y los 139 archivos normativos sin cambios. Estas comprobaciones no son evidencia de aprendizaje ni generalización reales. No se localizaron en el repositorio, su historial o sus artefactos accesibles los activos privados requeridos para continuar el entrenamiento; se pidió su enlace exacto. No se sustituyó el modelo ni se generó instalador.

## Reconstrucción autorizada con el corpus aportado

La usuaria autorizó reconstruir los activos y aportó el corpus histórico privado. [RECONSTRUCCION_ESTADO.md](RECONSTRUCCION_ESTADO.md) y [RECONSTRUCCION_COMPROBADA.json](RECONSTRUCCION_COMPROBADA.json) documentan las particiones reconstruidas, 3,475 anotaciones provisionales de 1,541 conversaciones reales, dos controles exploratorios r74 y la restauración de fuentes/dependencias. La identidad de inspecciones anteriores sigue sin acreditarse. Los entrenamientos y la restauración de modelos nuevos permanecen pendientes de que la política efectiva permita descargar MiniLM. No se afirma equivalencia con los pesos originales ni mejora funcional del modelo.


## Continuación r78 — Issue #6, integración productiva

El intérprete secuencial, memoria y privacidad se trasladaron sin cambiar su
lógica al paquete `app/conversation_core/sequential`; las entradas de esta
carpeta son compatibilidad para conservar herramientas y entrenamiento.
`AnalyticsService` ejecuta el especialista local configurado para lote y
reanálisis, conserva la rúbrica del contexto real y registra evidencia y
puerta final. No se entrenaron ni modificaron modelos y las confirmaciones
humanas actualmente validadas no se sustituyen por propuestas aprendidas.
Consultar [integración productiva r78](../../../r78-pipeline/INTEGRACION_PRODUCTIVA.md).
La comparación real continúa bloqueada por archivos; no se afirma precisión
semántica, independencia histórica ni rendimiento 500/8 h. No hay instalador.
