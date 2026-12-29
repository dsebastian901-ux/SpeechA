# Matriz REVISAR — criterio confirmado por Danny 2026-12-28

«REVISAR solo por duda de audio tras tercera escucha.» Si la duda es
del audio, el programa hace tercera escucha focalizada automática del
fragmento (pipeline existente `context_audio_recovery`, ventanas
≤45 s, reutiliza checkpoint/transcripción, registra costo por
etapa); si resuelve, dictamina normal y no queda REVISAR; si la duda
sigue, queda REVISAR con causa, fragmento/tiempos, qué se entendió
en cada pasada y qué debe decidir la persona (hoja
`REVISION_PENDIENTE`). Lo no-audio queda `NO_VERIFICABLE` en la
cobertura parcial (hoja `NO_VERIFICABLES`), sin penalizar al gestor,
sin `SIN_RELACION_EXCEL` como clasificación y sin MAL DICTAMINADO
sin dictaminación original. PEN003 y demás controles intactos;
ninguna duda de audio sin resolver se convierte en aprobación.

## Duda de audio — tercera escucha; si persiste, REVISAR

| Causa | Tratamiento |
|---|---|
| `UNCERTAIN_DISCLOSURE`, `CONTEXT_AUDIO_PRIVACY_RISK`, `DISCLOSURE_CONFIRMATION` | Privacidad/atribución: tercera escucha; sin atribución independiente sigue REVISAR (PEN003 no se desactiva). |
| `HOME_WARNING_UNATTRIBUTED`, `CONTEXT_AUDIO_HOME_WARNING`, `WARNING_CONFIRMATION` | Emisor/frase de advertencia a domicilio; atribuida al receptor se resuelve. |
| `CONVENIO_OUTCOME_CONFLICT`, `PAYMENT_OUTCOME_NOT_CONFIRMED` | Aceptación final del titular en el fragmento. |
| `STATUS_INVALID` | Hecho de conversación que sostiene el estatus (la etiqueta sola ya se corregía sin REVISAR). |
| `NEGOTIATION_INVALID_OR_UNCERTAIN` (importe/fecha/aceptación) | Duda de audio; ver mixto abajo. |
| `CONTEXT_AUDIO_THIRD_REQUIRED` | Tercera escucha pendiente de ejecutar: REVISAR etiquetado `PENDIENTE_DE_EJECUTAR`. |
| `CONTEXT_AUDIO_THIRD_INSUFFICIENT` / `THIRD_FAILED` | Ejecutada sin evidencia utilizable o con fallo técnico: REVISAR con evidencia. |
| `CONTEXT_AUDIO_UNVERIFIED`, `CONTEXT_AUDIO_REQUIRED_INVALID` | Relectura sin validar; no confirma cumplimiento por sí sola. |
| `CONTEXT_AUDIO_CONTRADICTION`, `PRIMARY_CONTRADICTION` | Hechos contradictorios entre escuchas; nunca por mayoría. |
| `UNIDENTIFIED_CONTACT`, `CONTACT_CONTRADICTION`, `FAMILY_CONFIRMATION`, `RECADO_CONFIRMATION`, `MESSAGE_*`, `CALLBACK_*` | Interlocutor/recado en el audio. |
| `ARCO_INCOMPLETE`, `ARCO_HOLDER_REQUEST_PENDING` | Guion ARCO dicho o no en la llamada. |
| `CARD_REFERENCE` | Dígitos oídos contra Excel; la tercera escucha puede resolver los dígitos. |
| `RECEIPT_UNCERTAIN`, `LIQUIDATION_UNATTRIBUTED`, `RECOVERED_AMOUNT_UNVERIFIED`, `FINANCIAL_CONFIRMATION`, `PAYMENT_DESTINATION`, `THIRD_PARTY_PAYMENT_GUIDANCE` | Hechos financieros/de seguridad en el audio. |
| `OFFENSIVE_LANGUAGE`, `CONTEXT_AUDIO_RISK`, `ADDITIONAL_AUDIO_EVIDENCE`, `DISMISSIVE_CONDUCT`, `UNCERTAIN_CONFRONTATION`, `HOSTILE_RECIPIENT`, `ASSET_COERCION_REVIEW`, `MISTREATMENT_REPORT` | Trato: expresión, emisor y contexto (queja previa sola sigue REVISAR, criterio r65). |
| `WAIT_WITHOUT_RESUMPTION`, `CALL_END`, `SHORT_MANAGEMENT_INCOMPLETE`, `NO_COLLECTION_ATTEMPT`, `BRADESCARD_CCC_POLICY` | Espera, cierre, gestión e intento de negociación en el audio. |

## No-audio — NO_VERIFICABLE, sin REVISAR ni penalización

| Causa | Tratamiento |
|---|---|
| `SIN_RELACION_EXCEL` | El audio no está en el Excel: calidad por el audio, cobertura parcial, `relacion_excel` no verificable; sin MAL DICTAMINADO. |
| `STATUS_NOT_CONFIRMED` | Estatus del Excel sin coincidencia externa. |
| `ACCOUNT_SOURCE` | Datos de cuenta/nombre de salida inconsistentes. |
| `OUTPUT_NAME_MISSING` | Falta nombre final: `APROBADO_SIN_ETIQUETAR` si la calidad aprueba. |
| `INVALID_DURATION` | Duración del archivo ilegible/fuera de rango (técnico, no del gestor). |
| `QUALITY_EVIDENCE_MISSING` | Sin evaluación no se aprueba por puntaje: clasificación `NO_VERIFICABLE`, no REVISAR. |
| `NEGOTIATION_INVALID_OR_UNCERTAIN` solo dato externo | Importe, fecha y aceptación confirmados en audio y único motivo pendiente un dato del Excel (corte/vencimiento/saldo): no verificable. Si falta confirmar algo del audio, sigue REVISAR. |

## Confirmados — no son dudas

Hechos confirmados (`CRITICAL`: divulgación PEN003 confirmada,
penalizaciones invalidantes, fecha grave confirmada) y rechazos
definitivos conservan su clasificación; las alertas de audio
pendientes se conservan visibles como `PENDING_ALERT`.

La disminución real de REVISAR solo se acredita comparando
antes/después sobre el mismo checkpoint en la Windows de Danny con
adjudicación humana; este cambio no promete REVISAR ≤5% ni cero
falsas aprobaciones.
