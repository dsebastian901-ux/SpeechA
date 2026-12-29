"""
MRS Speech Analytics Professional
Servicio: Reporte Excel del procesamiento por lotes

Versión con observaciones ejecutivas:
- Fortalezas
- Áreas de oportunidad
- Acción recomendada
- Reglas aplicadas
- Nivel de atención
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, date
from pathlib import Path
from app.services.classification_policy import operational_folder_name

import json
import re
from typing import Any, Dict, Iterable, List

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from app.services.classification_policy import APPROVED_RESULTS,corrected_approval


class BatchReportService:
    """Genera el reporte operativo posterior a Analytics y clasificación."""

    HEADERS = [
        "Archivo original",
        "Nombre final",
        "Gestor",
        "Supervisor",
        "Estatus Excel",
        "Mora",
        "Fecha llamada",
        "Fecha límite",
        "Vencimiento",
        "Score",
        "Resultado IA",
        "Clasificación física",
        "Nivel de atención",
        "MRS detectado",
        "Estatus detectado IA",
        "Estatus correcto pendiente de etiqueta",
        "Motivo etiqueta pendiente",
        "Fecha textual escuchada",
        "Fecha de pago detectada",
        "Evidencia de fecha",
        "Regla fecha",
        "Efecto fecha",
        "Monto confirmado",
        "Compromiso confirmado",
        "Liquidación detectada",
        "Atribución liquidación",
        "Conflicto negociación",
        "Penalizaciones",
        "Fallas críticas",
        "Reglas aplicadas",
        "Fortalezas",
        "Áreas de oportunidad",
        "Acción recomendada",
        "Observaciones IA",
        "Motivo de revisión",
        "Resultado Calidad",
        "Validación Dictamen",
        "Motivo Dictamen",
        "Resultado Final Operativo",
        "Validación Negociación",
        "Motivo Negociación",
        "Validación Monto",
        "Motivo Validación Monto",
        "Monto Detectado",
        "Tipo Monto Detectado",
        "Evidencia Monto",
        "Pago Mínimo Esperado",
        "Saldo Total Esperado",
        "Confrontación",
        "Evidencia Confrontación",
        "Interrupciones",
        "Evidencia Interrupciones",
        "Conciliación",
        "Evidencia Conciliación",
        "Finalización Llamada",
        "Abandono/Silencio",
        "Comprobante WhatsApp",
        "Evidencia Comprobante WhatsApp",
        "Lugares Pago Autorizados",
        "Cantidad Lugares Pago",
        "Cumple Mínimo 2 Lugares",
        "Lugar/Método No Autorizado",
        "Alerta Posible Fraude",
        "Evidencia Posible Fraude",
        "Transferencia Detectada",
        "Cuenta Santander Autorizada",
        "Revisión Datos Transferencia",
        "Duración Segundos",
        "Duración Mínima",
        "Duración Máxima",
        "Validación Duración",
        "Transcripción Completa",
        "Transcripción Depurada",
        "Ruta audio clasificado",
        "Interlocutor detectado",
        "Evidencia estatus",
        "Método detección estatus",
        "Recuperación importe audio",
        "Evidencia recuperación importe",
        "Efecto pago mínimo",
        "Política de plazo",
        "Fecha máxima de negociación",
        "Datos de cuenta",
        "Motivo datos de cuenta",
        "Confirmación financiera",
        "Saldo ASR original",
        "Saldo confirmado por usuario",
        "Parcialidades finales confirmadas",
        "Historial de propuestas de parcialidades",
        "Lectura adicional audio",
        "Alertas lectura ASR",
        "Riesgos lectura adicional",
    ]

    MODE_B_HEADERS = [
        "Archivo original",
        "Score",
        "Resultado IA",
        "Clasificación física",
        "Nivel de atención",
        "MRS detectado",
        "Estatus detectado IA",
        "Fecha textual escuchada",
        "Fecha de pago detectada",
        "Evidencia de fecha",
        "Regla fecha",
        "Efecto fecha",
        "Monto confirmado",
        "Compromiso confirmado",
        "Liquidación detectada",
        "Atribución liquidación",
        "Conflicto negociación",
        "Penalizaciones",
        "Fallas críticas",
        "Reglas aplicadas",
        "Fortalezas",
        "Áreas de oportunidad",
        "Acción recomendada",
        "Observaciones IA",
        "Motivo de revisión",
        "Resultado Calidad",
        "Validación Dictamen",
        "Motivo Dictamen",
        "Resultado Final Operativo",
        "Validación Negociación",
        "Motivo Negociación",
        "Validación Monto",
        "Motivo Validación Monto",
        "Monto Detectado",
        "Tipo Monto Detectado",
        "Evidencia Monto",
        "Pago Mínimo Esperado",
        "Saldo Total Esperado",
        "Confrontación",
        "Evidencia Confrontación",
        "Interrupciones",
        "Evidencia Interrupciones",
        "Conciliación",
        "Evidencia Conciliación",
        "Finalización Llamada",
        "Abandono/Silencio",
        "Comprobante WhatsApp",
        "Evidencia Comprobante WhatsApp",
        "Lugares Pago Autorizados",
        "Cantidad Lugares Pago",
        "Cumple Mínimo 2 Lugares",
        "Lugar/Método No Autorizado",
        "Alerta Posible Fraude",
        "Evidencia Posible Fraude",
        "Transferencia Detectada",
        "Cuenta Santander Autorizada",
        "Revisión Datos Transferencia",
        "Duración Segundos",
        "Duración Mínima",
        "Duración Máxima",
        "Validación Duración",
        "Transcripción Completa",
        "Transcripción Depurada",
        "Ruta audio clasificado",
        "Interlocutor detectado",
        "Evidencia estatus",
        "Método detección estatus",
        "Recuperación importe audio",
        "Evidencia recuperación importe",
        "Efecto pago mínimo",
        "Política de plazo",
        "Fecha máxima de negociación",
        "Datos de cuenta",
        "Motivo datos de cuenta",
    ]

    for _headers in (HEADERS, MODE_B_HEADERS):
        _index = _headers.index('Comprobante WhatsApp')
        _headers[_index:_index] = ['Queja de atención/maltrato', 'Evidencia queja atención/maltrato',
                                 'Validación espera 65 s', 'Mayor intervalo sin retoma (s)',
                                 'Intervalos espera 65 s', 'Evidencia espera',
                                 'Solicitud comprobante/ticket', 'Canal comprobante', 'Evidencia solicitud comprobante']

    MODE_B_HEADERS += HEADERS[-5:]
    # Confirmación financiera también aplica con datos manuales (C), en el
    # mismo orden que Modo A y sin duplicar parcialidades ya presentes.
    _fin = MODE_B_HEADERS.index('Parcialidades finales confirmadas')
    MODE_B_HEADERS[_fin:_fin] = ['Confirmación financiera', 'Saldo ASR original',
                                 'Saldo confirmado por usuario']

    ARCO_HEADERS = [
        "Mención derechos ARCO",
        "Correo ARCO confirmado",
        "INE solicitada",
        "Comprobante de línea solicitado",
        "Procedimiento ARCO completo",
    ]
    LABEL_HEADERS=['Nombre antes de reetiquetar','Estatus de salida','Código de salida','Carpeta de etiqueta corregida']
    HEADERS[2:2] = LABEL_HEADERS
    MODE_B_HEADERS[1:1] = LABEL_HEADERS
    HEADERS += ARCO_HEADERS
    MODE_B_HEADERS += ARCO_HEADERS
    HEADERS += ['Alertas pendientes','Revisión prioritaria pendiente']
    MODE_B_HEADERS += ['Alertas pendientes','Revisión prioritaria pendiente']
    CONTEXT_HEADERS=['Relectura local realizada','Identidad corroborada en relecturas',
                     'Contacto corroborado en relecturas','Alerta de relectura',
                     'Segunda escucha - fragmentos y resultados','Segunda escucha - resultado','Segunda escucha - motivo']
    for _headers in (HEADERS, MODE_B_HEADERS):
        _index = _headers.index('MRS detectado') + 1
        _headers[_index:_index] = CONTEXT_HEADERS
        _index = _headers.index('Ruta audio clasificado') + 1
        _headers[_index:_index] = ['Estado de copia', 'Error de copia', 'Estado de procesamiento','Carpeta operativa']

    for _headers in (HEADERS, MODE_B_HEADERS):
        # Retain the established financial/audio/ARCO tail in both modes.
        _index = _headers.index('MRS detectado')
        _headers[_index:_index] = ['Versión política CCC','Estado política CCC','Estatus CCC detectado',
            'Estatus CCC registrado','Motivos CCC expresados','Motivo CCC registrado','Pregunta motivo CCC',
            'Origen motivo CCC','Coincidencia motivo CCC','Incumplimiento CCC','Revisión CCC','Evidencia CCC']
        _index = _headers.index('MRS detectado')
        _headers[_index:_index] = ['Modalidad auditoría','Tipo auditoría cobertura','Cobertura evaluación %','Criterios no verificables','Causas REVISAR','Quién termina la llamada','Dictaminación autónoma','Especialista local', 'Modelo especialista',
                                  'Validación nota gestor', 'Nota gestor texto', 'Afirmaciones nota',
                                  'Fragmento respaldo nota', 'Resultado afirmaciones nota', 'Evidencia nota gestor',
                                  'Conciliación penalizaciones', 'Estado conciliación',
                                  'Score antes conciliación', 'Score después conciliación',
                                  'Penalizaciones removidas', 'Penalizaciones agregadas',
                                  'Auditoría normativa calidad antes/después',
                                  'Códigos bloqueantes resueltos', 'Códigos bloqueantes agregados',
                                  'Rúbrica reejecutada', 'Ruta normativa parcialidades']

    @staticmethod
    def _yes_no(value) -> str:
        if value is None:
            return ""
        return "SI" if bool(value) else "NO"

    @staticmethod
    def _clean_transcription(value: str) -> str:
        """Mejora legibilidad sin inventar ni cambiar montos/fechas."""
        text = str(value or "").strip()
        if not text:
            return ""
        text = re.sub(r"\s+", " ", text)
        # Normalizaciones seguras de marcas recurrentes del dominio.
        text = re.sub(r"\bM\s*[.\-]?\s*R\s*[.\-]?\s*S\b", "MRS", text, flags=re.I)
        text = re.sub(r"\bBradescar(?:t|d)?\b", "Bradescard", text, flags=re.I)
        text = re.sub(r"\s+([,.;:!?])", r"\1", text)
        text = re.sub(r"([,;:])(?=\S)", r"\1 ", text)
        text = re.sub(r"([.!?])\s+", r"\1\n", text)
        # Evita bloques excesivos: conserva contenido y solo mejora lectura.
        return text.strip()

    @staticmethod
    def _fmt(value):
        if value is None:
            return ""
        if isinstance(value, datetime):
            return value.strftime("%d/%m/%Y")
        if isinstance(value, date):
            return value.strftime("%d/%m/%Y")
        return str(value)

    @staticmethod
    def _unique_text(values: Iterable[Any]) -> List[str]:
        result = []
        for value in values or []:
            text = str(value or "").strip()
            if text and text not in result:
                result.append(text)
        return result

    @classmethod
    def _join_reasons(cls, values: Iterable[Any]) -> str:
        result = []
        for value in values or []:
            if isinstance(value, dict):
                text = str(value.get("reason") or value.get("id") or "").strip()
            else:
                text = str(value or "").strip()
            if text and text not in result:
                result.append(text)
        return " | ".join(result)

    @staticmethod
    def _penalty_codes(penalties) -> List[str]:
        result = []
        for penalty in penalties or []:
            if not isinstance(penalty, dict):
                continue
            code = str(penalty.get("id") or "").strip().upper()
            if code and code not in result:
                result.append(code)
        return result

    @classmethod
    def _rules_applied(cls, metadata: Dict[str, Any]) -> str:
        negotiation = metadata.get("negotiation_validation") or {}
        penalties = metadata.get("penalties") or []
        failures = metadata.get("critical_failures") or []
        manual_rules = metadata.get("manual_rules") or []

        rules = []

        date_rule = str(negotiation.get("date_rule") or "").strip().upper()
        if date_rule:
            rules.append(date_rule)

        rules.extend(cls._penalty_codes(penalties))

        for failure in failures:
            if isinstance(failure, dict):
                code = str(
                    failure.get("id")
                    or failure.get("rule_id")
                    or failure.get("code")
                    or ""
                ).strip().upper()
                if code:
                    rules.append(code)

        if isinstance(manual_rules, dict):
            manual_rules = manual_rules.values()

        for rule in manual_rules or []:
            if isinstance(rule, dict):
                code = str(
                    rule.get("id")
                    or rule.get("rule_id")
                    or rule.get("code")
                    or ""
                ).strip().upper()
            else:
                code = str(rule or "").strip().upper()

            if code and len(code) <= 30:
                rules.append(code)

        return ", ".join(cls._unique_text(rules))

    @classmethod
    def _fortalezas(
        cls,
        classification: Dict[str, Any],
        metadata: Dict[str, Any],
    ) -> str:
        checks = metadata.get("quality_checks") or {}
        negotiation = metadata.get("negotiation_validation") or {}
        status = metadata.get("status_validation") or {}
        penalties = metadata.get("penalties") or []
        failures = metadata.get("critical_failures") or []

        strengths = []

        if checks.get("identifica_mrs") is True:
            strengths.append("Se detectó identificación como MRS.")

        if status and status.get("valid", True):
            strengths.append("El estatus evaluado no presenta inconsistencias detectadas.")

        if negotiation and negotiation.get("valid", True):
            date_rule = str(negotiation.get("date_rule") or "").strip()
            if date_rule:
                strengths.append(f"La validación de negociación cumple la regla {date_rule}.")
            else:
                strengths.append("La negociación no presenta inconsistencias detectadas.")

        if negotiation.get("amount_confirmed") is True:
            strengths.append("Se detectó monto de pago confirmado.")

        if negotiation.get("commitment_confirmed") is True:
            strengths.append("Se detectó compromiso de pago confirmado.")

        if negotiation.get("promise_date"):
            strengths.append(
                f"Se detectó fecha de pago: {negotiation.get('promise_date')}."
            )

        if classification.get("aprobado") and not penalties and not failures:
            strengths.append("Sin penalizaciones ni fallas críticas detectadas.")

        if not strengths and classification.get("aprobado"):
            strengths.append("La llamada cumple el umbral y las reglas activas de clasificación.")

        return " ".join(cls._unique_text(strengths))

    @classmethod
    def _areas_oportunidad(
        cls,
        classification: Dict[str, Any],
        metadata: Dict[str, Any],
    ) -> str:
        checks = metadata.get("quality_checks") or {}
        negotiation = metadata.get("negotiation_validation") or {}
        status = metadata.get("status_validation") or {}
        penalties = metadata.get("penalties") or []
        failures = metadata.get("critical_failures") or []

        areas = []

        if checks.get("identifica_mrs") is False:
            areas.append("No se detectó identificación como MRS.")

        areas.extend(status.get("reasons") or [])
        areas.extend(negotiation.get("reasons") or [])

        for penalty in penalties:
            if isinstance(penalty, dict):
                reason = str(penalty.get("reason") or "").strip()
                if reason:
                    areas.append(reason)

        for failure in failures:
            if isinstance(failure, dict):
                reason = str(failure.get("reason") or "").strip()
                if reason:
                    areas.append(reason)

        if negotiation.get("liquidation_regularization_conflict") is True:
            areas.append(
                "Se detectó contradicción entre liquidación y puesta al corriente/regularización."
            )

        motive = str(classification.get("motivo") or "").strip()
        if motive and not classification.get("aprobado"):
            areas.append(motive)

        areas = cls._unique_text(areas)

        if not areas:
            return "Sin áreas de oportunidad detectadas por las reglas activas."

        return " | ".join(areas)

    @classmethod
    def _accion_recomendada(
        cls,
        classification: Dict[str, Any],
        metadata: Dict[str, Any],
    ) -> str:
        checks = metadata.get("quality_checks") or {}
        negotiation = metadata.get("negotiation_validation") or {}
        status = metadata.get("status_validation") or {}
        failures = metadata.get("critical_failures") or []
        penalties = metadata.get("penalties") or []

        actions = []
        if classification.get('clasificacion') == 'FALLA_MINIMA':
            actions.append('Retroalimentar la falla mínima: confirmar importe pagado, solicitar comprobante, gestionar diferencias y respetar el plazo de promesa según la causa registrada.')

        if checks.get("identifica_mrs") is False:
            actions.append("Reforzar la presentación e identificación clara como MRS al inicio de la llamada.")

        if negotiation.get("liquidation_regularization_conflict") is True:
            actions.append(
                "Unificar la explicación del efecto del pago y evitar presentar el mismo pago como liquidación y regularización."
            )

        if negotiation and not negotiation.get("valid", True):
            reasons_text = " ".join(
                str(x or "").lower()
                for x in negotiation.get("reasons", [])
            )
            if "fecha" in reasons_text:
                actions.append("Confirmar expresamente la fecha definitiva del compromiso de pago.")
            if "monto" in reasons_text:
                actions.append("Confirmar expresamente el monto definitivo acordado.")
            if not actions:
                actions.append("Revisar la negociación contra la regla operativa aplicable antes de aprobar.")

        if status and not status.get("valid", True):
            actions.append("Alinear el estatus registrado en Excel con el tipo de contacto detectado en la llamada.")

        if failures:
            actions.append("Escalar a revisión de calidad por existir una falla crítica.")

        if penalties and not actions:
            actions.append("Retroalimentar al gestor sobre las penalizaciones detectadas y reforzar el script aplicable.")

        if classification.get("aprobado") and not actions:
            actions.append("Mantener el estándar observado y replicar las buenas prácticas en llamadas similares.")

        if not classification.get("aprobado") and not actions:
            actions.append("Realizar revisión manual de la llamada antes de liberar el resultado.")

        return " ".join(cls._unique_text(actions))

    @staticmethod
    def _nivel_atencion(
        classification: Dict[str, Any],
        metadata: Dict[str, Any],
    ) -> str:
        final_result = str(metadata.get("final_result") or "").strip().upper()
        failures = metadata.get("critical_failures") or []
        penalties = metadata.get("penalties") or []

        if final_result in {"INCORRECTA", "FALLA_GRAVE"} or failures:
            return "CRÍTICA"
        if classification.get('requires_alert_review'):
            return 'ALTA'
        if classification.get('clasificacion') == 'FALLA_MINIMA':
            return 'MEDIA'
        if not classification.get("aprobado"):
            return "ALTA"
        if penalties:
            return "MEDIA"
        return "SIN INCIDENCIAS"

    @classmethod
    def _quality_observation(
        cls,
        classification: Dict[str, Any],
        metadata: Dict[str, Any],
    ) -> str:
        strengths = cls._fortalezas(classification, metadata)
        areas = cls._areas_oportunidad(classification, metadata)
        action = cls._accion_recomendada(classification, metadata)

        if classification.get("aprobado"):
            return (
                f"Resultado aprobado. Fortalezas: {strengths} "
                f"Seguimiento: {action}"
            )

        return (
            f"Requiere revisión. Áreas de oportunidad: {areas} "
            f"Acción: {action}"
        )

    @classmethod
    def _row_from_item(cls, item: Dict[str, Any]) -> Dict[str, Any]:
        relation = item.get("relation") or {}
        if item.get('status') in {'pendiente','procesando','cancelado'} and not item.get('classification'):
            return {'Archivo original':item.get('file_name',''), 'Nombre final':relation.get('nombre_final',''),
                'Gestor':relation.get('gestor',''), 'Supervisor':relation.get('supervisor',''),
                'Estatus Excel':relation.get('estatus_grabacion',''), 'Mora':relation.get('asignacion',''),
                'Fecha llamada':relation.get('fecha',''), 'Score':'', 'Resultado IA':'PENDIENTE',
                'Clasificación física':'PENDIENTE', 'Nivel de atención':'NO EVALUADA',
                'Resultado Final Operativo':'PENDIENTE DE PROCESAMIENTO',
                'Acción recomendada':'Continuar el procesamiento del lote; no existe dictamen de calidad.'}
        analytics = item.get("analytics") or {}
        metadata = item.get("analytics_metadata") or analytics.get("metadata") or {}
        classification = item.get("classification") or {}
        checks = metadata.get("quality_checks") or {}
        negotiation = metadata.get("negotiation_validation") or {}
        status = metadata.get("status_validation") or {}
        penalties = metadata.get("penalties") or []
        failures = metadata.get("critical_failures") or []
        treatment = metadata.get("treatment_validation") or {}
        call_end = metadata.get("call_end_validation") or {}
        waiting = metadata.get('wait_validation') or {}
        convenio_payment = metadata.get("convenio_payment_validation") or {}
        card_validation = metadata.get("card_validation") or {}
        duration_validation = metadata.get("duration_validation") or {}
        financial = metadata.get("financial_review_validation") or {}
        reviewed_balance = ((financial.get("human_review_record") or {}).get("balance") or {})

        result_payload = item.get("result") or {}
        transcription = str(
            result_payload.get("texto")
            or item.get("transcription_text")
            or item.get("transcription")
            or ""
        ).strip()

        # v3.5.2: el checkpoint de lotes recuperados guarda la RUTA del JSON,
        # no necesariamente el texto. Leer el JSON individual para que el
        # reporte siempre incluya la transcripción ya existente, sin volver
        # a ejecutar Whisper.
        if not transcription:
            transcription_path = (
                result_payload.get("json_path")
                or result_payload.get("ruta_json")
                or analytics.get("transcription_file")
                or ""
            )
            if transcription_path:
                try:
                    tpath = Path(str(transcription_path))
                    if tpath.exists() and tpath.is_file():
                        payload = json.loads(tpath.read_text(encoding="utf-8-sig"))
                        transcription = str(payload.get("texto") or "").strip()
                        if not transcription:
                            segments = payload.get("segmentos") or []
                            transcription = " ".join(
                                str(seg.get("texto") or "").strip()
                                for seg in segments
                                if isinstance(seg, dict) and str(seg.get("texto") or "").strip()
                            ).strip()
                except Exception:
                    # El reporte no debe fallar completo por un JSON individual.
                    transcription = transcription or ""

        transcription_clean = cls._clean_transcription(transcription)

        penalty_text = []
        for p in penalties:
            if not isinstance(p, dict):
                continue
            pid = p.get("id") or ""
            points = p.get("points")
            reason = p.get("reason") or ""
            label = pid
            if points not in (None, ""):
                try:
                    label += f" (-{abs(int(points))})"
                except (TypeError, ValueError):
                    label += f" (-{points})"
            if reason:
                label += f": {reason}"
            if label:
                penalty_text.append(label)

        result_ia = str(metadata.get("final_result") or "").strip().upper()
        physical = str(classification.get("clasificacion") or "").strip().upper()
        motive = str(classification.get("motivo") or "").strip()

        if item.get("status") == "error" and not item.get('copy_error'):
            result_ia = "ERROR"
            physical = "ERROR"
            motive = str(item.get("message") or "Error durante el procesamiento.")

        compliance_status = str(
            analytics.get("compliance_status")
            or metadata.get("compliance_status")
            or ("CUMPLE" if classification.get("cumple_puntaje") else "NO CUMPLE")
        ).strip().upper()

        # Modalidad y dictaminación original: sin Excel (B) o sin estatus
        # manual capturado (C) no existe original contra el que dictaminar;
        # nunca se fabrica MAL DICTAMINADO por ausencia externa.
        manual = item.get("manual_context") or {}
        coverage = metadata.get("audit_coverage") or {}
        audit_mode = str(coverage.get("mode") or classification.get("audit_mode")
                         or classification.get("modo") or "").strip().upper()
        original_status = str(relation.get("estatus_grabacion")
                              or manual.get("estatus_grabacion") or "").strip()
        if audit_mode in {"SIN_EXCEL", "SIN_EXCEL_MANUAL"} and not original_status:
            dictamen = "NO APLICA — SIN DICTAMINACIÓN ORIGINAL"
            motivo_dictamen = ("Modalidad sin Excel: la dictaminación autónoma "
                               "se reporta por separado; no hay MAL DICTAMINADO.")
        elif status and status.get("valid") is False and status.get("review_required"):
            dictamen = "REVISAR"
            motivo_dictamen = cls._join_reasons(status.get("reasons") or [])
        elif status and status.get("valid") is False:
            dictamen = "MAL DICTAMINADO"
            motivo_dictamen = cls._join_reasons(status.get("reasons") or [])
        elif status and status.get("valid") is True:
            dictamen = "CORRECTO"
            motivo_dictamen = ""
        else:
            dictamen = "NO DETERMINADO"
            motivo_dictamen = ""
        # Conciliación y auditoría normativa legibles (no solo JSON crudo).
        reconciliation = metadata.get("penalty_reconciliation") or {}
        normative_audit = metadata.get("normative_change_audit") or {}
        specialist_status = str((metadata.get("local_learned_runtime") or {}).get("status") or "")
        if reconciliation:
            reconciliation_state = str(reconciliation.get("state") or "REGISTRADA")
        elif specialist_status in {"NOT_CONFIGURED", "SKIPPED_NO_TEXT", ""}:
            reconciliation_state = "ESPECIALISTA_NO_EJECUTADO"
        else:
            reconciliation_state = "SIN_CONCILIACION_REGISTRADA"
        note_validation = metadata.get("management_note_validation") or {}
        note_claims = [c for c in note_validation.get("claims") or [] if isinstance(c, dict)]
        coverage_type = ("SIN_COBERTURA_REGISTRADA" if not coverage else
                         "COMPLETA_EN_SU_MODALIDAD" if not (coverage.get("not_verifiable") or [])
                         else "PARCIAL")

        invalidating_failure = any(
            isinstance(f, dict) and f.get("invalidates") is True
            for f in failures
        )
        confrontation = str(treatment.get("confrontation") or "").strip()
        confrontation_severe = "CONFRONTACION DEL GESTOR" in confrontation.upper()

        # La clasificación física ya incorpora la prioridad operativa v3.6.1.
        final_operational_map = {
            "APROBADO_ETIQUETA_CORREGIDA": "APROBADO CON ETIQUETA CORREGIDA",
            "APROBADO_DURACION_MENOR": "APROBADO - DURACIÓN MENOR",
            "APROBADO": "APROBADO",
            "APROBADOS": "APROBADO",
            "APROBADO_SIN_ETIQUETAR": "APROBADO SIN ETIQUETAR",
            "APROBADO_CON_EXCEPCION": "APROBADO CON EXCEPCIÓN",
            "APROBADO_CON_ALERTA": "APROBADO CON ALERTA",
            "NO_APROBADO": "NO APROBADO - INCUMPLIMIENTO CONFIRMADO",
            "NO_APROBADO_MENOR_80": "NO APROBADO - MENOR A 80%",
            "MAL_DICTAMINADO": "NO APROBADO - MAL DICTAMINADO",
            "NEGOCIACION_INVALIDA": "NO APROBADO - NEGOCIACION INVALIDA",
            "FALLA_GRAVE": "NO APROBADO - FALLA GRAVE",
            "FALLA_MINIMA": "NO APROBADO - FALLA MÍNIMA",
            "SIN_VOZ": "SIN VOZ - SIN GESTIÓN EVALUABLE",
            "REVISAR": "REVISAR MANUALMENTE",
            "ERROR": "ERROR DE PROCESAMIENTO",
            "SIN_RELACION_EXCEL": "CORREGIR RELACIÓN CON EXCEL",
        }
        final_operational = final_operational_map.get(physical, "REVISAR MANUALMENTE")

        output_label = classification.get('output_label_correction') or {}
        from app.services.classification_policy import corrected_label_exportable
        label_applied = corrected_label_exportable(classification)
        output_name = output_label['corrected_name'] if label_applied else relation.get('nombre_final') or ''
        if label_applied:
            # El dictamen de calidad permanece intacto, en particular si <80.
            dictamen = 'CORREGIDO EN COPIA (NO APROBADO)' if physical=='NO_APROBADO_MENOR_80' else 'CORREGIDO EN COPIA'
            motivo_dictamen = output_label['original_status']+' → '+output_label['corrected_status']
        return {
            'Estado de copia':item.get('copy_status') or '',
            'Estatus correcto pendiente de etiqueta':(classification.get('output_label_pending')or{}).get('detected_status','') if classification.get('clasificacion')=='APROBADO_SIN_ETIQUETAR'else'',
            'Motivo etiqueta pendiente':(classification.get('output_label_pending')or{}).get('reason','') if classification.get('clasificacion')=='APROBADO_SIN_ETIQUETAR'else'',
            'Error de copia':item.get('copy_error') or '',
            'Estado de procesamiento':item.get('status') or '',
            "Alertas pendientes":int(classification.get('pending_alert_count')or 0),
            "Revisión prioritaria pendiente":'SÍ'if classification.get('requires_alert_review')else'NO',
            "Nombre antes de reetiquetar": relation.get('nombre_final') or '',
            "Estatus de salida": output_label.get('corrected_status') if label_applied else relation.get('estatus_grabacion') or '',
            "Código de salida": output_label.get('corrected_code') if label_applied else '',
            "Carpeta de etiqueta corregida": ('NO_APROBADOS_MENOR_80' if physical=='NO_APROBADO_MENOR_80' else 'APROBADAS_DURACION_MENOR' if physical=='APROBADO_DURACION_MENOR' else output_label.get('folder')) if label_applied else '',
            "Archivo original": item.get("file_name") or Path(str(item.get("path") or "")).name,
            "Nombre final": output_name,
            "Gestor": relation.get("gestor") or manual.get("gestor") or "",
            "Supervisor": relation.get("supervisor") or manual.get("supervisor") or "",
            "Estatus Excel": relation.get("estatus_grabacion") or manual.get("estatus_grabacion") or "",
            "Mora": relation.get("asignacion") or manual.get("asignacion") or manual.get("mora") or "",
            "Campaña": relation.get("campana") or "",
            "Corte aplicado": negotiation.get("cut_applied") if negotiation.get("cut_applied") is not None else "",
            "Fecha de pago calculada": negotiation.get("calculated_payment_date") or "",
            "Fecha llamada": cls._fmt(relation.get("fecha")),
            "Corte": relation.get("corte") or "",
            "Vencimiento": cls._fmt(relation.get("vencimiento")),
            "Score": item.get("compliance_score") if item.get("compliance_score") is not None else "",
            "Resultado IA": result_ia,
            "Clasificación física": physical,
            "Nivel de atención": cls._nivel_atencion(classification, metadata),
            "MRS detectado": cls._yes_no(checks.get("identifica_mrs")),
            "Relectura local realizada": cls._yes_no((metadata.get('context_audio_validation')or{}).get('present')),
            "Identidad corroborada en relecturas": cls._yes_no((metadata.get('context_audio_validation')or{}).get('holder')),
            "Contacto corroborado en relecturas": cls._yes_no((metadata.get('context_audio_validation')or{}).get('callback')),
            "Alerta de relectura": (metadata.get('context_audio_validation')or{}).get('reason',''),
            "Segunda escucha - fragmentos y resultados": " | ".join(
                str(row.get('purpose','')) + " #" + str(row.get('attempt','')) + " [" +
                str(round(float(row.get('start')or 0),1)) + "-" +
                str(round(float(row.get('end')or 0),1)) + "s]: " +
                (str(row.get('error')or row.get('text')or '')[:220])
                for row in (metadata.get('context_audio_validation')or{}).get('readings',[])),
            "Segunda escucha - resultado": " | ".join(
                str(row.get('purpose','')) + ": " + str(row.get('result','')) +
                " (" + str(row.get('attempts',0)) + " lecturas)"
                for row in (metadata.get('context_audio_validation')or{}).get('outcomes',[])),
            "Segunda escucha - motivo": (metadata.get('context_audio_validation')or{}).get('reason',''),
            "Estatus detectado IA": status.get("detected_status") or "",
            "Fecha de pago detectada": negotiation.get("promise_date") or "",
            "Fecha textual escuchada": negotiation.get("promise_date_text") or "",
            "Evidencia de fecha": negotiation.get("promise_date_evidence") or "",
            "Regla fecha": negotiation.get("date_rule") or "",
            "Efecto fecha": negotiation.get("date_effect") or "",
            "Monto confirmado": cls._yes_no(negotiation.get("amount_confirmed")),
            "Pago anterior detectado": cls._yes_no(negotiation.get("payment_already_made")),
            "Monto pago anterior": negotiation.get("prior_payment_total") if negotiation.get("prior_payment_total") is not None else "",
            "Restante requerido": negotiation.get("remaining_minimum_required") if negotiation.get("remaining_minimum_required") is not None else "",
            "Intento de negociación": cls._yes_no(negotiation.get("negotiation_attempt_detected")),
            "Penalización sin intento": cls._yes_no(negotiation.get("missing_collection_attempt_penalty")),
            "Gestión de visita detectada": cls._yes_no(negotiation.get("visit_management_detected")),
            "Lenguaje prohibido visita/bienes": cls._yes_no(negotiation.get("prohibited_visit_wording")),
            "Compromiso confirmado": cls._yes_no(negotiation.get("commitment_confirmed")),
            "Liquidación detectada": cls._yes_no(negotiation.get("liquidation_detected")),
            "Atribución liquidación": str(negotiation.get("liquidation_attribution") or ""),
            "Conflicto negociación": cls._yes_no(negotiation.get("liquidation_regularization_conflict")),
            "Versión política CCC": (metadata.get('bradescard_policy_validation') or {}).get('policy_version','LEGACY_MRS'),
            "Estado política CCC": (metadata.get('bradescard_policy_validation') or {}).get('state','NOT_CONFIGURED'),
            "Estatus CCC detectado": (metadata.get('bradescard_policy_validation') or {}).get('status_detected',''),
            "Estatus CCC registrado": (metadata.get('bradescard_policy_validation') or {}).get('status_registered',''),
            "Motivos CCC expresados": json.dumps((metadata.get('bradescard_policy_validation') or {}).get('client_reasons',[]),ensure_ascii=False),
            "Motivo CCC registrado": (metadata.get('bradescard_policy_validation') or {}).get('reason_registered'),
            "Pregunta motivo CCC": (metadata.get('bradescard_policy_validation') or {}).get('question_asked'),
            "Origen motivo CCC": (metadata.get('bradescard_policy_validation') or {}).get('reason_origin'),
            "Coincidencia motivo CCC": (metadata.get('bradescard_policy_validation') or {}).get('reason_matches'),
            "Incumplimiento CCC": (metadata.get('bradescard_policy_validation') or {}).get('normative_noncompliance'),
            "Revisión CCC": json.dumps((metadata.get('bradescard_policy_validation') or {}).get('review_reasons',[]),ensure_ascii=False),
            "Evidencia CCC": json.dumps((metadata.get('bradescard_policy_validation') or {}).get('evidence',[]),ensure_ascii=False),
            "Penalizaciones": " | ".join(penalty_text),
            "Modalidad auditoría": coverage.get('mode',''),
            "Tipo auditoría cobertura": coverage_type,
            "Cobertura evaluación %": coverage.get('coverage_pct'),
            "Criterios no verificables": ", ".join(coverage.get('not_verifiable') or []),
            "Causas REVISAR": ", ".join(coverage.get('review_causes') or []),
            "Quién termina la llamada": (coverage.get('hangup') or {}).get('origin','INDETERMINADO'),
            "Dictaminación autónoma": (metadata.get('status_validation') or {}).get('detected_status',''),
            "Especialista local": (metadata.get('local_learned_runtime') or {}).get('status','NOT_CONFIGURED'),
            "Modelo especialista": (metadata.get('local_learned_runtime') or {}).get('model_id',''),
            "Validación nota gestor": note_validation.get('state','NOT_EVALUATED'),
            "Nota gestor texto": note_validation.get('note_text',''),
            "Afirmaciones nota": " | ".join(str(c.get('quote') or '') for c in note_claims),
            "Fragmento respaldo nota": " | ".join(
                (transcription[c['start']:c['end']]
                 if type(c.get('start')) is int and type(c.get('end')) is int
                 and 0 <= c['start'] < c['end'] <= len(transcription) else '')
                + (f" [{c.get('start')}–{c.get('end')}]"
                   if c.get('start') is not None else '') for c in note_claims),
            "Resultado afirmaciones nota": " | ".join(str(c.get('result') or '') for c in note_claims),
            "Evidencia nota gestor": json.dumps(note_validation,ensure_ascii=False),
            "Conciliación penalizaciones": json.dumps(reconciliation,ensure_ascii=False),
            "Estado conciliación": reconciliation_state,
            "Score antes conciliación": reconciliation.get('score_before',''),
            "Score después conciliación": reconciliation.get('score_after',''),
            "Penalizaciones removidas": ", ".join(reconciliation.get('penalty_ids_removed') or []),
            "Penalizaciones agregadas": ", ".join(reconciliation.get('penalty_ids_added') or []),
            "Auditoría normativa calidad antes/después": (
                f"{(normative_audit.get('before') or {}).get('quality','')} → "
                f"{(normative_audit.get('after') or {}).get('quality','')}"
                if normative_audit else "ESPECIALISTA_NO_EJECUTADO"
                if reconciliation_state == "ESPECIALISTA_NO_EJECUTADO" else ""),
            "Códigos bloqueantes resueltos": ", ".join(normative_audit.get('resolved_codes') or []),
            "Códigos bloqueantes agregados": ", ".join(normative_audit.get('added_codes') or []),
            "Rúbrica reejecutada": cls._yes_no(normative_audit.get('rubric_reexecuted'))
                if normative_audit else "",
            "Ruta normativa parcialidades": json.dumps(metadata.get('learned_financial_policy_route') or {},ensure_ascii=False),
            "Fallas críticas": cls._join_reasons(failures),
            "Reglas aplicadas": cls._rules_applied(metadata),
            "Fortalezas": cls._fortalezas(classification, metadata),
            "Áreas de oportunidad": cls._areas_oportunidad(classification, metadata),
            "Acción recomendada": cls._accion_recomendada(classification, metadata),
            "Observaciones IA": cls._quality_observation(classification, metadata),
            "Motivo de revisión": motive if not classification.get("aprobado") else "",
            "Resultado Calidad": compliance_status,
            "Validación Dictamen": dictamen,
            "Motivo Dictamen": motivo_dictamen,
            "Resultado Final Operativo": final_operational,
            "Validación Negociación": (
                "NO APLICA" if negotiation.get("financial_validation_applicable") is False else "VÁLIDA" if negotiation.get("valid") is True
                else "INVÁLIDA" if negotiation.get("hard_invalid") is True
                else "REVISAR" if negotiation.get("valid") is False or negotiation.get("review_required")
                else "NO DETERMINADA"
            ),
            "Motivo Negociación": cls._join_reasons(negotiation.get("reasons") or []),
            "Validación Monto": str(negotiation.get("validacion_monto") or ""),
            "Motivo Validación Monto": str(negotiation.get("motivo_validacion_monto") or ""),
            "Monto Transcrito": negotiation.get("monto_transcrito") if negotiation.get("monto_transcrito") is not None else "",
            "Monto Detectado": negotiation.get("monto_detectado") if negotiation.get("monto_detectado") is not None else "",
            "Multipago Detectado": cls._yes_no(negotiation.get("multipago_detectado")),
            "Montos Multipago": ", ".join(str(x) for x in (negotiation.get("montos_multipago") or [])),
            "Total Multipago": negotiation.get("total_multipago") if negotiation.get("total_multipago") is not None else "",
            "Tarjeta Excel (últimos 4)": str(card_validation.get("expected_card_last4") or ""),
            "Tarjeta Detectada": str(card_validation.get("detected_card_digits") or ""),
            "Validación Tarjeta": str(card_validation.get("result") or ""),
            "Evidencia Tarjeta": str(card_validation.get("evidence") or ""),
            "Motivo Validación Tarjeta": str(card_validation.get("reason") or ""),
            "Normalizado ASR x1000": "SI" if negotiation.get("monto_normalizado_asr") else "NO",
            "Tipo Monto Detectado": str(negotiation.get("tipo_monto_detectado") or ""),
            "Evidencia Monto": str(negotiation.get("evidencia_monto") or ""),
            "Saldo Informado Detectado": negotiation.get("saldo_informado_detectado") if negotiation.get("saldo_informado_detectado") is not None else "",
            "Evidencia Saldo Informado": str(negotiation.get("evidencia_saldo_informado") or ""),
            "Validación Saldo Informado": str(negotiation.get("validacion_saldo_informado") or ""),
            "Motivo Validación Saldo Informado": str(negotiation.get("motivo_validacion_saldo_informado") or ""),
            "Pago Mínimo Esperado": negotiation.get("pago_minimo_esperado") if negotiation.get("pago_minimo_esperado") is not None else "",
            "Saldo Total Esperado": negotiation.get("saldo_total_esperado") if negotiation.get("saldo_total_esperado") is not None else "",
            "Confrontación": confrontation,
            "Evidencia Confrontación": cls._join_reasons(treatment.get("confrontation_evidence") or []),
            "Interrupciones": str(treatment.get("interruptions") or ""),
            "Evidencia Interrupciones": cls._join_reasons(treatment.get("interruption_evidence") or []),
            "Conciliación": str(treatment.get("conciliation") or ""),
            "Evidencia Conciliación": cls._join_reasons(treatment.get("conciliation_evidence") or []),
            "Finalización Llamada": str(call_end.get("result") or ""),
            "Abandono/Silencio": cls._yes_no(call_end.get("abandonment_review")),
            'Queja de atención/maltrato': cls._yes_no(bool(checks.get('queja_maltrato_detectada') or treatment.get('mistreatment_report_evidence'))),
            'Evidencia queja atención/maltrato': cls._join_reasons(e.get('text', '') for e in treatment.get('mistreatment_report_evidence', [])),
            'Validación espera 65 s': waiting.get('result') or 'NO EVALUABLE - REANALIZAR CON R41',
            'Mayor intervalo sin retoma (s)': round(waiting['max_no_conversation_seconds'], 3) if waiting.get('max_no_conversation_seconds') is not None else '',
            'Intervalos espera 65 s': cls._join_reasons(f"{e['start']:.2f}–{e['end']:.2f} s ({e['seconds']:.2f} s)" for e in waiting.get('intervals', [])),
            'Evidencia espera': cls._join_reasons(f"{e['before_text']} / {e.get('after_text') or '[sin retoma transcrita]'}" for e in waiting.get('intervals', [])),
            "Solicitud comprobante/ticket": (
                'REVISAR' if convenio_payment.get('receipt_request_review_required') else
                'SI (ENVÍO REPORTADO)' if convenio_payment.get('receipt_reported_sent') and not convenio_payment.get('receipt_requested')
                else cls._yes_no(convenio_payment.get('requests_payment_receipt', convenio_payment.get('requests_receipt_whatsapp')))
                if convenio_payment.get('applies') or convenio_payment.get('requests_payment_receipt') else 'N/A'),
            "Canal comprobante": convenio_payment.get('receipt_channel') or ('WHATSAPP' if convenio_payment.get('requests_receipt_whatsapp') else 'NO CONFIRMADO' if convenio_payment.get('applies') else 'N/A'),
            "Evidencia solicitud comprobante": cls._join_reasons([e['text'] for e in convenio_payment.get('receipt_request_evidence', []) + convenio_payment.get('receipt_sent_evidence', [])]),
            "Comprobante WhatsApp": cls._yes_no(convenio_payment.get("requests_receipt_whatsapp")) if convenio_payment.get("applies") else "N/A",
            "Evidencia Comprobante WhatsApp": cls._join_reasons(convenio_payment.get("whatsapp_evidence") or []),
            "Lugares Pago Autorizados": ", ".join(convenio_payment.get("authorized_places_detected") or []),
            "Cantidad Lugares Pago": convenio_payment.get("authorized_places_count") if convenio_payment.get("applies") else "",
            "Cumple Mínimo 2 Lugares": cls._yes_no(convenio_payment.get("minimum_places_met")) if convenio_payment.get("applies") else "N/A",
            "Lugar/Método No Autorizado": cls._yes_no(convenio_payment.get("unauthorized_payment_method")) if convenio_payment.get("applies") else "N/A",
            "Alerta Posible Fraude": "GRAVE - POSIBLE FRAUDE" if convenio_payment.get("possible_fraud") else "",
            "Evidencia Posible Fraude": cls._join_reasons(convenio_payment.get("unauthorized_evidence") or []),
            "Transferencia Detectada": cls._yes_no(convenio_payment.get("transfer_detected")) if convenio_payment.get("applies") else "N/A",
            "Cuenta Santander Autorizada": cls._yes_no(convenio_payment.get("authorized_transfer_account_detected")) if convenio_payment.get("transfer_detected") else "N/A",
            "Revisión Datos Transferencia": cls._yes_no(convenio_payment.get("transfer_data_review")) if convenio_payment.get("applies") else "N/A",
            "Duración Segundos": duration_validation.get("duration_seconds", ""),
            "Duración Mínima": duration_validation.get("minimum_seconds", ""),
            "Duración Máxima": (
                duration_validation.get("maximum_seconds")
                if duration_validation.get("maximum_seconds") is not None
                else "SIN LIMITE"
            ),
            "Validación Duración": duration_validation.get("result", ""),
            "Transcripción Completa": transcription,
            "Transcripción Depurada": transcription_clean,
            "Ruta audio clasificado": item.get("classified_audio_path") or "",
            "Carpeta operativa": operational_folder_name(classification),
            "Interlocutor detectado": metadata.get("quality_contact_type") or "",
            "Evidencia estatus": status.get("evidence") or "",
            "Método detección estatus": status.get("evidence_method") or "",
            "Recuperación importe audio": ("CONFIRMADO POR USUARIO" if (metadata.get("amount_recovery_validation") or {}).get("human_verified") else
                                           "REVISAR" if (metadata.get("amount_recovery_validation") or {}).get("review_required") else ""),
            "Evidencia recuperación importe": negotiation.get("evidencia_monto") if (metadata.get("amount_recovery_validation") or {}).get("entries") else "",
            "Efecto pago mínimo": (negotiation.get("mora_payment_policy") or {}).get("minimum_effect") or "",
            "Política de plazo": (negotiation.get("mora_payment_policy") or {}).get("mode") or "",
            "Fecha máxima de negociación": (negotiation.get("mora_payment_policy") or {}).get("window_end") or "",
            "Datos de cuenta": "NOMBRE DE SALIDA POR CORREGIR" if (metadata.get("account_source_validation") or {}).get("review_required") else "",
            "Motivo datos de cuenta": (metadata.get("account_source_validation") or {}).get("reason") or "",
            "Confirmación financiera": ("CONFIRMADO POR USUARIO" if financial.get("human_verified") else
                "REVISAR CONFIRMACIÓN" if financial.get("review_required") else ""),
            "Saldo ASR original": reviewed_balance.get("original_amount", ""),
            "Saldo confirmado por usuario": reviewed_balance.get("confirmed_amount", ""),
            "Parcialidades finales confirmadas": (" + ".join(f"{v:g}" for v in (negotiation.get("installment_validation") or {}).get("amounts", []))
                if financial.get("installments_applied") else ""),
            "Historial de propuestas de parcialidades": (json.dumps((negotiation.get("installment_validation") or {}).get("evidence", []), ensure_ascii=False)
                if financial.get("installments_applied") else ""),
            "Lectura adicional audio": ("ASR ADICIONAL" if (metadata.get('audio_block_evidence_validation') or {}).get('valid') else "REVISAR VÍNCULO")
                if (metadata.get('audio_block_evidence_validation') or {}).get('present') else "",
            "Alertas lectura ASR": json.dumps((metadata.get('audio_block_evidence_validation') or {}).get('quality') or {},ensure_ascii=False)
                if ((metadata.get('audio_block_evidence_validation') or {}).get('quality') or {}).get('degraded') else "",
            "Riesgos lectura adicional": json.dumps((metadata.get('audio_block_evidence_validation') or {}).get('risks') or [],ensure_ascii=False)
                if (metadata.get('audio_block_evidence_validation') or {}).get('risks') else "",
            **{label: cls._yes_no((metadata.get('arco_validation') or {}).get(key))
               if (metadata.get('arco_validation') or {}).get('applies') else "N/A"
               for label, key in [
                   ("Mención derechos ARCO", "rights_mentioned"),
                   ("Correo ARCO confirmado", "email_given"),
                   ("INE solicitada", "ine_requested"),
                   ("Comprobante de línea solicitado", "line_proof_requested"),
                   ("Procedimiento ARCO completo", "complete_procedure"),
               ]},
        }

    @staticmethod
    def _style_sheet(ws, freeze="A2"):
        ws.freeze_panes = freeze
        ws.auto_filter.ref = ws.dimensions

        header_fill = PatternFill("solid", fgColor="E9E2F3")
        approved_fill = PatternFill("solid", fgColor="EAF7EE")
        review_fill = PatternFill("solid", fgColor="FFF4E5")
        critical_fill = PatternFill("solid", fgColor="FDECEC")
        # Leer ws[1] vuelve a calcular dimensiones en openpyxl. Hacerlo por
        # cada fila de auditoría multiplicaba el trabajo en reportes grandes.
        header_cells=tuple(ws[1])
        header_map={str(cell.value or '').strip():idx for idx,cell in enumerate(header_cells)}
        attention_idx=header_map.get('Nivel de atención')
        body_alignment=Alignment(vertical='top',wrap_text=True)
        max_column=ws.max_column

        for cell in header_cells:
            cell.font = Font(bold=True)
            cell.fill = header_fill
            cell.alignment = Alignment(
                horizontal="center",
                vertical="center",
                wrap_text=True,
            )

        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = body_alignment

            # Localiza "Nivel de atención" por encabezado para soportar
            # tanto Modo A como Modo B.
            attention = (
                str(row[attention_idx].value or "").strip().upper()
                if attention_idx is not None and attention_idx < len(row)
                else ""
            )
            if attention == "CRÍTICA":
                fill = critical_fill
            elif attention == "ALTA":
                fill = review_fill
            elif attention == "SIN INCIDENCIAS":
                fill = approved_fill
            else:
                fill = None

            if fill:
                for cell in row:
                    cell.fill = fill

        widths = {
            1: 42, 2: 48, 3: 24, 4: 24, 5: 22, 6: 12,
            7: 16, 8: 16, 9: 16, 10: 12, 11: 18, 12: 20,
            13: 18, 14: 16, 15: 24, 16: 20, 17: 14, 18: 24,
            19: 18, 20: 22, 21: 20, 22: 22, 23: 55, 24: 55,
            25: 30, 26: 62, 27: 70, 28: 70, 29: 78, 30: 70, 31: 70,
        }

        for idx, width in widths.items():
            if idx <= max_column:
                ws.column_dimensions[get_column_letter(idx)].width = width

        # v3.5.0: anchos por nombre para campos de auditoría y transcripción.
        audit_widths = {
            "Resultado Calidad": 20, "Validación Dictamen": 22,
            "Motivo Dictamen": 55, "Resultado Final Operativo": 32,
            "Validación Negociación": 24, "Motivo Negociación": 65,
            "Confrontación": 30, "Evidencia Confrontación": 65,
            "Interrupciones": 28, "Evidencia Interrupciones": 65,
            "Finalización Llamada": 38, "Abandono/Silencio": 20,
            'Queja de atención/maltrato': 28, 'Evidencia queja atención/maltrato': 85,
            'Validación espera 65 s': 45, 'Mayor intervalo sin retoma (s)': 28,
            'Intervalos espera 65 s': 55, 'Evidencia espera': 90,
            "Transcripción Completa": 90,
            "Transcripción Depurada": 90,
            "Atribución liquidación": 22,
            "Comprobante WhatsApp": 22,
            "Evidencia Comprobante WhatsApp": 42,
            "Lugares Pago Autorizados": 55,
            "Cantidad Lugares Pago": 20,
            "Cumple Mínimo 2 Lugares": 24,
            "Lugar/Método No Autorizado": 28,
            "Alerta Posible Fraude": 28,
            "Evidencia Posible Fraude": 55,
            "Transferencia Detectada": 23,
            "Cuenta Santander Autorizada": 28,
            "Revisión Datos Transferencia": 28,
            "Interlocutor detectado": 28,
            "Evidencia estatus": 70,
            "Método detección estatus": 48,
        }
        header_map = {str(c.value or "").strip(): c.column for c in ws[1]}
        for header, width in audit_widths.items():
            col_idx = header_map.get(header)
            if col_idx:
                ws.column_dimensions[get_column_letter(col_idx)].width = width

        ws.row_dimensions[1].height = 34

    @classmethod
    def generate_report(
        cls,
        items: List[Dict[str, Any]],
        output_directory,
        minimum_score: float = 80.0,
        report_filename: str = None,
        processed_only: bool = False,
    ) -> str:
        if output_directory:
            audio_root = Path(output_directory).expanduser().resolve().parent
            project_root = audio_root.parent
        elif items:
            audio_root = Path(items[0]["path"]).expanduser().resolve().parent
            project_root = audio_root.parent
        else:
            raise ValueError("No hay ubicación disponible para generar el reporte.")

        reports_dir = project_root / "04_Reportes"
        reports_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        if report_filename:
            safe_name = Path(str(report_filename)).name
            if not safe_name.lower().endswith(".xlsx"):
                safe_name += ".xlsx"
            report_path = reports_dir / safe_name
        else:
            report_path = reports_dir / f"Reporte_Analisis_Audios_{timestamp}.xlsx"

        source_items = items
        if processed_only:
            source_items = [
                item for item in items
                if item.get("status") in ("completado", "error")
            ]

        rows = [cls._row_from_item(item) for item in source_items]

        # Modalidad real registrada por el lote (audit_coverage/clasificación):
        # CON_EXCEL=A, SIN_EXCEL=B, SIN_EXCEL_MANUAL=C. Sin marca se conserva A.
        def _item_mode(item):
            meta = item.get("analytics_metadata") or (item.get("analytics") or {}).get("metadata") or {}
            cls_item = item.get("classification") or {}
            return str((meta.get("audit_coverage") or {}).get("mode")
                       or cls_item.get("audit_mode") or cls_item.get("modo")
                       or "").strip().upper()
        modes = {_item_mode(item) for item in source_items if _item_mode(item)}
        mode_b = bool(modes) and modes <= {"SIN_EXCEL", "SIN_EXCEL_MANUAL", "SOLO_AUDIOS"}
        mode_c = "SIN_EXCEL_MANUAL" in modes
        headers = cls.MODE_B_HEADERS if mode_b else cls.HEADERS

        wb = Workbook()

        # =====================================================
        # RESULTADOS
        # =====================================================
        ws = wb.active
        ws.title = "RESULTADOS"
        ws.append(headers)
        for row in rows:
            ws.append([row.get(h, "") for h in headers])
        cls._style_sheet(ws)

        from app.services.bradescard_report import add_sheets as add_bradescard_sheets
        add_bradescard_sheets(wb,source_items)
        from app.services.context_recovery_report import add_context_recovery_sheet
        cls._style_sheet(add_context_recovery_sheet(wb,source_items))
        from app.services.conversation_timeline import add_timeline_sheet
        cls._style_sheet(add_timeline_sheet(wb,source_items))
        from app.services.conversation_fact_report import add_fact_sheet, add_recovery_route_sheet
        cls._style_sheet(add_fact_sheet(wb, source_items))
        cls._style_sheet(add_recovery_route_sheet(wb, source_items))
        from app.services.medium_review_plan import add_medium_plan_sheet
        cls._style_sheet(add_medium_plan_sheet(wb,source_items))

        from app.services.rule_audit_report import add_rule_audit_sheets
        audit_sheets = add_rule_audit_sheets(wb, source_items)
        for audit_sheet in audit_sheets:
            cls._style_sheet(audit_sheet)

        from app.services.pending_review_report import add_pending_review_sheet, add_not_verifiable_sheet
        cls._style_sheet(add_pending_review_sheet(wb,source_items))
        cls._style_sheet(add_not_verifiable_sheet(wb,source_items))
        from app.services.pending_alert_report import add_pending_alert_sheet
        cls._style_sheet(add_pending_alert_sheet(wb,source_items))
        from app.services.batch_data_diagnostics import add_data_diagnostics
        for sheet in add_data_diagnostics(wb,source_items):
            cls._style_sheet(sheet)

        from app.services.retagging_report import add_retagging_sheets
        for retagging_sheet in add_retagging_sheets(wb, source_items):
            cls._style_sheet(retagging_sheet)

        # =====================================================
        # CLASIFICACIONES OPERATIVAS v3.6.1
        # =====================================================
        category_sheets = [
            ("APROBADOS_ETIQUETA_CORREGIDA", "APROBADO_ETIQUETA_CORREGIDA"),
            ("APROBADAS_DURACION_MENOR", "APROBADO_DURACION_MENOR"),
            ("APROBADO_SIN_ETIQUETAR", "APROBADO_SIN_ETIQUETAR"),
            ("APROBADO_CON_EXCEPCION", "APROBADO_CON_EXCEPCION"),
            ("NO_APROBADOS", "NO_APROBADO"),
            ("NO_APROBADOS_MENOR_80", "NO_APROBADO_MENOR_80"),
            ("MAL_DICTAMINADO", "MAL_DICTAMINADO"),
            ("NEGOCIACION_INVALIDA", "NEGOCIACION_INVALIDA"),
            ("FALLA_GRAVE", "FALLA_GRAVE"),
            ("FALLA_MINIMA", "FALLA_MINIMA"),
            ("REVISAR", "REVISAR"),
            ("SIN_RELACION_EXCEL", "SIN_RELACION_EXCEL"),
            ("PENDIENTES_PROCESAMIENTO", "PENDIENTE"),
        ]
        for sheet_name, category in category_sheets:
            # Sin Excel no existe relación que corregir: la hoja no aplica.
            if mode_b and category == "SIN_RELACION_EXCEL":
                continue
            cws = wb.create_sheet(sheet_name[:31])
            cws.append(headers)
            for row in rows:
                if str(row.get("Clasificación física") or "").upper() == category:
                    cws.append([row.get(h, "") for h in headers])
            cls._style_sheet(cws)

        # Auditorías completas separadas de parciales según cobertura en su
        # modalidad; REVISAR no se mezcla con indicadores definitivos.
        for sheet_name, coverage_type in (
                ("AUDITORIAS_COMPLETAS", "COMPLETA_EN_SU_MODALIDAD"),
                ("AUDITORIAS_PARCIALES", "PARCIAL")):
            cws = wb.create_sheet(sheet_name)
            cws.append(headers)
            for row in rows:
                if row.get("Tipo auditoría cobertura") == coverage_type:
                    cws.append([row.get(h, "") for h in headers])
            cls._style_sheet(cws)

        # =====================================================
        # AUDITORÍAS ESPECÍFICAS v3.5.0
        # =====================================================
        audit_headers = [
            "Archivo original", "Gestor", "Supervisor", "Estatus Excel", "Mora",
            "Score", "Resultado Calidad", "Validación Dictamen", "Motivo Dictamen",
            "Validación Negociación", "Motivo Negociación", "Fecha textual escuchada",
            "Fecha de pago detectada", "Evidencia de fecha", "Atribución liquidación",
            "Regla fecha", "Efecto fecha", "Confrontación", "Evidencia Confrontación",
            "Interrupciones", "Evidencia Interrupciones", "Finalización Llamada",
            "Abandono/Silencio", "Resultado Final Operativo", "Transcripción Completa",
            "Transcripción Depurada",
        ]

        def add_audit_sheet(title, selected_rows):
            aws = wb.create_sheet(title)
            aws.append(audit_headers)
            for r in selected_rows:
                aws.append([r.get(h, "") for h in audit_headers])
            cls._style_sheet(aws)
            return aws

        add_audit_sheet(
            "NEGOCIACIONES_INVALIDAS",
            [r for r in rows if r.get("Validación Negociación") == "INVÁLIDA" and str(r.get("Estatus Excel") or "").upper() != "CONVENIO"],
        )
        add_audit_sheet(
            "CONVENIOS_INVALIDOS",
            [r for r in rows if r.get("Validación Negociación") == "INVÁLIDA" and str(r.get("Estatus Excel") or "").upper() == "CONVENIO"],
        )
        add_audit_sheet(
            "AUDIT_MAL_DICTAMINADO",
            [r for r in rows if r.get("Validación Dictamen") == "MAL DICTAMINADO"],
        )
        add_audit_sheet(
            "CONFRONTACIONES",
            [r for r in rows if "CONFRONTACION DEL GESTOR" in str(r.get("Confrontación") or "").upper()],
        )

        # =====================================================
        # RESUMEN
        # =====================================================
        summary_ws = wb.create_sheet("RESUMEN")
        total = len(rows)
        approved = sum(
            1 for r in rows
            if r.get("Clasificación física") in APPROVED_RESULTS
        )
        review = sum(1 for r in rows if r.get("Clasificación física") == "REVISAR")
        approved_untagged = sum(1 for r in rows if r.get("Clasificación física") == "APROBADO_SIN_ETIQUETAR")
        confirmed_rejection = sum(1 for r in rows if r.get("Clasificación física") == "NO_APROBADO")
        under_80 = sum(1 for r in rows if r.get("Clasificación física") == "NO_APROBADO_MENOR_80")
        bad_dictation = sum(1 for r in rows if r.get("Clasificación física") == "MAL_DICTAMINADO")
        invalid_negotiation = sum(1 for r in rows if r.get("Clasificación física") == "NEGOCIACION_INVALIDA")
        severe_failure = sum(1 for r in rows if r.get("Clasificación física") == "FALLA_GRAVE")
        minor_failure = sum(1 for r in rows if r.get('Clasificación física') == 'FALLA_MINIMA')
        scores = [
            float(r["Score"])
            for r in rows
            if r.get("Score") not in ("", None)
        ]
        incorrect = sum(
            1 for r in rows
            if r.get("Resultado IA") in {"INCORRECTA", "FALLA_GRAVE"}
        )
        errors = sum(
            1 for r in rows
            if r.get("Resultado IA") == "ERROR"
        )
        critical = sum(
            1 for r in rows
            if r.get("Nivel de atención") == "CRÍTICA"
        )
        high_attention = sum(
            1 for r in rows
            if r.get("Nivel de atención") == "ALTA"
        )
        avg_score = round(sum(scores) / len(scores), 2) if scores else 0.0
        pending_processing=sum(r.get('Clasificación física')=='PENDIENTE' for r in rows)
        processed_total=total-pending_processing
        approval_pct = round((approved / processed_total) * 100, 2) if processed_total else 0.0

        summary_ws.append(["INDICADOR", "VALOR"])
        summary_ws.append([
            "Modo de procesamiento",
            ("Modo C · Sin Excel + datos manuales" if mode_c else
             "Modo B · Solo audios" if mode_b else "Modo A · Audios + Excel"),
        ])
        if processed_only:
            summary_ws.append(["Alcance del reporte",
                               f"PARCIAL DE PROCESAMIENTO: {total} de {len(items)} audios del lote incluidos en este corte"])
        # Denominadores declarados: REVISAR/SIN_RELACION_EXCEL/ERROR/PENDIENTE
        # no entran al indicador concluyente de aprobación ni al score medio.
        conclusive = [r for r in rows if r.get("Clasificación física") not in
                      {"REVISAR", "SIN_RELACION_EXCEL", "ERROR", "PENDIENTE", "SIN_VOZ",
                       "NO_VERIFICABLE"}]
        conclusive_scores = [float(r["Score"]) for r in conclusive
                             if r.get("Score") not in ("", None)]
        summary_ws.append(["Auditorías completas en su modalidad",
                           sum(r.get("Tipo auditoría cobertura") == "COMPLETA_EN_SU_MODALIDAD" for r in rows)])
        summary_ws.append(["Auditorías parciales por cobertura",
                           sum(r.get("Tipo auditoría cobertura") == "PARCIAL" for r in rows)])
        for _mode_name in ("CON_EXCEL", "SIN_EXCEL", "SIN_EXCEL_MANUAL"):
            _count = sum(r.get("Modalidad auditoría") == _mode_name for r in rows)
            if _count:
                summary_ws.append([f"Llamadas modalidad {_mode_name}", _count])
        summary_ws.append(["Denominador concluyente aprobación", len(conclusive)])
        summary_ws.append(["% aprobación concluyente",
                           round(100.0 * approved / len(conclusive), 2) if conclusive else 0.0])
        summary_ws.append(["Score promedio concluyente",
                           round(sum(conclusive_scores) / len(conclusive_scores), 2)
                           if conclusive_scores else 0.0])
        _cause_counts = Counter()
        for r in rows:
            if r.get("Clasificación física") == "REVISAR":
                for _cause in str(r.get("Causas REVISAR") or "").split(","):
                    if _cause.strip():
                        _cause_counts[_cause.strip()] += 1
        for _cause, _count in sorted(_cause_counts.items()):
            summary_ws.append([f"Causa REVISAR: {_cause}", _count])
        if _cause_counts:
            summary_ws.append(["Nota causas REVISAR",
                               "Una llamada puede tener varias causas; la suma puede superar el total REVISAR."])
        summary_ws.append(["Total audios", total])
        summary_ws.append(["Audios procesados", processed_total])
        summary_ws.append(["Pendientes de procesamiento", pending_processing])
        summary_ws.append(["Procesados sin relación Excel", sum(
            r.get('Clasificación física')=='SIN_RELACION_EXCEL'
            or 'relacion_excel' in str(r.get('Criterios no verificables') or '')
            for r in rows)])
        summary_ws.append(["REVISAR solo duda de audio (tercera escucha)",
                           sum(r.get('Clasificación física')=='REVISAR' for r in rows)])
        summary_ws.append(["No verificables sin penalización (no-audio)",
                           sum(1 for i in source_items
                               if (i.get('classification') or {}).get('not_verifiable_codes'))])
        summary_ws.append(["Aprobados", approved])
        summary_ws.append(["De ellos, etiqueta corregida", sum(corrected_approval(i.get('classification')or{})for i in source_items)])
        from app.services.classification_policy import corrected_label_exportable
        summary_ws.append(["No aprobadas <80 con estatus corregido", sum(
            corrected_label_exportable(i.get('classification')or{})
            and (i.get('classification')or{}).get('clasificacion')=='NO_APROBADO_MENOR_80'
            for i in source_items)])
        summary_ws.append(["Aprobadas de duración menor",sum(r.get('Clasificación física')=='APROBADO_DURACION_MENOR'for r in rows)])
        summary_ws.append(["Llamadas rechazadas con alertas pendientes",sum(bool((i.get('classification')or{}).get('requires_alert_review'))for i in source_items)])
        summary_ws.append(["Aprobados sin etiquetar", approved_untagged])
        summary_ws.append(["No aprobados por incumplimiento confirmado", confirmed_rejection])
        summary_ws.append(['Fallas mínimas', minor_failure])
        summary_ws.append(["No aprobados menor a 80%", under_80])
        summary_ws.append(["Clasificación calculada: MAL DICTAMINADO", bad_dictation])
        summary_ws.append(["Clasificación calculada: NEGOCIACION_INVALIDA", invalid_negotiation])
        summary_ws.append(["Fallas graves", severe_failure])
        summary_ws.append(["Revisión manual", review])
        summary_ws.append(["Incorrectos IA", incorrect])
        summary_ws.append(["Errores", errors])
        summary_ws.append(["Atención crítica", critical])
        summary_ws.append(["Atención alta", high_attention])
        summary_ws.append(["Score promedio", avg_score])
        summary_ws.append(["% aprobación", approval_pct])
        summary_ws.append(["Umbral mínimo", minimum_score])
        summary_ws.append(["Discrepancias de estatus detectadas por reglas", sum(1 for r in rows if r.get("Validación Dictamen") == "MAL DICTAMINADO")])
        summary_ws.append(["Validación financiera: INVÁLIDA", sum(1 for r in rows if r.get("Validación Negociación") == "INVÁLIDA")])
        summary_ws.append(["Confrontaciones del gestor", sum(1 for r in rows if "CONFRONTACION DEL GESTOR" in str(r.get("Confrontación") or "").upper())])

        summary_ws.column_dimensions["A"].width = 30
        summary_ws.column_dimensions["B"].width = 18
        cls._style_sheet(summary_ws)

        # =====================================================
        # RESUMEN ESPECÍFICO SEGÚN MODO
        # =====================================================
        if mode_b:
            archivos_ws = wb.create_sheet("RESUMEN_ARCHIVOS")
            archivos_ws.append([
                "Archivo",
                "Score",
                "Resultado IA",
                "Clasificación",
                "Nivel de atención",
                "Principales incidencias",
                "Acción recomendada",
            ])

            for row in rows:
                incidencias = str(row.get("Áreas de oportunidad") or "").strip()
                if incidencias.startswith("Sin áreas"):
                    incidencias = ""

                archivos_ws.append([
                    row.get("Archivo original") or "",
                    row.get("Score") or "",
                    row.get("Resultado IA") or "",
                    row.get("Clasificación física") or "",
                    row.get("Nivel de atención") or "",
                    incidencias,
                    row.get("Acción recomendada") or "",
                ])

            archivos_ws.column_dimensions["A"].width = 44
            archivos_ws.column_dimensions["B"].width = 12
            archivos_ws.column_dimensions["C"].width = 18
            archivos_ws.column_dimensions["D"].width = 20
            archivos_ws.column_dimensions["E"].width = 18
            archivos_ws.column_dimensions["F"].width = 70
            archivos_ws.column_dimensions["G"].width = 70
            cls._style_sheet(archivos_ws)
        else:
            # =====================================================
            # RESUMEN POR GESTOR
            # =====================================================
            gestores_ws = wb.create_sheet("RESUMEN_GESTORES")
            gestores_ws.append([
                "Gestor",
                "Total",
                "Aprobados",
                "Revisar",
                "Incorrectas IA",
                "Atención crítica",
                "Score promedio",
                "% aprobación",
                "Principales penalizaciones",
                "Principales áreas de oportunidad",
                "No aprobados", "Fallas graves", "Errores de procesamiento", "Otros resultados",
            ])

            grouped = defaultdict(list)
            for row in rows:
                grouped[row.get("Gestor") or "SIN GESTOR"].append(row)

            for gestor, group in sorted(grouped.items()):
                gtotal = len(group)
                gapproved = sum(
                    1 for r in group
                    if r.get("Clasificación física") in APPROVED_RESULTS
                )
                greview = sum(r.get("Clasificación física")=="REVISAR" for r in group)
                gincorrect = sum(
                    1 for r in group
                    if r.get("Resultado IA") in {"INCORRECTA", "FALLA_GRAVE"}
                )
                gcritical = sum(
                    1 for r in group
                    if r.get("Nivel de atención") == "CRÍTICA"
                )
                gscores = [
                    float(r["Score"])
                    for r in group
                    if r.get("Score") not in ("", None)
                ]
                gavg = round(sum(gscores) / len(gscores), 2) if gscores else 0.0
                gprocessed=sum(r.get('Clasificación física')!='PENDIENTE' for r in group)
                gpct = round((gapproved / gprocessed) * 100, 2) if gprocessed else 0.0

                codes = []
                areas = []

                for r in group:
                    for part in str(r.get("Penalizaciones") or "").split(" | "):
                        code = part.split(" ", 1)[0].strip()
                        if code.startswith("PEN"):
                            codes.append(code)

                    area = str(r.get("Áreas de oportunidad") or "").strip()
                    if area and not area.startswith("Sin áreas"):
                        for part in area.split(" | "):
                            part = part.strip()
                            if part:
                                areas.append(part)

                common_codes = ", ".join(
                    f"{k} ({v})"
                    for k, v in Counter(codes).most_common(5)
                )
                common_areas = " | ".join(
                    f"{k} ({v})"
                    for k, v in Counter(areas).most_common(3)
                )

                gestores_ws.append([
                    gestor,
                    gtotal,
                    gapproved,
                    greview,
                    gincorrect,
                    gcritical,
                    gavg,
                    gpct,
                    common_codes,
                    common_areas,
                    sum(str(r.get("Clasificación física")or"").startswith('NO_APROBADO')or r.get("Clasificación física")in{'MAL_DICTAMINADO','NEGOCIACION_INVALIDA','FALLA_MINIMA'}for r in group),
                    sum(r.get("Clasificación física")=="FALLA_GRAVE"for r in group),
                    sum(r.get("Clasificación física")=="ERROR"for r in group),
                    sum(r.get("Clasificación física")not in APPROVED_RESULTS|{'REVISAR','NO_APROBADO','NO_APROBADO_MENOR_80','MAL_DICTAMINADO','NEGOCIACION_INVALIDA','FALLA_GRAVE','FALLA_MINIMA','ERROR'}for r in group),
                ])

            gestor_widths = {
                "A": 28, "B": 12, "C": 12, "D": 12, "E": 16,
                "F": 16, "G": 16, "H": 16, "I": 42, "J": 70,
            }
            for col, width in gestor_widths.items():
                gestores_ws.column_dimensions[col].width = width
            cls._style_sheet(gestores_ws)

        if any(isinstance(i.get("processing_origin"), dict) for i in source_items):
            control_ws = wb.create_sheet("CONTROL_PROCESAMIENTO")
            control_ws.append(["Revisión del programa", "Archivo de audio", "Origen de transcripción", "Flujo"])
            for item in source_items:
                origin = item.get("processing_origin") or {}
                control_ws.append([
                    cls._fmt(origin.get("engine_revision") or "SIN REGISTRO"),
                    cls._fmt(item.get("file_name") or ""),
                    cls._fmt(origin.get("transcription_source") or "SIN REGISTRO"),
                    cls._fmt(origin.get("flow") or "SIN REGISTRO"),
                ])
            for row in control_ws:
                for cell in row:
                    cell.data_type = "s"
            for col, width in {"A": 25, "B": 75, "C": 35, "D": 38}.items():
                control_ws.column_dimensions[col].width = width
            cls._style_sheet(control_ws)

        if not processed_only:
            from app.services.pending_alert_report import write_pending_alerts_word
            alert_control=wb.create_sheet('REPORTE_ALERTAS')
            alert_control.append(['Reporte Word de alertas','Estado'])
            try:
                alert_word=write_pending_alerts_word(source_items,report_path)
                alert_control.append(['Archivo',Path(alert_word).name if alert_word else'SIN ALERTAS EN RECHAZOS'])
                if alert_word:alert_control['B2'].hyperlink=Path(alert_word).name
            except Exception as error:
                alert_control.append(['NO GENERADO',str(error)])
            cls._style_sheet(alert_control)
            from app.services.nonpayment_report_service import NonpaymentReportService
            companion_ws = wb.create_sheet('MOTIVOS_NO_PAGO')
            companion_ws.append(['Reporte adicional', 'Resultado'])
            try:
                companion = NonpaymentReportService.generate_report(items, report_path)
                companion_ws.append(['Estado', 'GENERADO'])
                companion_ws.append(['Archivo', Path(companion).name])
                companion_ws['B3'].hyperlink = Path(companion).name
                companion_ws['B3'].style = 'Hyperlink'
                companion_ws.append(['Contenido', 'Resumen de motivos, gestor/supervisor, mora y detalle con datos de cuentas.'])
            except Exception as error:
                companion_ws.append(['Estado', 'NO GENERADO'])
                companion_ws.append(['Error', str(error)])
                companion_ws.append(['Acción', 'El reporte de calidad se conserva. Libere el archivo adicional si está abierto y vuelva a exportar.'])
            companion_ws.column_dimensions['A'].width = 25
            companion_ws.column_dimensions['B'].width = 95
            cls._style_sheet(companion_ws)

        if report_filename:
            temp_path = report_path.with_name(report_path.stem + "_nuevo.xlsx")
            wb.save(temp_path)
            temp_path.replace(report_path)
        else:
            wb.save(report_path)
        return str(report_path)

    @classmethod
    def generate_partial_report(
        cls,
        items: List[Dict[str, Any]],
        output_directory,
        minimum_score: float = 80.0,
    ) -> str:
        """Genera/actualiza un único Excel con los audios ya procesados."""
        processed = [
            item for item in items
            if item.get("status") in ("completado", "error")
        ]
        if not processed:
            raise ValueError("Todavía no hay audios procesados para generar el reporte parcial.")

        # Se pasa el lote completo para declarar el alcance (X de N);
        # generate_report filtra a procesados con processed_only.
        return cls.generate_report(
            items=items,
            output_directory=output_directory,
            minimum_score=minimum_score,
            report_filename="Reporte_Parcial_Lote.xlsx",
            processed_only=True,
        )
