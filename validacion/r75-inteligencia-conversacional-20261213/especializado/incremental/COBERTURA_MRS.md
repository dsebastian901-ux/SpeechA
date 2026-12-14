# r75 · Cobertura y memoria de acontecimientos

**Candidatura experimental cobertura, sin promoción.** Se conserva el mismo MiniLM INT8, la misma proyección secuencial y el mismo estimador incremental de siete campos. La selección experimental volvió a v3 después de la validación independiente. El ajuste se puede probar explícitamente. No cambia la calificación, la administración ni la configuración de producción.

## Qué se incorporó

[Comparativa de los 160 criterios](comparativa.csv) · [Ejes de contraste](ejes.csv) · [Catálogo y versiones](criterios.json)

| Situación documental | Antes | Después |
|---|---:|---:|
| Criterios con alguna referencia semántica | 47 | 127 |
| Sin ejemplo directo | 80 | 0 |
| Controles externos separados | 33 | 33 |
| Hechos sintéticos incorporados, acumulados | 154 | 422 |
| Hechos humanos incorporados | 0 | 0 |

Cada una de las 127 filas de contrastes.txt tiene un contexto, una respuesta que ejemplifica el fenómeno, una alternativa y una ambigüedad. Positivo y negativo se refieren a la presencia de un fenómeno, sin implicar que la gestión sea correcta. Los campos se verifican contra el contrato y las citas contra sus posiciones. El eje de revisión remite al alcance y versión de la matriz. Se conservaron 127 respuestas ambiguas sin etiqueta y fuera del ajuste. Las referencias son de autoría sintética, pendientes de validación operativa independiente.

La auditoría de pares distingue 102 criterios con etiquetas distintas y 25 cuyo contraste solo está en el texto o los términos. Por ejemplo, el criterio 65 conserva el compromiso tanto dentro como fuera de plazo. La fecha queda disponible para la evaluación normativa separada. En 119 se conserva el carácter condicionado sin convertirlo en veredicto. En 75 se ejemplifica el procedimiento de desconocimiento y en 134 una petición del propio titular. En 76 y 148 se conserva la atribución temporal. La transcripción no verifica un cuelgue, un silencio o un buzón real. Los casos con información incompleta se señalan en el mapa. Ningún criterio se declara aprendido por recuento de ejemplos.

## Ajuste, retención y restauración

1. Se añadieron 254 hechos nuevos, con peso 0,15 por hecho. [Primera comparación](conservacion.json) muestra pérdida de un campo de condición en una respuesta breve.
2. Se incorporaron 14 contrastes inéditos de reconocimiento de canal, consentimiento, condición y revocación. [Segunda comparación](retencion_mrs.json) muestra una pérdida de temporalidad en otro reconocimiento breve.
3. Se consolidaron las matrices acumuladas desde v3 sin volver a pasar los ejemplos por el entrenamiento. Se eligió experimentalmente reducir el peso de los dos incrementos a 25 % y 6 % respectivamente, conservando el peso original de v3. [Estado](consolidado.json) y [retención](retencion_final.json). Los 154 ejemplos de v3 conservan los siete campos y las sondas de desarrollo mantienen 18/20 acciones. Los dos controles locales de distancia continúan en 0/2. Son mediciones del clasificador por fragmento sin memoria. En los 268 hechos añadidos se aciertan 211 acciones y 113 conjuntos completos de campos dentro del entrenamiento.
4. Tras superar el control histórico se seleccionó la candidatura para evaluación. La prueba independiente descubrió un nuevo falso compromiso. Se restauró v3 y se comprobó la [traza](seleccion_mrs.json). Las referencias de prueba siguen fuera del estimador. Las comparaciones futuras desde el ajuste incluyen las referencias nuevas en el control de retención.

## Generalización y límites

[Resultados por caso](generalizacion.json) · [23 expresiones](sondas_mrs.jsonl) · [12 diálogos](distancia.jsonl)

Las 23 sondas sintéticas se separaron antes del ajuste y los 12 diálogos antes de ejecutar la memoria. Se verifican huellas y exclusión de textos completos. También se excluyen respuestas literales repetidas en las 23 sondas. No son auditorías independientes de personas. Se preservaron las 14 conversaciones reales reservadas. El lote histórico de desarrollo se usó únicamente para tiempo y memoria.

| Prueba | Resultado |
|---|---:|
| Acciones nuevas con v3 | 11/23 |
| Acciones nuevas con cobertura | 12/23 |
| Estado, importes y fechas exactos con memoria y roles estimados | 3/12 |
| Mismo conjunto con roles aportados por la prueba | 4/12 |

Se recuperaron desconocimiento y queja. La pregunta sobre banca móvil pasó de MEDIO a COMPROMISO en la salida bruta. La memoria descarta preguntas como aceptaciones. La estimación de funciones, la atribución de pagos y la confusión entre aceptar y retirar siguen siendo insuficientes. El aumento neto de un acierto no acredita mejora general. Ninguna de estas salidas puede decidir una calificación.

## Funcionamiento de la memoria

inferir.py añade memory al resultado local. memoria.py conserva eventos con índice, actor, emisor, estado, vínculos y cita literal. Los planes enlazan propuestas, contrapropuestas y componentes con referencias a sus posiciones. Los importes y las fechas se extraen como menciones literales sin completar cantidades ni calcular vencimientos. La continuidad depende del orden, el interlocutor y el asunto. No hay caducidad por número de turnos. Los cambios de interlocutor suspenden el plan. Las condiciones se conservan al retomar una oferta. Las retractaciones y los pagos incompatibles quedan registrados. Las citas pueden reconstruirse con índices Unicode sobre el texto de entrada.

La función timeline admite opcionalmente una lista alineada de pares de rol e identificador de voz. Sin ellos solo se estima el rol, sin distinguir dos personas del mismo tipo. La memoria no prueba diarización. Se conservan varios términos sin imputar automáticamente cada monto a una fecha. Las contradicciones pueden corresponder a pagos distintos. Se requiere revisar las citas. auditar_memoria.py permite reproducir la memoria con exportaciones del revisor existente, verifica huellas, citas, campos y estados y conserva la predicción original. No ingresa las hipótesis al entrenamiento.

En pruebas con eventos suministrados se comprobaron vínculos tras 200 intervenciones, dos pausas, revocación, condición, contradicción, cambio de emisor y pago previo. Se ejecutaron 24 pruebas unitarias y de integración incluidas las de retención y actualización temporal con revisor ficticio. Estas pruebas aíslan el mecanismo de enlace del reconocimiento de texto.

[Coste aislado](coste.json) en CPU Linux, 20 conversaciones y 1 608 fragmentos sin caché de vectores. Media de 0,606 s, mediana de 0,574 s y pico de 546,5 MiB. La reconstrucción sola promedió 1,14 ms por llamada con diez repeticiones sobre eventos ya calculados. La medición simultánea con otra evaluación fue de 1,203 s por llamada y se conserva aparte en rendimiento_memoria.json. No se garantiza igualdad de velocidad entre equipos o sesiones. El tiempo no incluye ASR.

## Uso local

Descomprimir el paquete en un directorio protegido. Desde la raíz con Python 3.12, NumPy, onnxruntime 1.32.0 y tokenizers, poner entrada.txt en esa raíz y usar una salida nueva. El ajuste y las pruebas de entrenamiento requieren además torch 2.6.0 CPU y onnx 1.19.1.

```bash
umask 077
B="$PWD"
S="$B/privado/modelos"
cd validacion/r75-inteligencia-conversacional-20261213/especializado/incremental
python inferir.py "$B" "$S/cobertura" "$B/entrada.txt" "$B/salida.json"
python verificar_cobertura.py
python medir_mrs.py "$B" "$S/v3" "$S/cobertura"
MRS_TEST_ROOT="$B" MRS_V3="$S/v3" python -m unittest test_memoria test_incremental test_continuo
```

Para usar la selección restaurada, indicar "$S" en lugar de "$S/cobertura". La reproducción de auditoría requiere el registro privado de desarrollo y el JSON exportado con el identificador de grupo correcto. Usar auditar_memoria.py con raíz, carpeta privada, archivo de revisión, clave y salida nueva, en ese orden.

La ruta de reproducción del ajuste utiliza actualizar.py con --previous apuntando a v3 y --seed mrs, seguido de --previous apuntando al primer incremento y --seed refuerzo. consolidar.py recibe secuencia.onnx, v3, primer incremento, segundo incremento y destino nuevo. Los estados se entregan ya calculados. No usar estos comandos para duplicar ejemplos en futuras auditorías. El contrato incluye la huella del código de entrenamiento, por lo que los manifiestos de pasos intermedios pueden cambiar al reproducirlos con el exportador consolidado.
