# r75 · Comparación local de tres modelos cuantizados

**Recomendación operativa: conservar r74 y evaluar una arquitectura híbrida.** Ningún candidato justifica automatizar dictámenes. Qwen 3B tuvo el mejor resultado conjunto, 3 de 12, y perdió esa ventaja en la reserva. Más memoria permite ampliar contexto, pero no resuelve las contradicciones entre clase y evidencia. Esta evaluación descarta estas configuraciones para decisión autónoma. No demuestra que todo modelo generativo local sea inviable.

## Resultados observados

Misma muestra de doce transcripciones privadas, ocho de validación y cuatro de reserva. Son hipótesis textuales fijadas antes de inferir. Se midió una tarea acotada de clasificación y localización de evidencia. No se midió la calidad final de las llamadas. Los fallos se cuentan como desaciertos.

| Instruct Q4_K_M | Clase V | Clase R | Clase total | Posición correcta | Clase y posición V | Clase y posición R | Falsos compromisos entre 10 negativos |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Qwen2.5 1.5B](q15-4096.jsonl) | 2/8 | 1/4 | 3/12 | 2/12 | 0/8 | 0/4 | 7 |
| [Qwen2.5 3B](q3-16384.jsonl) | 3/8 | 1/4 | 4/12 | 5/12 | 3/8 | 0/4 | 2 |
| [SmolLM2 1.7B](smol-4096.jsonl) | 1/8 | 0/4 | 1/12 | 1/12 | 0/8 | 0/4 | 1 |

La precisión positiva de FIRME fue 2/9 para Qwen 1.5B, 2/4 para Qwen 3B y 0/1 para SmolLM2. Solo había dos positivos. Un falso compromiso es una clasificación experimental errónea. Ninguno se trasladó a una aprobación. Hubo dos salidas inválidas de Qwen 1.5B y dos de SmolLM2. Qwen 3B produjo doce referencias válidas en estructura, pero solo cinco señalaron posiciones de referencia.

- V1 separa una intención tentativa de una obligación firme. Qwen 3B señaló la línea esperada y la interpretó como rechazo. Qwen 1.5B la convirtió en compromiso.
- V6 contiene rechazo de una oferta tras expresar interés en otra modalidad. Ambos Qwen señalaron el mismo segmento. Solo 3B reconoció el rechazo.
- En R1 los dos Qwen detectaron el compromiso, pero señalaron líneas ajenas a la aceptación. En R2 ambos trataron una fecha indefinida como compromiso. En R3 ninguno reconoció el seguimiento de un pago anterior.
- SmolLM2, alternativa de acceso abierto, confundió ambos compromisos con recados. El bajo número de falsos compromisos no lo hace seguro.

## Tiempo y memoria en Linux

Dos CPU lógicas de cuota y límite de memoria de 8 GiB. Un modelo por proceso. Se excluyen de los tiempos por llamada la lectura de checkpoints, verificación de archivos y carga del modelo. Los tiempos corresponden a conversaciones breves y no estiman el rendimiento de una jornada.

| Modelo | Contexto | Carga s | Mediana s | Media s | Máximo s | Pico RSS MiB | Tokens generados en 12 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Qwen 1.5B | 4096 | 4.11 | 10.44 | 11.62 | 18.36 | 1459 | 47 |
| Qwen 3B | 16384 | 3.95 | 21.52 | 23.41 | 36.28 | 2884 | 44 |
| SmolLM2 | 4096 | 1.19 | 16.96 | 19.43 | 31.29 | 2071 | 43 |

Para 500 audios en ocho horas el presupuesto secuencial medio es 57.6 s por audio para todo el proceso. Falta medir el flujo conjunto con ASR, cumplimiento y exportación en Windows. No se sumaron tiempos de corridas separadas.

### Perfiles de equipo

En la misma llamada V1 se comprobó el efecto de reservar más contexto en dos procesos adicionales. Los dos modelos conservaron su respuesta errónea. Diferencias de tiempo de una sola llamada no demuestran una mejora.

| Modelo | 4096 tokens · MiB / s | 16384 tokens · MiB / s |
|---|---:|---:|
| Qwen 1.5B | 1456 / 14.99 | [1797 / 13.64](q15-16384.jsonl) |
| Qwen 3B | [2446 / 28.04](q3-4096.jsonl) | 2881 / 28.63 |

- **8 GB**. Para experimentos, un trabajador y 4096 tokens con entrada compacta. Abstenerse ante exceso de contexto o reasignar a una ventana suficiente sin recortar. Evitar concurrencia con ASR hasta medir la memoria conjunta. No desplegar 1.5B como clasificador.
- **32 GB**. Perfil lógico de 16384 tokens probado en el mismo entorno limitado a 8 GiB. La capacidad adicional puede destinarse a otros componentes. Para esta tarea 8192 ya cubre todos los textos medidos con el tokenizador Qwen 1.5B. No se validó una máquina de 32 GB ni concurrencia. Qwen 3B requiere licencia adicional para uso comercial.

## Efecto de compactar

[Tokenización de las 496 conversaciones](cobertura.jsonl) con Qwen 1.5B, sin generar respuestas en el lote completo. Se pasó de 2 440 090 a 522 058 tokens de entrada estimados, una reducción de 78.6 %. La mediana bajó de 3586 a 683.5. El formato compacto preserva el texto y sustituye la generación de citas por una posición verificable. También reduce el alcance a una categoría y una evidencia. No equivale a extraer toda la cronología, los actores y los términos financieros.

| Ventana | Formato completo | Compacto |
|---|---:|---:|
| 4096 | 2/496 | 495/496 |
| 8192 | 357/496 | 496/496 |
| 16384 | 489/496 | 496/496 |

## Arquitectura propuesta para la siguiente validación

1. Conservar transcripción, tiempos y revisiones originales. Generar una sola vez un índice de segmentos con posiciones verificables.
2. Evaluar un clasificador discriminativo multilingüe o de inferencia textual sobre afirmaciones concretas, con ejemplos anotados por personas. Contrastar oferta y aceptación, pago previo y promesa nueva, contradicciones posteriores y cambio de interlocutor. Medir abstención y errores por clase sobre grupos inéditos.
3. Reconstruir evidencia desde el original y verificar actor, secuencia, importe, fecha y negación antes de consumir hechos. Mantener la política MRS y la revisión humana ante conflicto. Reservar la generación local para asistencia en casos ambiguos y solo si muestra beneficio adicional en una prueba ciega.
4. Comparar el flujo híbrido con r74 en equipos reales, incluyendo falsos aprobados, cobertura, duración y memoria del lote. La arquitectura propuesta aún no está validada. No se añadieron excepciones por llamada ni se modificó producción.

[Protocolo y reproducción](METODO.md) · [Referencias fijadas](protocolo.json) · [Resultados agregados](resumen.json) · [Modelos y huellas](modelos.json)
