# Qwen en transcripciones reales de dos checkpoints privados

Sobre el núcleo de `44defeb`, después de los controles de `cf99b94`. Los dos gzip se leyeron completos con verificación CRC. Se cotejaron las huellas del texto original y normalizado y del texto preparado por r75 contra PARTICIONES.json. No se identificó ninguno de los ocho casos reservados. Una variante de transcripción puede tener otra huella. Se mantienen intactas las expectativas originales y el comparativo.

| Lote | Entradas | Pendientes sin texto | Con texto | Caben completas | Exceden contexto | Grupos de desarrollo que caben | Inferencias ejecutadas |
|---|---:|---:|---:|---:|---:|---:|---:|
| P1 | 107 | 11 | 96 | 6 | 90 | 4 | 4 |
| P2 | 437 | 37 | 400 | 351 | 49 | 215 | 4 |
| Total | 544 | 48 | 496 | 357 | 139 | 219 | 8 |

La comprobación de capacidad usa el tokenizador local de Qwen y el cálculo de local_language.py para la conversación completa, con esquema, intervalos y segmentos, margen de 256 tokens y 2048 de salida en una ventana de 8192. No se recortaron diálogos. No había campo nota_gestion con contenido en las relaciones.

Se agruparon los dos archivos juntos mediante split_groups con el nombre de archivo como identificador auxiliar. Se obtuvieron 496 grupos en este conjunto. Se seleccionó una conversación por cuartil de longitud entre los grupos de desarrollo que cabían en cada lote. La selección no usa resultados previos. El primer lote tiene una cobertura especialmente baja. No se acredita independencia de otros históricos ni representatividad.

El piloto mide si el núcleo acepta la evidencia y produce una interpretación. No mide exactitud contra revisión humana. No se volvieron a procesar audios ni se ejecutó la referencia r74. Se usó ConversationCore sin evaluación normativa ni escritura de caché persistente. Las referencias de Excel y las calificaciones previas no forman parte de la solicitud al modelo.

## Reproducción

Desde esta carpeta, con el entorno Linux y los pesos de [la primera evaluación](INFERENCIA_QWEN.md), ejecutar `python piloto_real.py DIRECTORIO_MODELO LOTE_107.json.gz LOTE_437.json.gz`. El directorio debe contener q.gguf y LICENSE con las huellas fijadas. El [ejecutor](piloto_real.py) imprime [métricas por caso](PILOTO_REAL.jsonl) sin transcripciones, nombres ni predicciones libres. Los tiempos corresponden a cada llamada al núcleo, incluida la carga inicial de pesos en la primera. El pico RSS acumulado incluye la preparación de los datos.

## Resultado de las ocho inferencias

Qwen2.5-0.5B-Instruct Q4_K_M no produjo ninguna interpretación admisible. El núcleo rechazó cinco generaciones incompletas (P1-3, P1-4, P2-1, P2-2 y P2-3), dos referencias a segmentos inexistentes (P1-1 y P2-4) y un participante con identificador duplicado (P1-2). No se puede calcular acierto de estatus, calidad ni falsos aprobados a partir de estos rechazos técnicos.

Una carga de pesos, mediana de 135.755 s por llamada y pico RSS de 1166536 KiB en Linux con dos hilos. No se recomienda esta configuración para producción ni extenderla al lote sin resolver la generación incompleta y la vinculación de evidencia. Se conserva r74.
