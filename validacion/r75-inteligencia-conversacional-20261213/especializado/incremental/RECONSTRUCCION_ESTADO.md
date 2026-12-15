# Reconstrucción autorizada desde c130fcaa

**Estado: corpus y supervisión provisional reconstruidos; entrenamiento neuronal bloqueado por la política efectiva del proxy.** No hay pesos especializados nuevos ni una mejora semántica acreditada. Este documento no sustituye la evidencia histórica de RESOLUCION.md.

## Fuente y particiones reales

Se utilizó exclusivamente el archivo privado MRS_Corpus_Historico_Privado.zip aportado por la usuaria. Se leyeron miembros de datos explícitos; no se ejecutó el programa incluido en el ZIP. Se verificaron integridad del ZIP, procedencia por fuente/fila, huellas de texto y recuentos. No se usaron estatus de gestores, calificaciones automáticas ni confirmaciones históricas no adjudicadas como verdad de entrenamiento.

El archivo contiene 32 fuentes distintas, 9,292 filas históricas y 7,402 grupos; 6,350 grupos tienen texto. La agrupación existente de MRS conserva identificadores y variantes cercanas antes de particionar. Se reconstruyeron **2,149 conversaciones de desarrollo, 737 de validación y 657 de reserva**. Quedaron 2,802 en exclusión histórica conservadora y cinco relacionadas. El registro privado conserva todos los vínculos de procedencia.

Para cada conversación se marca `historical_inspection=UNKNOWN` e `independent_of_previous_r75=false`. La separación actual impide usar los mismos grupos en ajuste y contraste de esta reconstrucción, pero **no demuestra independencia de las inspecciones de versiones anteriores**. No se presenta ninguna de estas muestras como inédita.

## Supervisión contextual preparada

Los extractores locales existentes produjeron 2,877 fragmentos provisionales en 1,414 conversaciones completas. Un complemento de privacidad y desconocimiento añadió 598, para un total de **3,475 fragmentos únicos en 1,541 conversaciones reales**. La distribución figura en RECONSTRUCCION_COMPROBADA.json.

Cada anotación conserva huella de la conversación, cita exacta, posiciones, campos semánticos y método. Su origen es `RULE_ASSISTED_TEXT`, con `human_verified=false`. Se mantienen separadas de referencias de evaluación y confirmaciones humanas. Son supervisión débil basada en texto, no una auditoría ni evidencia de aprendizaje neuronal. Las contradicciones entre extractores en un mismo fragmento se omiten. El ajuste preparado utiliza el contexto completo y el peso experimental 0.5 previamente existente; no cambia puntos ni reglas operativas.

La cobertura real continúa siendo desigual: estas anotaciones no incluyen ejemplos nuevos de RECADO_RECHAZADO y son escasas para ciertos tipos de negociación. No se cuentan las semillas sintéticas heredadas como conversaciones reales ni se generaron semillas nuevas para sustituirlas.

## Control r74 realmente ejecutado

Se fijaron las entradas y referencias textuales asistidas antes de las predicciones de cada ronda. Las referencias no proceden de estatus históricos ni de resultados del motor. No tienen adjudicación humana ni comprobación acústica. Cada ronda incluye 24 conversaciones completas de particiones distintas de desarrollo. La selección fue dirigida por temas y limitada a textos cortos/medianos; no estima precisión poblacional.

| Medición | Ronda 1, validación | Ronda 2, reserva |
|---|---:|---:|
| Rol principal coincidente | 17/24 | 16/24 |
| Intención coincidente | 9/21 | 9/21 |
| Convenios reconocidos | 0/3 | 0/4 |
| Compromisos falsos | 0/18 | 0/17 |
| Alertas de privacidad: VP/FP/FN | No instrumentado | 4/1/0 |

La ausencia de compromisos falsos **no es una mejora**: r74 omitió todos los positivos de referencia. La privacidad se evalúa como detección de alertas frente a lecturas provisionales, no como confirmación de PEN003. En la segunda ronda hubo 17 negativos correctos y dos casos sin referencia de privacidad. Los campos indeterminados quedan fuera del denominador. No se conocen falsos aprobados generales ni REVISAR innecesarios porque no hay adjudicación de calidad completa por llamada.

La primera corrida tardó 27.36 s mientras la anotación utilizaba CPU en paralelo; la segunda, 6.81 s. No compararlas como una aceleración. Sus picos fueron 55.1 y 54.6 MiB. No se procesó audio nuevo, no se validó Whisper ni se acreditó la capacidad de 500 audios en ocho horas.

## MiniLM y bloqueo efectivo

Se verificó en los metadatos públicos de Hugging Face el repositorio `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, revisión `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`, con licencia Apache 2.0. Se conservó la ficha pública y el config descargado coincide con la huella del manifiesto MRS. No se cambió la identidad esperada del codificador.

Las peticiones de tokenizer.json y onnx/model_quint8_avx2.onnx reciben HTTP 302 hacia **us.aws.cdn.hf.co**. La conexión al destino termina con **CONNECT tunnel failed, response 403**. Se comprobó la política viva del proxy, no solo la configuración declarada: aún omite ese dominio. El borrador vinculado ya tiene siete dominios; eso no prueba aplicación a la instancia activa. No se intentó eludir el proxy.

No se descargaron los pesos completos, no se ejecutó entrenamiento y no se generaron pesos aleatorios como reemplazo. **La reconstrucción neuronal y su comparación contra r74 quedan sin ejecutar**, no validadas por los resultados de software o de r74.

## Código y respaldos conservados

- reconstruir_corpus.py reconstruye las particiones y la procedencia con historial de inspección desconocido.
- anotar_reconstruccion.py y reforzar_reconstruccion.py producen la supervisión débil separada.
- reconstruccion_entrenar.py reutiliza Head, Relation, algoritmos y exportadores existentes. Conserva optimizador y RNG, distingue explícitamente la identidad reconstruida y exige un respaldo síncrono después de cada entrenamiento exitoso antes de permitir la siguiente etapa. **Esta ruta no se ha ejecutado con MiniLM todavía.**
- respaldo_privado.py verifica inventario, tamaños y SHA-256; restaurar_reconstruccion.py está preparado para comprobar inferencias reales y estados incrementales cuando existan los pesos. La comprobación de estados/modelos entrenados sigue pendiente.
- evaluar_reconstruccion.py ejecuta inferencia local real, mantiene las referencias selladas y declara el carácter exploratorio de los contrastes históricos.

Se conservaron los avances de memoria financiera y privacidad de c130fcaa. La puerta de identidad original de Relation sigue siendo estricta por defecto; un backbone reconstruido requiere un manifiesto explícito con identidad diferente. No se cambiaron las reglas operativas: los 139 archivos del manifiesto normativo r74 mantienen sus huellas.

Se ejecutaron 46 pruebas de contrato/memoria/privacidad/métricas, con siete subpruebas adicionales, todas correctas. Las cuatro nuevas comprueban la prohibición de escribir el corpus dentro de Git, la procedencia no humana de una fuente, la detección de manipulación/restauración de un ZIP y la exclusión del manifiesto anterior al volver a respaldar una copia restaurada. Sus archivos ficticios no se usan para entrenar ni como evidencia de inteligencia. También se ejecutó la admisión real completa de los 3,475 fragmentos, con verificación de citas, esquema y separación de particiones. Estas comprobaciones no ejecutan ni validan entrenamiento neuronal.

Se generaron respaldos privados de fuentes, corpus particionado, anotaciones, código, configuraciones y dependencias Linux x64/Python 3.12. El respaldo de fuentes anotadas tiene 803 archivos y verificación de ZIP y huellas. **No contiene pesos reconstruidos.** Se restauraron fuentes y dependencias en un entorno Python separado, sin Internet, en el mismo host. No se acredita restauración de entrenamiento ni compatibilidad Windows mediante esa comprobación.

Una verificación posterior restauró 809 archivos del respaldo actualizado en otra carpeta y volvió a admitir las 1,541 conversaciones/3,475 anotaciones desde esa copia, usando el entorno Python aislado. La primera prueba de generar un nuevo respaldo desde una exportación detectó dependencias de Git/ruta original y un manifiesto duplicado. Se corrigieron ambos problemas y se repitió el ciclo real: la copia sin .git produjo un ZIP nuevo de 809 archivos con inventario y hashes verificados. La escritura ahora valida el archivo temporal antes de publicar el ZIP final. Esto acredita restauración y continuidad del respaldo de fuentes, no de modelos aún no entrenados.

Los datos, referencias con citas, vectores, paquetes de dependencias y ZIP privados permanecen fuera del repositorio. Git solo recibe código y agregados anonimizados. No se generó instalador ni se envió contenido del corpus a Hugging Face.
