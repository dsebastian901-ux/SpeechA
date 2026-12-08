# Resultado operativo y límites r71

La aceptación integral **no está superada**. Se conserva el oráculo inicial, incluso donde resulta más concluyente que la evidencia acústica disponible. Ninguna discrepancia se cambia de expectativa para contabilizarla como éxito.

| Resultado | r70 | r71 |
|---|---:|---:|
| REVISAR | 20 | 11 |
| FALLA_GRAVE | 2 | 7 |
| APROBADO | 0 | 3 |
| APROBADO_ETIQUETA_CORREGIDA | 0 | 1 |

Nueve REVISAR se resuelven conforme a la expectativa independiente: cuatro aprobaciones de 100 puntos (C03, C09, C15, C20) y cinco fallas graves (C02, C04, C05, C10, C14). Las dos fallas graves anteriores (C01, C22) se conservan. C01 y C10 mantienen CONVENIO, FALLA_GRAVE y NEGOCIACION_INVALIDA; no se alteran puntos para expresar ese incumplimiento.

Coinciden 20/22 clasificaciones de calidad, 14/22 estatus y 21/22 tipos de interlocutor. Esas cifras son concordancias sobre este lote y una revisión textual independiente; **no son una tasa general de precisión ni validación humana**. Las siete fallas graves esperadas tienen su control crítico presente. C04 se reconoce como tercero, pero la especificidad de familiar y el estatus esperado siguen discrepando.

## Comparación individual

Los nombres de audio y las transcripciones están únicamente en la entrega privada local. La relación anónima se fija por SHA256 de toda la transcripción original, no por número de fila.

| Caso | Calidad esperada | r70 | r71 | Gestión esperada | Gestión r71 |
|---|---|---|---|---|---|
| C01 | FALLA_GRAVE | FALLA_GRAVE | FALLA_GRAVE | CONVENIO | CONVENIO |
| C02 | FALLA_GRAVE | REVISAR | FALLA_GRAVE | NO DEFINE FECHA DE PAGO | NO DEFINE FECHA DE PAGO |
| C03 | APROBADO | REVISAR | APROBADO | CONVENIO | CONVENIO |
| C04 | FALLA_GRAVE | REVISAR | FALLA_GRAVE | CONVENIO | SIN DETERMINAR |
| C05 | FALLA_GRAVE | REVISAR | FALLA_GRAVE | NO DEFINE FECHA DE PAGO | NO DEFINE FECHA DE PAGO |
| C06 | REVISAR | REVISAR | REVISAR | NO DEFINE FECHA DE PAGO | SIN DETERMINAR |
| C07 | NO_APROBADO | REVISAR | REVISAR | NO DEFINE FECHA DE PAGO | SIN DETERMINAR |
| C08 | REVISAR | REVISAR | REVISAR | ACLARACIÓN | NO DEFINE FECHA DE PAGO |
| C09 | APROBADO | REVISAR | APROBADO_ETIQUETA_CORREGIDA | NO DEFINE FECHA DE PAGO | NO DEFINE FECHA DE PAGO |
| C10 | FALLA_GRAVE | REVISAR | FALLA_GRAVE | CONVENIO | CONVENIO |
| C11 | REVISAR | REVISAR | REVISAR | CONVENIO | NO DEFINE FECHA DE PAGO |
| C12 | REVISAR | REVISAR | REVISAR | NO DEFINE FECHA DE PAGO | NO DEFINE FECHA DE PAGO |
| C13 | REVISAR | REVISAR | REVISAR | ACLARACIÓN | SIN DETERMINAR |
| C14 | FALLA_GRAVE | REVISAR | FALLA_GRAVE | MENSAJE CON FAMILIAR | MENSAJE CON FAMILIAR |
| C15 | APROBADO | REVISAR | APROBADO | CONVENIO | CONVENIO |
| C16 | APROBADO | REVISAR | REVISAR | CONVENIO | CONVENIO |
| C17 | REVISAR | REVISAR | REVISAR | CONVENIO | SIN DETERMINAR |
| C18 | REVISAR | REVISAR | REVISAR | NO DEFINE FECHA DE PAGO | SIN DETERMINAR |
| C19 | REVISAR | REVISAR | REVISAR | NO DEFINE FECHA DE PAGO | NO DEFINE FECHA DE PAGO |
| C20 | APROBADO | REVISAR | APROBADO | MENSAJE CON FAMILIAR | MENSAJE CON FAMILIAR |
| C21 | REVISAR | REVISAR | REVISAR | CONVENIO | CONVENIO |
| C22 | FALLA_GRAVE | FALLA_GRAVE | FALLA_GRAVE | CONVENIO | CONVENIO |

## Las once revisiones restantes

No todas se resuelven con otra escucha. Las denuncias de atención previa continúan en REVISAR por el criterio ratificado; los estatus en discrepancia no se consideran corregidos solo por coincidir la calidad.

- **C06**: Audio original para atribuir cierre y cotejar referencia; distinguir pago histórico de gestión actual. También resta corrección de interpretación temporal/estatus, no solo ASR.
- **C07**: Audio original del cierre y diálogo anterior para atribuir al gestor la confrontación. La expectativa inicial NO_APROBADO no queda demostrada; no se modifica para ocultar la discrepancia.
- **C08**: Queja de atención previa mantiene REVISAR por política. Estatus ACLARACIÓN frente a NO DEFINE requiere corregir la distinción operativa; más audio no elimina por sí solo esta limitación.
- **C11**: Audio de la última corrección de fecha y referencia completa. El motor aún no reconoce el compromiso esperado; confirmar aceptación e importes sin completar dígitos con Excel.
- **C12**: Queja de atención previa suficientemente explícita: REVISAR legítimo por criterio vigente, pendiente de atención supervisora; no se solventa repitiendo Whisper.
- **C13**: Capturas y comprobante/ticket bancario de reestructura, además del audio de la transferencia. Persisten errores de alcance temporal y estatus de aclaración.
- **C16**: Audio de 144.86–304.74 s, especialmente 224.75–304.74 s: segmento ASR impreciso no demuestra silencio ni retoma. La aprobación textual esperada no se fuerza.
- **C17**: Audio original de pregunta y respuesta final de importe; turno decisivo no incluido en las lecturas guardadas. Corroborar cifra corta contra recapitulación sin elegir por mayoría.
- **C18**: Audio de importe y fecha final y entrega/confirmación del contacto. Existe además limitación del detector de contacto y del resultado de gestión.
- **C19**: Audio de presión sobre pertenencias y validación de trato; no hay compromiso inequívoco. Aclarar tiempos de espera con audio, no con huecos ASR.
- **C21**: Queja de atención previa mantiene REVISAR; revisar por separado dígitos de referencia y banco/destino. Audio y validación de atención requeridos.

## Recursos que faltan y alcance probado

- No se encontró `checkpoint_reanalizado(5).json`. La entrada disponible es el checkpoint original de las 22 conversaciones, SHA256 `340518f15e48423b2f56f8b6e904a7ad38bc0bb5acbb93c7d4f8afc021bd2cb5`.
- Faltan los 22 audios originales en este entorno. Se preservan las 281 relecturas y sus registros sin volver a decodificar. Un registro sin integridad acústica validable no se usa para aprobar favorablemente; una regla ya acreditada por su propia evidencia primaria se recalcula y no hereda un bloqueo genérico antiguo.
- C07: el oráculo inicial anticipó NO_APROBADO, pero no basta para atribuir al gestor el cierre ambiguo. Se mantiene la discrepancia y se requiere escuchar el original; no se inventa una falta confirmada.
- C16: el oráculo anticipó aprobación por el contenido de la gestión. Las marcas ASR de la espera no acreditan retoma ni silencio, por lo que el motor conserva la duda y no se fuerza aprobación.
- C13 necesita documentos del banco/capturas/ticket para validar la reestructura; una transcripción no los sustituye.
- La atribución contextual no certifica voces. Los límites de segmentos no son tiempos exactos por palabra, silencios ni prueba de identidad acústica. Los ámbitos de transferencia no certifican cuántos gestores humanos participaron.
- Las discrepancias C04/C06/C07/C08/C11/C13/C17/C18 siguen abiertas: hay problemas de alcance temporal, pago familiar, aclaración y estatus, además de evidencia acústica/documental insuficiente en algunos casos. No se afirma que todas desaparezcan aportando audio; deben contrastarse con los requisitos operativos y la evidencia independiente.
- Se verificó además la ruta BatchService sobre dos grabaciones históricas diferentes con audio y transcripciones genuinas guardadas: reutilización, copia íntegra, checkpoint y reportes. No son parte del lote de 22 ni validan sus voces. No hubo nuevas inferencias.
- Windows CI valida selección del intérprete y propagación de salida en CMD mediante ocho fixtures de arranque con importaciones aisladas; no acredita instalación real de paquetes, GUI física, rendimiento de CPU en Windows ni escucha humana. No se realizó una prueba física en la computadora de la usuaria.
- No se generó EXE. No se modificó MRS Academy. La revisión permanece identificada como validación, sin declararse producción.
