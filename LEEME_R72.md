# MRS Speech Analytics r72 — cierre y preparación de empaquetado

Base: r71 `f1d5561`, rama independiente `codex/r72-cierre-empaquetado`.

Estado: validación en curso, **no listo para producción**. No se genera EXE mientras existan bloqueos críticos o falte la validación nativa exigida.

Cambios: alcance de ARCO por interlocutor y solicitud; cierre de dependencias de escucha ya acreditadas por evidencia primaria, conservando contradicciones y riesgos; dictado completo de contacto separado de cifras incompletas; recado no aplicado a titular; persistencia de configuración y datos al instalar; huella del motor congelado y de reglas de duración; SHA256 de audio por bloques de memoria.

Las reglas, ponderaciones, fallas graves, acceso local y permisos se conservan. No hay cambio de diseño ni incorporación de MRS Academy o Auditoría de gestiones.

La configuración de compilación está en [packaging/windows](packaging/windows/README.md). Los resultados finales y limitaciones se registrarán en `validacion/r72-cierre-empaquetado/` después de la regresión y de los lotes disponibles. No se publicarán datos privados en GitHub.
