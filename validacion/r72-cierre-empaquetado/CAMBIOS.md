# r72: cambios funcionales y límites

Rama `codex/r72-cierre-empaquetado`, base r71 `f1d5561`. No se encontró una r72 anterior en las referencias disponibles. r70 y r71 se conservan intactas.

| Causa demostrada | Corrección productiva | Regresión |
|---|---|---|
| ARCO de desconocimiento exigido a titular ordinario | `arco_applicability.apply_arco_scope`: separa desconocimiento, solicitud propia de derechos y cancelación de tarjeta; conserva obligaciones de desconocimiento | `test_r72_arco_listening` |
| Ciclo de escucha ya resuelto bloquea por sí mismo | `context_evidence_policy.obsolete_listening_lifecycle`: solo cierra dependencias específicas acreditadas por fuente independiente, sin contradicción ni riesgo | `test_r72_arco_listening` |
| Registro íntegro con tercera pendiente tratado como terminado | `pending_third_recovery`, `context_audio_recovery.complete_pending_thirds`, WhisperService, BatchService y reanálisis: agrega solo la lectura faltante; conserva las dos previas y cuenta solo nuevas ejecuciones | `test_r72_third_resume`: entradas productivas lote y reanálisis; fracaso, contradicción y vinculación de cuenta/audio |
| Pago histórico absorbía una nueva intención vigente sin fecha | `payment_lifecycle.active_paid_followup`: la decisión posterior vigente sustituye el seguimiento exclusivo | `test_followup_calibration`, `test_r72_arco_listening` |
| Importe aceptado propio sustituido por oferta anterior rechazada | `own_payment_terms`, `current_payment_amounts`, `negotiation_resolution`: importe literal del mismo cierre atribuido; sin completar con Excel | `test_r72_arco_listening` |
| Una parcialidad incompleta se tomaba como sustitución de todo el plan | `earlier_unconfirmed_installments`: conserva distinción entre componente y cierre completo | `test_dialogue_status`, `test_product_pipeline_negotiation` |
| Teléfono completo repetido quedaba mezclado con dictado parcial/monto | `payment_reference_validation.callback_numbers`: contexto telefónico y repetición completa, sin sumar ecos | `test_r72_arco_listening` |
| Recado aplicado al titular | `AnalyticsService`: limita ese flujo al contacto tercero; conserva controles de contacto y pagos | Regresión de identificación, recados y pipeline |
| Cambio de mayúsculas en nombre invalidaba la misma grabación | Validación casefold del nombre; exige SHA de audio, cuenta y texto íntegros; otro nombre/datos/bytes sigue inválido | `test_r72_arco_listening` |
| Riesgo de perder datos al cambiar carpeta instalada | `runtime_paths`: perfil persistente, migración atómica sin sobrescribir, recibo de migración y exclusión de modelos existentes | `test_r72_installed_runtime` |
| Preferencias/reglas heredadas sobrescritas o ejecutadas | `SettingsService`: guardado atómico y claves desconocidas; migración de constantes por AST sin ejecutar código antiguo | `test_r72_installed_runtime` |
| Huella vacía en aplicación congelada y política de duración invisible | `batch_runtime_state`: manifiesto del código empacado y política de duración en vigencia del dictamen | `test_r72_packaging`, `test_batch_runtime_refresh` |
| SHA de audio cargaba grabación completa en RAM | `local_io.file_sha256`: bloques de 1 MiB | `test_r72_installed_runtime`; medición de 16 MiB |
| Distribución podía incluir perfiles o mezclar modelos | `packaging/windows`: lista explícita de archivos de modelos, inventario íntegro, perfil separado y modelo existente preservado | `test_r72_packaging` |

No se modificaron las 33 llamadas existentes a `add_penalty`, ni los 43 archivos protegidos de GUI, autenticación, seguridad y entrada principal. Se conserva el mínimo de 80, las fallas graves y las reglas de fechas. Una tercera lectura no elimina por mayoría una contradicción explícita. Las expectativas históricas de calidad no se cambiaron para hacer pasar las pruebas.

El único ajuste a una prueba existente de versión es la constante de revisión publicada. Las pruebas nuevas usan datos sintéticos; los datos reales permanecen fuera de GitHub.
