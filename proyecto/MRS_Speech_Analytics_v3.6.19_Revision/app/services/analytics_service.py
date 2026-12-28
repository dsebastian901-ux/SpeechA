"""
============================================================
MRS Speech Analytics Professional
Servicio: Analytics de llamadas
============================================================
"""

from __future__ import annotations

import json
import re
from time import perf_counter

from collections import Counter
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Dict, List, Optional

from app.config.release import ENGINE_REVISION
from app.models.analytics_model import AnalyticsModel
from app.models.transcriptions import TranscriptionModel
from app.services.conversation_evidence import assess_recado, assess_privacy, evidence_units, recipient_statement, payment_places, agent_statement, holder_confirmation, payment_commitment, sentence_evidence, completed_payment, unknown_recipient_response, dictated_privacy_email, associate_relationship
from app.services.audio_block_evidence import validate_evidence
from app.services.arco_validation import assess_arco, qualitative_line_tenure
from app.services.family_contact_review import validate_family_confirmation
from app.services.recado_acceptance_review import validate_recado_confirmation
from app.services.privacy_disclosure_review import validate_disclosure_confirmation
from app.services.home_warning_review import validate_warning_confirmation
from app.services.conversation_evidence import assess_home_recovery_warning,reported_card_clarification
from app.services.conversation_evidence import directed_callback_message
from app.services.payment_instruction_validation import wrong_bank_instructions, transfer_instructions, only_negated_transfers, future_transfer_discussion, transfer_is_option_listing, transfers_only_reported_or_asked, affirmative_transfer_route
from app.services.installment_validation import installment_plan, installment_dates
from app.services.asr_amount_recovery import validated_entries
from app.services.mora_payment_policy import payment_policy, two_installment_window, LIQUIDATION_MORAS
from app.services.amount_review_service import amount_review_status
from app.services.account_source_validation import validate_account_source
from app.services.context_rules import unknown_debtor_statement, prohibited_threat, announced_hangup, holder_hangup_evidence
from app.services.operational_script_evidence import company_alias_evidence, receipt_request_evidence, remaining_payment_proposals
from app.services.treatment_evidence import mistreatment_reports, dismissive_message_evidence, offensive_asr_variants
from app.services.call_wait_evidence import assess_call_wait
from app.services.financial_review_service import apply_financial_review
from app.services.balance_context_evidence import balance_corrections, balance_scope, fragmented_balance_amounts
from app.services.reported_payment_amounts import reported_amounts, NUMBER, money_value, mixed_digit_thousands
from app.services.conversation_cache import evaluation_cache


class AnalyticsService:
    """
    Servicio encargado de analizar transcripciones y
    administrar la persistencia de los resultados.

    Funciones principales:
    - Generar resumen.
    - Detectar motivo de llamada.
    - Detectar sentimiento.
    - Extraer palabras clave.
    - Calcular cumplimiento básico.
    - Guardar Analytics en JSON.
    - Cargar Analytics previamente guardados.
    - Listar análisis del proyecto.
    """

    ENGINE_REVISION = ENGINE_REVISION

    @staticmethod
    def shared_quality_decision(metadata, score, minimum_score=80, duration_seconds=None, base_classification=None):
        """Puerta única para lotes, reanálisis, audio individual y reportes."""
        from app.services.quality_decision import evaluate_quality
        decision = evaluate_quality(metadata, score, minimum_score, duration_seconds, base_classification)
        from app.services.learned_quality import record_final_decision
        record_final_decision(metadata, decision)
        return decision

    @staticmethod
    def integrate_learned_analysis(analysis, transcription, trace, resolution,
                                   plan, status, role, intent, policy=None,
                                   context_present=False):
        """Update the product result using the same gate as local evaluation.

        Callers supply source-bound observations; models and normative rules
        remain external to this adapter. Persist the returned AnalyticsModel.
        """
        from app.services.learned_quality import integrate
        metadata, decision, audit = integrate(
            analysis.metadata, analysis.compliance_score, transcription, trace,
            resolution, plan, status, role, intent, policy, context_present)
        analysis.metadata = metadata
        analysis.compliance_status = metadata['compliance_status_after_decision']
        return analysis

    # =========================================================
    # STOPWORDS
    # =========================================================

    STOPWORDS = {
        "a",
        "al",
        "algo",
        "algunas",
        "algunos",
        "ante",
        "antes",
        "como",
        "con",
        "contra",
        "cual",
        "cuando",
        "de",
        "del",
        "desde",
        "donde",
        "durante",
        "e",
        "el",
        "ella",
        "ellas",
        "ellos",
        "en",
        "entre",
        "era",
        "es",
        "esa",
        "esas",
        "ese",
        "eso",
        "esos",
        "esta",
        "estaba",
        "estamos",
        "estan",
        "estar",
        "este",
        "esto",
        "estos",
        "fue",
        "ha",
        "hacia",
        "han",
        "hasta",
        "hay",
        "la",
        "las",
        "le",
        "les",
        "lo",
        "los",
        "mas",
        "me",
        "mi",
        "mis",
        "muy",
        "no",
        "nos",
        "o",
        "para",
        "pero",
        "por",
        "porque",
        "que",
        "se",
        "si",
        "sin",
        "sobre",
        "su",
        "sus",
        "tambien",
        "te",
        "tiene",
        "tienen",
        "tu",
        "un",
        "una",
        "uno",
        "unos",
        "unas",
        "usted",
        "ustedes",
        "y",
        "ya",
        "yo",
    }

    # =========================================================
    # PALABRAS DE SENTIMIENTO
    # =========================================================

    POSITIVE_WORDS = {
        "bien",
        "bueno",
        "buena",
        "excelente",
        "gracias",
        "agradezco",
        "perfecto",
        "perfecta",
        "correcto",
        "correcta",
        "solucionado",
        "solucionada",
        "ayuda",
        "amable",
        "satisfecho",
        "satisfecha",
        "feliz",
        "claro",
        "clara",
    }

    NEGATIVE_WORDS = {
        "mal",
        "malo",
        "mala",
        "problema",
        "queja",
        "molesto",
        "molesta",
        "enojado",
        "enojada",
        "cancelar",
        "cancelacion",
        "error",
        "fraude",
        "cargo",
        "cobro",
        "reclamo",
        "reclamacion",
        "inconforme",
        "insatisfecho",
        "insatisfecha",
        "demora",
        "fallo",
    }

    # =========================================================
    # ANÁLISIS PRINCIPAL
    # =========================================================

    @classmethod
    @evaluation_cache
    def analyze_transcription(
        cls,
        transcription: TranscriptionModel,
        operational_context: Optional[Dict] = None,
        *, learned_observations: Optional[Dict] = None, _apply_local_learning: bool = True,
        _learned_attempt: Optional[Dict] = None, _apply_status_policy: bool = True,
        _learned_facts: Optional[Dict] = None,
    ) -> AnalyticsModel:
        """
        Ejecuta el análisis local de una transcripción.
        """
        analysis_started = perf_counter()

        if transcription is None:
            raise ValueError(
                "No se recibió una transcripción para analizar."
            )

        # Conservar saltos de línea: pueden delimitar roles de una transcripción revisada.
        text = str(getattr(transcription, "text", "") or "").strip()

        if not text:
            duration=float(getattr(transcription,'duration_seconds',0)or 0)
            segments=getattr(transcription,'segments',None)or[]
            has_segment_text=any(isinstance(u,dict)and str(u.get('text')or u.get('texto')or'').strip()for u in segments)
            if not duration>0 or has_segment_text:
                raise ValueError("La transcripción no contiene texto consolidado válido para analizar.")

        analysis = AnalyticsModel()

        # -----------------------------------------------------
        # ARCHIVO DE AUDIO
        # -----------------------------------------------------

        analysis.audio_file = str(
            getattr(
                transcription,
                "file_name",
                "",
            )
            or ""
        )

        # -----------------------------------------------------
        # ARCHIVO DE TRANSCRIPCIÓN
        # -----------------------------------------------------

        json_path = str(
            getattr(
                transcription,
                "json_path",
                "",
            )
            or ""
        )

        txt_path = str(
            getattr(
                transcription,
                "txt_path",
                "",
            )
            or ""
        )

        analysis.transcription_file = (
            json_path
            or txt_path
            or ""
        )

        # -----------------------------------------------------
        # MÉTRICAS
        # -----------------------------------------------------

        analysis.calculate_text_metrics(
            text
        )

        # -----------------------------------------------------
        # RESUMEN
        # -----------------------------------------------------

        analysis.summary = cls.generate_summary(
            text
        )

        # -----------------------------------------------------
        # MOTIVO
        # -----------------------------------------------------

        analysis.call_reason = cls.detect_call_reason(
            text
        )

        # -----------------------------------------------------
        # SENTIMIENTO
        # -----------------------------------------------------

        analysis.sentiment = cls.detect_sentiment(
            text
        )

        # -----------------------------------------------------
        # PALABRAS CLAVE
        # -----------------------------------------------------

        analysis.keywords = cls.extract_keywords(
            text
        )

        # -----------------------------------------------------
        # CUMPLIMIENTO
        # -----------------------------------------------------

        preparation_finished = perf_counter()
        enriched_context = dict(operational_context or {})
        from app.services.account_source_validation import apply_output_name_authority
        naming_copy = {'relation':enriched_context}
        apply_output_name_authority(naming_copy)
        enriched_context = naming_copy['relation']
        enriched_context["_segments"] = list(getattr(transcription, "segments", []) or [])
        from app.services.context_audio_recovery import validate as validate_context_audio
        context_source = dict(getattr(transcription,'metadata',{}) or {})
        context_source.setdefault('archivo',transcription.file_name)
        context_source.setdefault('texto',transcription.text)
        context_source.setdefault('segmentos',transcription.segments)
        context_source.setdefault('duracion_segundos',transcription.duration_seconds)
        context_audio_validation = validate_context_audio(context_source.get('context_asr_recovery'),
            context_source, operational_context or {}, getattr(transcription,'audio_path',''))
        enriched_context['_context_audio_validation'] = context_audio_validation
        enriched_context["_duration_seconds"] = float(getattr(transcription, "duration_seconds", 0.0) or 0.0)
        enriched_context["_amount_recovery"] = (getattr(transcription, "metadata", {}) or {}).get("recuperacion_importes")
        financial_source = dict(getattr(transcription, "metadata", {}) or {})
        financial_source.setdefault("archivo", transcription.file_name)
        financial_source.setdefault("texto", transcription.text)
        financial_source.setdefault("segmentos", transcription.segments)
        enriched_context["_financial_source"] = financial_source
        enriched_context["_financial_review"] = financial_source.get("financial_audio_review")
        contact_source={'archivo':transcription.file_name,'texto':transcription.text,
                        'segmentos':transcription.segments,'duracion_segundos':transcription.duration_seconds}
        family_review=validate_family_confirmation(contact_source,operational_context or {},
            (getattr(transcription,'metadata',{}) or {}).get('family_contact_confirmation'))
        enriched_context['_family_contact_validation']=family_review
        recado_review = validate_recado_confirmation(contact_source, operational_context or {},
            (transcription.metadata or {}).get('recado_acceptance_confirmation'))
        enriched_context['_recado_acceptance_validation'] = recado_review
        disclosure_review=validate_disclosure_confirmation(contact_source,operational_context or {},
            (transcription.metadata or {}).get('privacy_disclosure_confirmation'),
            (transcription.metadata or {}).get('audio_block_evidence'))
        enriched_context['_privacy_disclosure_validation']=disclosure_review
        warning_review=validate_warning_confirmation(contact_source,operational_context or {},
            (transcription.metadata or {}).get('home_warning_confirmation'),(transcription.metadata or {}).get('audio_block_evidence'))
        enriched_context['_home_warning_validation']=warning_review

        evidence_finished = perf_counter()
        compliance = cls.calculate_basic_compliance(
            text,
            operational_context=enriched_context,
            **({"_learned_attempt": _learned_attempt} if _learned_attempt is not None else {}),
            **({"_learned_facts": _learned_facts} if _learned_facts is not None else {}),
        )
        compliance_finished = perf_counter()

        analysis.set_compliance_score(
            compliance["score"]
        )

        # -----------------------------------------------------
        # OBSERVACIONES
        # -----------------------------------------------------

        analysis.observations = list(
            compliance.get(
                "observations",
                [],
            )
        )

        # -----------------------------------------------------
        # FECHA
        # -----------------------------------------------------

        analysis.analysis_date = datetime.now().isoformat(
            timespec="seconds"
        )

        # -----------------------------------------------------
        # METADATOS
        # -----------------------------------------------------

        analysis.metadata = {
            "engine_revision": cls.ENGINE_REVISION,
            "source_language": str(
                getattr(
                    transcription,
                    "detected_language",
                    "",
                )
                or ""
            ),
            "duration_seconds": float(
                getattr(
                    transcription,
                    "duration_seconds",
                    0.0,
                )
                or 0.0
            ),
            "readable_duration": str(
                getattr(
                    transcription,
                    "readable_duration",
                    "",
                )
                or ""
            ),
            "model_name": str(
                getattr(
                    transcription,
                    "model_name",
                    "",
                )
                or ""
            ),
        }

        analysis.metadata["output_name_normalization"] = naming_copy.get("output_name_normalization")
        from app.services.conversation_timeline import turns
        analysis.metadata["conversation_timeline"] = turns(text, getattr(transcription, "segments", None) or [])
        analysis.metadata["dialogue_evaluation"] = compliance.get("dialogue_evaluation", {})
        analysis.metadata["quality_contact_type"] = compliance.get(
            "contact_type", "CONTACTO NO DETERMINADO"
        )
        analysis.metadata["death_followup_validation"] = compliance.get("death_followup_validation", {})
        analysis.metadata["explicit_message_refusal"] = compliance.get("explicit_message_refusal", {})
        analysis.metadata["message_delivery_validation"] = compliance.get("message_delivery_validation", {})
        analysis.metadata["message_workflow_validation"] = compliance.get("message_workflow_validation", {})
        analysis.metadata["family_payer_name_validation"] = compliance.get("family_payer_name_validation", {})
        analysis.metadata["contact_conflict_validation"] = compliance.get("contact_conflict_validation", {})
        analysis.metadata["contact_validation"] = compliance.get("contact_validation", {})
        analysis.metadata['associate_contact_validation'] = compliance.get('associate_contact_validation', {})
        analysis.metadata['intermediary_contact_validation'] = compliance.get('intermediary_contact_validation', {})
        analysis.metadata['family_contact_validation']=family_review
        analysis.metadata['privacy_disclosure_validation']=disclosure_review
        analysis.metadata['home_warning_validation']=warning_review
        analysis.metadata["quality_blocks"] = compliance.get("blocks", {})
        analysis.metadata["quality_checks"] = compliance.get("checks", {})
        analysis.metadata["operational_context"] = compliance.get(
            "operational_context", {}
        )
        analysis.metadata["manual_rules"] = compliance.get(
            "manual_rules", []
        )
        analysis.metadata["critical_failures"] = compliance.get(
            "critical_failures", []
        )
        analysis.metadata["penalties"] = compliance.get(
            "penalties", []
        )
        analysis.metadata["treatment_validation"] = compliance.get(
            "treatment_validation", {}
        )
        analysis.metadata['wait_validation'] = compliance.get('wait_validation', {})
        analysis.metadata["call_end_validation"] = compliance.get(
            "call_end_validation", {}
        )
        analysis.metadata["status_validation"] = compliance.get(
            "status_validation", {}
        )
        analysis.metadata['arco_validation'] = compliance.get('arco_validation', {})
        analysis.metadata["convenio_payment_validation"] = compliance.get(
            "convenio_payment_validation", {}
        )
        analysis.metadata["card_validation"] = compliance.get(
            "card_validation", {}
        )
        analysis.metadata["payment_reference_validation"] = compliance.get("payment_reference_validation", {})
        analysis.metadata["privacy_validation"] = compliance.get("privacy_validation", {})
        analysis.metadata['context_audio_validation'] = context_audio_validation
        analysis.metadata['context_recovery_requirements'] = context_source.get('context_recovery_requirements',[])
        analysis.metadata['home_recovery_warning']=compliance.get('home_recovery_warning',{})
        analysis.metadata['clarification_validation']=compliance.get('clarification_validation',{})
        exception = (operational_context or {}).get("hostile_interlocutor_exception") or (getattr(transcription, "metadata", {}) or {}).get("hostile_interlocutor_exception")
        if isinstance(exception, dict):
            analysis.metadata["hostile_interlocutor_exception"] = {
                key: exception.get(key) is True for key in
                ("audio_verified", "interlocutor_hostile_or_lascivious", "prevented_script", "agent_professional")}
        analysis.metadata["negotiation_validation"] = compliance.get(
            "negotiation_validation", {}
        )
        data = dict(transcription.metadata or {})
        data.setdefault("archivo", transcription.file_name)
        data.setdefault("texto", transcription.text)
        data.setdefault("segmentos", transcription.segments)
        data.setdefault('duracion_segundos',transcription.duration_seconds)
        analysis.metadata["amount_recovery_validation"] = amount_review_status(data, data.get("amount_audio_review"))
        analysis.metadata["account_source_validation"] = validate_account_source(enriched_context)
        analysis.metadata["financial_review_validation"] = (compliance.get("negotiation_validation") or {}).get("financial_review", {})
        analysis.metadata['audio_block_evidence_validation']=validate_evidence(
            data.get('audio_block_evidence'),data,operational_context or {},
            analysis.metadata['quality_contact_type'],cls.calculate_basic_compliance)
        analysis.metadata['recado_acceptance_validation'] = recado_review
        analysis.metadata["final_result"] = compliance.get(
            "final_result", "REVISAR"
        )
        # Criterio 89: sin texto ni segmentos con palabras reconocibles.
        # SIN VOZ es una clase de llamada, nunca una falta del asesor.
        # Un ASR vacío por sí solo no prueba acústicamente que nadie habló;
        # el registro exige corroborar el audio antes de asegurar el origen.
        asr_no_voice_candidate=bool(
            enriched_context["_duration_seconds"]>0
            and not str(text or '').strip()
            and not any(str((unit or {}).get('text')or'').strip()
                        for unit in (getattr(transcription,'segments',None)or[])
                        if isinstance(unit,dict)))
        analysis.metadata['no_voice_validation']={
            'candidate':asr_no_voice_candidate,'audio_verified':False,
            'requires_audio_confirmation':asr_no_voice_candidate,
            'source':'ASR_SIN_TEXTO_NI_SEGMENTOS_HABLADOS' if asr_no_voice_candidate else ''}
        if asr_no_voice_candidate:
            analysis.set_compliance_score(0)
            analysis.metadata['penalties']=[]
            analysis.metadata['critical_failures']=[]
            analysis.metadata['quality_checks']={}
            analysis.metadata['quality_blocks']={}
            analysis.metadata['status_validation']={
                'detected_status':'SIN VOZ','detection_confidence':'MEDIA',
                'valid':True,'evidence_method':'ASR_SIN_VOZ_REQUIERE_AUDIO',
                'evidence':'Transcripción sin texto ni segmentos hablados; audio no corroborado'}
        from app.services.context_evidence_policy import unresolved_dependencies
        original_dependencies=set((analysis.metadata.get('context_audio_validation')or{}).get('required_findings')or[])
        current_dependencies=unresolved_dependencies(analysis.metadata)
        analysis.metadata['context_dependency_resolution']={'original':sorted(original_dependencies),'remaining':current_dependencies,
            'resolved_by_current_evaluation':sorted(original_dependencies-set(current_dependencies)),
            'source':'CURRENT_PRODUCTION_RULES_NOT_SAVED_VERDICT','saved_audio_validation_unchanged':True}
        decision = cls.shared_quality_decision(analysis.metadata, analysis.compliance_score,
                                               duration_seconds=enriched_context["_duration_seconds"])
        analysis.metadata["shared_classification"] = decision
        analysis.metadata["final_result"] = decision["clasificacion"]
        from app.services.context_evidence_policy import annotate_decision
        annotate_decision(analysis.metadata,decision)
        # El puntaje de rúbrica no sustituye el dictamen de cumplimiento.
        # Mantenerlo como dato diagnóstico sin declarar cumplida una falla grave.
        analysis.metadata["rubric_score_before_blocking_rules"] = analysis.compliance_score
        from app.services.quality_decision import compliance_status_for
        analysis.compliance_status = compliance_status_for(decision)
        analysis.metadata["compliance_status_after_decision"] = analysis.compliance_status

        from app.services.local_semantic_facts import evidence as semantic_evidence
        analysis.metadata['local_semantic_evidence'] = semantic_evidence(text, enriched_context['_segments'])
        from app.services.conversation_facts import ledger, metrics
        analysis.metadata['conversation_facts'] = ledger(text, enriched_context['_segments'],
            context_validation=context_audio_validation,
            active_negotiation=(analysis.metadata.get('negotiation_validation') or {}).get('active_negotiation'))
        analysis.metadata['conversation_fact_metrics'] = metrics()
        from app.services.recovery_requests import requests
        analysis.metadata['evidence_recovery_requests'] = requests(analysis.metadata)
        analysis.metadata['recovery_resolution_audit']={
            'requests':analysis.metadata['evidence_recovery_requests'],
            'groups':[{'group_index':g.get('group_index'),'third_listening_state':g.get('third_listening_state'),
                'rules':[{'rule':r.get('rule'),'state':r.get('state'),
                    'matching_evidence':r.get('matching_evidence') or []} for r in g.get('rules') or []]}
                for g in context_audio_validation.get('fact_validations') or []],
            'acoustic_speaker_identification_performed':False,
            'execution_alone_resolves_findings':False}

        analysis_finished = perf_counter()
        analysis.metadata['analysis_stage_seconds'] = {
            'preparation': preparation_finished - analysis_started,
            'evidence_validation': evidence_finished - preparation_finished,
            'compliance': compliance_finished - evidence_finished,
            'decision_and_trace': analysis_finished - compliance_finished,
            'total': analysis_finished - analysis_started,
            'clock': 'PERF_COUNTER_WALL_SECONDS',
        }

        if learned_observations is not None:
            cls.integrate_learned_analysis(analysis, transcription, **learned_observations)
        elif _apply_local_learning:
            from app.services.local_learned_runtime import apply_configured
            apply_configured(analysis, transcription, operational_context or {})
        if _apply_status_policy:
            from app.services.bradescard_policy import apply as apply_bradescard_policy
            apply_bradescard_policy(analysis,transcription,operational_context or {})
        return analysis

    # =========================================================
    # RESUMEN
    # =========================================================

    @classmethod
    def generate_summary(
        cls,
        text: str,
        max_sentences: int = 2,
    ) -> str:
        """
        Genera un resumen básico tomando las primeras
        oraciones relevantes.
        """

        clean_text = cls._normalize_spaces(
            text
        )

        if not clean_text:
            return ""

        sentences = re.split(
            r"(?<=[.!?])\s+",
            clean_text,
        )

        sentences = [
            sentence.strip()
            for sentence in sentences
            if sentence.strip()
        ]

        if not sentences:
            return clean_text[:500]

        selected = sentences[
            :max_sentences
        ]

        return " ".join(
            selected
        ).strip()

    # =========================================================
    # MOTIVO DE LLAMADA
    # =========================================================

    @classmethod
    def detect_call_reason(
        cls,
        text: str,
    ) -> str:
        """
        Detecta el motivo principal mediante palabras clave.
        """

        normalized = cls._normalize_for_analysis(
            text
        )

        reason_patterns = {
            "Cobranza": [
                "cobranza",
                "cobro",
                "pago",
                "adeudo",
                "deuda",
                "vencido",
                "saldo pendiente",
                "promesa de pago",
            ],
            "Aclaración": [
                "aclaracion",
                "aclarar",
                "cargo",
                "movimiento",
                "estado de cuenta",
                "no reconozco",
                "desconozco",
            ],
            "Queja": [
                "queja",
                "reclamo",
                "molesto",
                "molesta",
                "inconforme",
                "mal servicio",
                "no estoy de acuerdo",
            ],
            "Cancelación": [
                "cancelar",
                "cancelacion",
                "dar de baja",
                "baja del servicio",
                "ya no quiero",
            ],
            "Soporte": [
                "soporte",
                "problema tecnico",
                "no funciona",
                "falla",
                "error",
                "acceso",
                "contrasena",
                "aplicacion",
            ],
            "Información": [
                "informacion",
                "consultar",
                "consulta",
                "requisitos",
                "horario",
                "precio",
                "costo",
                "detalle",
            ],
        }

        scores: Dict[str, int] = {}

        for reason, patterns in reason_patterns.items():

            score = 0

            for pattern in patterns:

                if pattern in normalized:
                    score += 1

            scores[
                reason
            ] = score

        if not scores:
            return "No identificado"

        best_reason = max(
            scores,
            key=scores.get,
        )

        if scores[
            best_reason
        ] <= 0:
            return "No identificado"

        return best_reason

    # =========================================================
    # SENTIMIENTO
    # =========================================================

    @classmethod
    def detect_sentiment(
        cls,
        text: str,
    ) -> str:
        """
        Detecta sentimiento mediante ocurrencias positivas
        y negativas.
        """

        tokens = cls._tokenize(
            text
        )

        positive_score = sum(
            1
            for token in tokens
            if token in cls.POSITIVE_WORDS
        )

        negative_score = sum(
            1
            for token in tokens
            if token in cls.NEGATIVE_WORDS
        )

        if positive_score > negative_score:
            return "positivo"

        if negative_score > positive_score:
            return "negativo"

        return "neutral"

    # =========================================================
    # PALABRAS CLAVE
    # =========================================================

    @classmethod
    def extract_keywords(
        cls,
        text: str,
        limit: int = 10,
    ) -> List[str]:
        """
        Obtiene las palabras más frecuentes,
        eliminando palabras comunes.
        """

        tokens = cls._tokenize(
            text
        )

        filtered = [
            token
            for token in tokens
            if (
                len(token) >= 3
                and token not in cls.STOPWORDS
            )
        ]

        if not filtered:
            return []

        counter = Counter(
            filtered
        )

        return [
            word
            for word, _count in counter.most_common(
                limit
            )
        ]

    # =========================================================
    # CUMPLIMIENTO
    # =========================================================


    @staticmethod
    def _parse_context_date(value):
        """Convierte fechas del Excel/contexto a date sin asumir formatos ambiguos."""
        if value is None or value == "":
            return None
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value

        raw = str(value).strip()
        if not raw:
            return None

        raw = raw.split(" ")[0]
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y"):
            try:
                return datetime.strptime(raw, fmt).date()
            except ValueError:
                pass
        return None

    @classmethod
    def _extract_payment_promise_date(cls, text, call_date_value=None, _details=False):
        """
        Extrae la fecha de compromiso más probable.

        A diferencia de la versión anterior, no devuelve la primera fecha
        encontrada. Reúne las menciones de fecha y prioriza la ÚLTIMA mención
        asociada a contexto de pago/acuerdo/cierre. Esto reduce falsos positivos
        cuando el gestor ofrece varias alternativas y el cliente acepta la final.
        """
        base = cls._parse_context_date(call_date_value)
        if base is None:
            return None

        normalized = cls._normalize_for_analysis(
            cls._normalize_spaces(text)
        )

        months = {
            "enero": 1, "febrero": 2, "marzo": 3, "abril": 4,
            "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
            "septiembre": 9, "setiembre": 9, "octubre": 10,
            "noviembre": 11, "diciembre": 12,
        }
        weekdays = {
            "lunes": 0, "martes": 1, "miercoles": 2, "jueves": 3,
            "viernes": 4, "sabado": 5, "domingo": 6,
        }

        candidates = []

        def add_candidate(match, candidate):
            if candidate is None:
                return
            if re.fullmatch(r"\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?", match.group()):
                prefix = normalized[max(0, match.start()-65):match.start()]
                if not re.search(r"\b(?:el|pago|pagar|depositar|fecha|promesa|para|dia)\s+"
                                 r"(?:(?:es|sera|el|para|dia|de|pago)\s+){0,5}$", prefix):
                    return  # Fragmentos de teléfono no son fechas de promesa.
            prefix=normalized[max(0,match.start()-100):match.start()]
            if re.search(r'\b(?:su|el) (?:proximo|siguiente) pago (?:seria|sera|es|queda)?(?:\s+(?:hasta|el|para|dia)){0,4}\s*$',prefix):
                return  # Información del ciclo siguiente, no promesa actual.
            if (re.search(r'\bya tendriamos\s+(?:hasta|para|el)(?:\s+el)?\s*$',prefix)
                    and re.match(r'\s+para (?:realizar|hacer|aplicar) otro pago\b',normalized[match.end():])):
                return  # Fecha informativa de otra mensualidad, no promesa actual.
            local_clause=re.split(r'[.!?]',prefix)[-1]
            if (re.search(r'\b(?:comprobante|whatsapp|recibo|ticket)\b',local_clause)
                    and not re.search(r'\b(?:pagar|depositar|abonar|(?:realizar|hacer|aplicar) (?:el |su )?pago)\b',local_clause)):
                return  # Fecha de enviar/recibir un comprobante, no fecha de pago.
            left = max(0, match.start() - 100)
            right = min(len(normalized), match.end() + 100)
            context = normalized[left:right]
            if re.fullmatch(r"7[/-]11", match.group()) and not re.search(
                    r"(?:dia|fecha|para el|pagar el|pago el)\s*$", normalized[max(0,match.start()-25):match.start()]):
                return  # La tienda 7-11 no es una fecha de pago.

            near_left = max(0, match.start() - 55)
            near_right = min(len(normalized), match.end() + 55)
            near_context = normalized[near_left:near_right]
            payment_context = bool(re.search(
                r"\b(?:pago|pagar|pague|page|deposit|transfer|abono|"
                r"convenio|compromiso|queda|quedamos|acuerdo|liquid|"
                r"cantidad|monto|pesos|confirm)\w*\b", near_context))
            if not payment_context and re.search(r'\b(?:ponerlo|ponemos|quedamos)\b',near_context):
                payment_context=bool(re.search(r'\b(?:pago|pagar|convenio)\b',normalized[max(0,match.start()-240):match.end()]))
            if not payment_context:
                # «Este pago le pido de favor si lo puede realizar a más
                # tardar para el día 8» conserva su antecedente explícito.
                payment_context = bool(re.search(r'\b(?:este|ese|el|su) pago\b[^.!?]{0,125}$',
                    normalized[max(0,match.start()-145):match.start()])
                    and not re.search(r'\b(?:comprobante|whatsapp|telefono|hora)\b',
                        normalized[max(0,match.start()-100):match.start()]))
            inability_context = bool(re.search(
                r"\b(?:no\s+(?:tengo|puedo|voy|podre|podria)\b.{0,24}(?:pagar|pago)|"
                r"sin\s+dinero|no\s+hay\s+dinero)\b", near_context))
            incidental_date = bool(re.search(
                r"\b(?:vence|vencimiento|fecha\s+limite|estado\s+de\s+cuenta|corte)\b",
                near_context)) and not bool(re.search(
                r"\b(?:pago|pagar|depositar|convenio|compromiso|queda|quedamos|confirm)\w*\b.{0,30}" + re.escape(match.group(0)),
                near_context))
            # v3.5.8: una fecha de visita/diligencia/recuperación NO es promesa de pago.
            visit_context = bool(re.search(
                r"\b(?:visita|domicilio|domiciliaria|diligencia|licenciad[oa]s?|abogad[oa]s?|"
                r"recuperacion|recuperar|bienes|muebles|folio\s+de\s+la\s+negativa|negativa\s+de\s+pago)\b",
                near_context))
            payment_context = payment_context and not inability_context and not incidental_date and not visit_context
            acceptance_context = bool(re.search(
                r"\b(?:esta bien|de acuerdo|correcto|si|sale|va|"
                r"queda|quedamos|confirm\w*)\b",
                context,
            ))

            # Una fecha solo es utilizable si la propia llamada la vincula
            # con pago/convenio/compromiso. Fechas incidentales no se convierten
            # en promesas de pago.
            if not payment_context:
                return
            score = match.start() + len(normalized) * 2
            if acceptance_context:
                score += len(normalized)
            evidence = normalized[max(0, match.start()-55):min(len(normalized), match.end()+55)].strip()
            candidates.append((score, match.start(), candidate, match.group(0).strip(), evidence))

        # pasado mañana antes que mañana para evitar solapamiento.
        for m in re.finditer(r"\bpasado\s+manana\b", normalized):
            add_candidate(m, base + timedelta(days=2))

        for m in re.finditer(r"(?<!pasado\s)\bmanana\b", normalized):
            add_candidate(m, base + timedelta(days=1))

        for m in re.finditer(r"\bhoy\b", normalized):
            if re.match(r"\s+me confirmaron\b",normalized[m.end():]):
                continue
            add_candidate(m, base)

        # 17 de agosto / 17 agosto / 17 de agosto de 2026
        month_pattern = (
            r"\b([0-3]?\d)\s+(?:de\s+)?"
            r"(enero|febrero|marzo|abril|mayo|junio|julio|agosto|"
            r"septiembre|setiembre|octubre|noviembre|diciembre)"
            r"(?:\s+(?:de\s+)?(\d{4}))?\b"
        )
        for m in re.finditer(month_pattern, normalized):
            day = int(m.group(1))
            month = months[m.group(2)]
            year = int(m.group(3)) if m.group(3) else base.year
            try:
                candidate = date(year, month, day)
                if not m.group(3) and candidate < base - timedelta(days=31):
                    candidate = date(year + 1, month, day)
                add_candidate(m, candidate)
            except ValueError:
                pass

        # «Confirmo el pago el día 24» es una fecha; no se exige que el
        # interlocutor repita el nombre del mes en cada confirmación.
        for m in re.finditer(r"\b(?:el dia|para el dia|antes del dia|al dia|antes del|del dia|dia)\s+([0-3]?\d)\b(?!\s*[/:-])", normalized):
            if re.match(r"\s+de\s+(?:"+'|'.join(months)+r")\b", normalized[m.end():]):
                continue  # La fecha completa ya se evaluó arriba.
            try:
                add_candidate(m,date(base.year,base.month,int(m[1])))
            except ValueError:
                pass

        day_names = {"uno":1, "dos":2, "tres":3, "cuatro":4, "cinco":5, "seis":6,
                     "siete":7, "ocho":8, "nueve":9, "diez":10, "once":11, "doce":12,
                     "trece":13, "catorce":14, "quince":15, "dieciseis":16, "diecisiete":17,
                     "dieciocho":18, "diecinueve":19, "veinte":20, "veintiuno":21,
                     "veintidos":22, "veintitres":23, "veinticuatro":24, "veinticinco":25,
                     "veintiseis":26, "veintisiete":27, "veintiocho":28, "veintinueve":29,
                     "treinta":30, "treinta y uno":31}
        for m in re.finditer(r"\b("+"|".join(sorted(day_names, key=len, reverse=True))+
                             r")\s+de\s+("+"|".join(months)+r")\b", normalized):
            try:
                candidate = date(base.year, months[m[2]], day_names[m[1]])
                if candidate < base - timedelta(days=31):
                    candidate = candidate.replace(year=base.year+1)
                add_candidate(m, candidate)
            except ValueError:
                pass

        # dd/mm/yyyy, dd-mm-yyyy, dd/mm, dd-mm
        numeric_pattern = (
            r"\b([0-3]?\d)[/-]([01]?\d)(?:[/-](\d{2,4}))?\b"
        )
        for m in re.finditer(numeric_pattern, normalized):
            prefix=normalized[max(0,m.start()-25):m.start()]
            if not m.group(3) and '-' in m.group() and re.search(r'\bdia\s*$',prefix):
                continue  # «Día 7-8» no crea un vencimiento en agosto del próximo año.
            day = int(m.group(1))
            month = int(m.group(2))
            year_text = m.group(3)
            year = base.year
            if year_text:
                year = int(year_text)
                if year < 100:
                    year += 2000
            try:
                candidate = date(year, month, day)
                if not year_text and candidate < base - timedelta(days=31):
                    candidate = date(year + 1, month, day)
                add_candidate(m, candidate)
            except ValueError:
                pass

        weekday_pattern = (
            r"\b(?:el\s+|este\s+|proximo\s+)?"
            r"(lunes|martes|miercoles|jueves|viernes|sabado|domingo)\b"
        )
        for m in re.finditer(weekday_pattern, normalized):
            target = weekdays[m.group(1)]
            delta = (target - base.weekday()) % 7
            if delta == 0 and "proximo" in m.group(0):
                delta = 7
            add_candidate(m, base + timedelta(days=delta))

        if not candidates:
            return None

        # Mayor score = contexto de compromiso más fuerte y mención más tardía.
        candidates.sort(key=lambda item: (item[0], item[1]))
        selected = candidates[-1]
        return {"date": selected[2], "text": selected[3], "evidence": selected[4]} if _details else selected[2]

    @classmethod
    def _extract_payment_promise_date_details(cls, text, call_date_value=None):
        """Devuelve fecha + evidencia textual; nunca crea evidencia desde Excel."""
        return cls._extract_payment_promise_date(text, call_date_value, _details=True) or {
            "date": None, "text": "", "evidence": ""}

    # Tabla 04_Moras_Cortes contrastada con el manual operativo recibido (portada 2.0).
    # Bradescard conserva Asignación y Vencimiento; solo se deriva Fecha de Pago.
    CUT_PAYMENT_DAY = {3: 26, 5: 28, 8: 1, 10: 3, 11: 4, 15: 8, 19: 12, 20: 13, 23: 16, 25: 18, 28: 21}

    @classmethod
    def _extract_cut_from_context(cls, context: Dict) -> Optional[int]:
        # v3.6.16: Corte explícito del Excel tiene prioridad. Campaña queda
        # únicamente como compatibilidad con relaciones anteriores.
        raw_cut = str(context.get("corte") or "").strip()
        m = re.search(r"\b(3|5|8|10|11|15|19|20|23|25|28)\b", raw_cut)
        if m:
            return int(m.group(1))
        raw = str(context.get("campana") or "")
        m = re.search(r"\bCORTE\s*(3|5|8|10|11|15|19|20|23|25|28)\b", raw, re.I)
        return int(m.group(1)) if m else None

    @classmethod
    def _calculate_payment_date_from_cut(cls, context: Dict):
        cut = cls._extract_cut_from_context(context)
        day = cls.CUT_PAYMENT_DAY.get(cut)
        if not day:
            return cut, None
        call_dt = cls._parse_context_date(context.get("fecha"))
        assignment_dt = cls._parse_context_date(context.get("fecha_asignacion"))
        base = call_dt or assignment_dt
        if base is None:
            return cut, None
        from calendar import monthrange
        year, month = base.year, base.month
        # La tabla da el día de pago del periodo gestionado. No desplazarlo
        # automáticamente al mes siguiente por ser menor al número de corte.
        try:
            return cut, date(year, month, min(day, monthrange(year, month)[1]))
        except Exception:
            return cut, None

    @classmethod
    @evaluation_cache
    def calculate_basic_compliance(
        cls,
        text: str,
        operational_context: Optional[Dict] = None,
        *, _learned_attempt: Optional[Dict] = None, _learned_facts: Optional[Dict] = None,
    ) -> Dict:
        """
        Motor de calidad y cumplimiento basado en el Manual Operativo
        Speech Analytics Bradescard v2.

        El contexto operacional puede contener:
        - estatus_grabacion
        - fecha_asignacion
        - vencimiento
        - asignacion
        - fecha
        - gestor
        - supervisor

        La función conserva compatibilidad con llamadas anteriores donde
        solo se enviaba el texto.
        """

        context = dict(operational_context or {})
        normalized = cls._normalize_for_analysis(text)

        def norm(value) -> str:
            return cls._normalize_for_analysis(str(value or ""))

        def any_of(patterns, source: Optional[str] = None) -> bool:
            haystack = normalized if source is None else norm(source)
            return any(norm(pattern) in haystack for pattern in patterns)

        def add_penalty(
            penalty_id: str,
            category: str,
            reason: str,
            points: int,
            invalidates: bool = False,
            rule_ids: Optional[List[str]] = None,
        ) -> None:
            nonlocal penalty_total
            entry = {
                "id": penalty_id,
                "category": category,
                "reason": reason,
                "points": int(points),
                "invalidates": bool(invalidates),
                "rule_ids": list(rule_ids or []),
            }
            if not any(p["id"] == penalty_id for p in penalties):
                penalties.append(entry)
                penalty_total += abs(int(points))
                if invalidates:
                    critical_failures.append(entry)

        # ---------------------------------------------------------
        # CONTEXTO EXCEL / OPERATIVO
        # ---------------------------------------------------------
        excel_status = re.sub(r"\s+", " ", str(context.get("estatus_grabacion") or "").strip().upper().replace("_", " ").replace("-", " "))
        canonical_excel_status = "MENSAJE CON FAMILIAR" if re.fullmatch(r"RECADO\s*REF\s*[12]", excel_status) else excel_status
        assignment = str(context.get("asignacion") or "").strip().upper()
        assignment_date = context.get("fecha_asignacion")
        limit_date = None
        due_date = context.get("vencimiento")
        call_date = context.get("fecha")
        campaign = context.get("campana")
        cut_applied, calculated_payment_date = cls._calculate_payment_date_from_cut(context)

        parsed_call_date = cls._parse_context_date(call_date)
        parsed_limit_date = calculated_payment_date
        parsed_due_date = cls._parse_context_date(due_date)
        promise_date_details = cls._extract_payment_promise_date_details(text, call_date)
        promise_date = promise_date_details.get("date")
        promise_date_text = promise_date_details.get("text") or ""
        promise_date_evidence = promise_date_details.get("evidence") or ""

        assignment_norm = (
            assignment.replace(" ", "")
            .replace("_", "")
            .replace("-", "")
        )

        # Homologa las moras usadas por el manual.
        mora_aliases = {
            "1": "1PV",
            "MORA1": "1PV",
            "1PV": "1PV",
            "1FLP": "1FLP",
            "1-FLP": "1FLP",
            "MORA1FLP": "1FLP",
            "2": "2PV",
            "MORA2": "2PV",
            "2PV": "2PV",
            "3": "3PV",
            "MORA3": "3PV",
            "3PV": "3PV",
            "3HN": "3HN",
            "4": "4PV",
            "4PV": "4PV",
            "5": "5PV",
            "5PV": "5PV",
            "6": "6PV",
            "6PV": "6PV",
            "C1": "C1",
            "C2": "C2",
            "C3": "C3",
            "C4": "C4",
            "B": "B",
            "A": "A",
        }
        mora = mora_aliases.get(assignment_norm, assignment)
        mora_policy = payment_policy(mora, parsed_call_date, parsed_due_date)
        if not mora_policy["uses_cut"] and mora in LIQUIDATION_MORAS:
            cut_applied, calculated_payment_date, parsed_limit_date = None, None, None

        # ---------------------------------------------------------
        # DETECCIÓN DE INTERLOCUTOR / ESTATUS
        # ---------------------------------------------------------
        segments = context.get("_segments") or []
        from app.services.death_followup_evidence import death_followup
        death_followup_validation=death_followup(text,segments)
        from app.services.dialogue_evaluation import scan_dialogue, pending_status, full_payment_refusal
        dialogue = scan_dialogue(text, segments)
        unknown_debtor = unknown_debtor_statement(text, segments)
        unknown_response = unknown_recipient_response(text, segments)
        contradictory_contact_response = unknown_response.get('method')=='RESPUESTAS_CONTRADICTORIAS'
        if not unknown_response['confirmed'] and not contradictory_contact_response:
            from app.services.arco_context_evidence import wrong_number_reply
            unknown_response = wrong_number_reply(text,segments)
        if not unknown_response['confirmed'] and not contradictory_contact_response:
            from app.services.arco_context_evidence import positive_knowledge_denial
            unknown_response = positive_knowledge_denial(text,segments)
        if not unknown_response['confirmed'] and not contradictory_contact_response:
            from app.services.arco_dialogue_evidence import listed_knowledge_denial
            unknown_response = listed_knowledge_denial(text,segments)
        if not unknown_response['confirmed'] and not contradictory_contact_response:
            from app.services.contact_dialogue_resolution import expanded_unknown_response
            unknown_response = expanded_unknown_response(text,segments)
        unknown_debtor = unknown_debtor or unknown_response['confirmed']

        recado_assessment = assess_recado(text, context.get("_segments") or [])
        confirmed_recado = context.get('_recado_acceptance_validation') or {}
        if confirmed_recado.get('valid'):
            recado_assessment['acceptance'].append({
                'text': ('El usuario confirmó la entrega del recado y del contacto para el titular.'
                         if confirmed_recado.get('message_delivered')
                         else 'El usuario confirmó que el interlocutor acepta transmitir el recado.'),
                'source': confirmed_recado['record']['source'],
                'speaker_role': 'TERCERO', 'start': None, 'end': None})
            if confirmed_recado.get('message_delivered'):
                recado_assessment['message'] = [{'text': confirmed_recado['record']['message_description'],
                    'source': confirmed_recado['record']['source'], 'speaker_role': 'GESTOR',
                    'start': None, 'end': None}]
        confirmed_family=context.get('_family_contact_validation') or {}
        if confirmed_family.get('valid'):
            recado_assessment['family'].append({'text':'Parentesco confirmado explícitamente por el usuario.',
                'phrase':'familiar confirmado por usuario: '+confirmed_family['relationship'].lower(),
                'source':'EXPLICIT_USER_FAMILY_CONFIRMATION','speaker_role':'NO DETERMINADO','start':None,'end':None})
        from app.services.definitive_rejection import explicit_message_refusal
        message_refusal_validation = explicit_message_refusal(text,segments,recado_assessment['acceptance'])
        family = bool(recado_assessment["family"])
        spouse = any(re.search(r"\b(?:espos[oa]|marido|mujer)\b", e["phrase"])
                     for e in recado_assessment["family"])
        third_party = recipient_statement(text, segments,
            r"\b(?:soy (?:su )?(?:companero|companera|vecino|vecina|amigo|amiga|conocido|conocida|encargado de la casa|encargada de la casa)|es mi amig[oa]|vivimos aqui juntos|es nuestro proveedor|lo conoci en una fiesta)\b")
        third_party = third_party or bool(recado_assessment.get('third_party_relationships'))
        work_contact = bool(recado_assessment.get('work_relationships')) or recipient_statement(text, segments,
            r"\b(?:soy (?:su )?compan(er[oa]) de trabajo|(?:es|era) mi (?:trabajador|trabajadora|empleado|empleada)|trabaja (?:conmigo|para mi)|(?:yo )?trabajo con (?:el|ella)|ya no trabaja con nosotros)\b")
        titular = recipient_statement(text, segments,
            r"\b(?:soy yo|(?:si )?soy (?:el |la )?titular|habla (?:el |la )titular)\b")
        contact_confirmation = holder_confirmation(text, segments)
        titular = titular or contact_confirmation["confirmed"]
        recovered_context=context.get('_context_audio_validation') or {}
        if (recovered_context.get('valid')and recovered_context.get('holder')
                and not titular and not(family or third_party or work_contact or unknown_debtor)):
            titular=True
            contact_confirmation={'confirmed':True,'method':'IDENTIFICACION_CORROBORADA_EN_DOS_RELECTURAS_LOCALES',
                'evidence':' / '.join(e['texts'][0]for e in recovered_context['evidence']if e['purpose']=='holder'),
                'speaker_role':'NO DETERMINADO','human_verified':False,'source':'LOCAL_AUDIO_CONTEXT'}
        from app.services.contact_dialogue_resolution import declared_intermediary
        declared_contact=declared_intermediary(text,segments)
        if declared_contact['confirmed']:
            titular=False;third_party=True
            contact_confirmation={'confirmed':False,'method':'RESPUESTA_EXPLICITA_DE_INTERMEDIARIO','evidence':declared_contact['evidence']}
        associate_confirmation = associate_relationship(text, segments)
        third_party = third_party or (not titular and associate_confirmation['confirmed'])
        from app.services.arco_context_evidence import positive_knowledge_denial
        contact_denial = unknown_debtor_statement(text,segments) or positive_knowledge_denial(text,segments,ignore_relationships=True)['confirmed']
        receiver_only = bool(declared_contact.get('confirmed')
            and declared_contact.get('method') in {'OBJETO_EXPLICITO_DE_LA_LLAMADA','PERSONA_QUE_DEJO_REFERENCIA','REFERENCIA_DE_PERSONA_AUSENTE','LOCALIZACION_INICIAL_DE_PERSONA_DISTINTA'}
            and not(family or work_contact or recado_assessment.get('third_party_relationships')
                    or associate_confirmation.get('confirmed')))
        contact_conflict = bool(contact_denial and (family or work_contact or titular
            or (third_party and not receiver_only)))
        contact_conflict_validation = {'review_required':contact_conflict,
            'reason':'Hay respuestas contradictorias sobre conocer al titular; no se confirma una omisión ARCO ni la identidad.' if contact_conflict else '',
            'method':'CONOCIMIENTO_Y_DESCONOCIMIENTO_EN_CONVERSACION' if contact_conflict else 'SIN_CONTRADICCION_DETECTADA'}
        if contact_conflict:unknown_debtor=False
        # La ausencia declarada confirma un tercero, no su parentesco. Una
        # entrega posterior al titular prevalece sobre esa respuesta inicial.
        intermediary_response = bool(not titular and recipient_statement(text, segments,
            r"^(?:(?:no|bueno|pues)[, ]+)?(?:(?:el|ella) )?(?:(?:por|en) (?:el|este|ese) momento[, ]+)?"
            r"(?:no se encuentra(?: aqui| en casa| en este momento)?|"
            r"no esta(?: aqui| en casa| ahorita| por el momento)?|no (?:llega|ha llegado)|esta trabajando)[.!]?$"))
        message_for_named_person = bool(not titular and recado_assessment['acceptance'] and agent_statement(
            text,segments,r'\b(?:el senor|al senor|la senora|la senorita|el titular|la titular|el caballero)\b[^.!?]{0,85}'
            r'\b(?:se pueda comunicar|se comunique|se comuniquen|se tiene que comunicar|se debe(?: de)? comunicar|pueda comunicarse|se contacte|se ponga en contacto|se pueda poner en contacto|se puede poner en contacto|contactarse)\b'))
        from app.services.message_dialogue_evidence import accepted_callback_request
        accepted_return_request = accepted_callback_request(text,segments,recado_assessment['acceptance'])
        message_for_named_person = message_for_named_person or bool(accepted_return_request)
        from app.services.message_dialogue_evidence import recipient_relay_with_callback
        message_for_named_person = message_for_named_person or bool(not titular and recipient_relay_with_callback(text,segments,recado_assessment['acceptance']))
        from app.services.message_dialogue_evidence import delivered_intermediary_message
        received_intermediary_message = delivered_intermediary_message(text,segments,recado_assessment['acceptance'])
        message_for_named_person = message_for_named_person or bool(not titular and received_intermediary_message)
        intermediary_response = intermediary_response or message_for_named_person or bool(
            not titular and recado_assessment['acceptance'] and (recado_assessment.get('directed_messages')
                or any(e.get('relay_purpose_confirmed') for e in recado_assessment['acceptance'])))
        third_party = third_party or intermediary_response

        if unknown_debtor:
            contact_type = "NO CONOCEN A DEUDOR"
            detected_status = "NO CONOCEN A DEUDOR"
        elif family:
            contact_type = "TERCERO / FAMILIAR"
            detected_status = ""
        elif work_contact:
            contact_type = "TERCERO / TRABAJO"
            detected_status = ""
        elif third_party:
            contact_type = "TERCERO"
            detected_status = ""
        elif titular:
            contact_type = "TITULAR"
            detected_status = ""
        else:
            contact_type = "CONTACTO NO DETERMINADO"
            detected_status = ""

        if death_followup_validation['valid'] and contact_type=='CONTACTO NO DETERMINADO':
            contact_type='TERCERO';third_party=True
        if contact_type=='CONTACTO NO DETERMINADO':
            from app.services.contact_evidence_graph import unresolved_contact_details
            contact_confirmation.update(unresolved_contact_details(text,segments))
        relationship = ""
        if spouse:
            relationship = "ESPOSO/A"
        elif family:
            relationship = "FAMILIAR"
        elif work_contact:
            relationship = "TRABAJO"
        elif third_party:
            relationship = "TERCERO"

        # ---------------------------------------------------------
        # SEÑALES GENERALES DEL MANUAL
        # ---------------------------------------------------------
        # Identificación del despacho MRS.
        # Regla v3.4.3: normaliza siglas con puntos/espacios y acepta MR cuando
        # aparece en un contexto inequívoco de identificación del despacho.
        # Ejemplo obligatorio: "corporativo M.R.E." -> CUMPLE.
        mrs_compact = re.sub(r"[^a-z0-9ñ]+", " ", normalized).strip()

        # Colapsa variantes de siglas que Whisper puede separar con puntos o
        # espacios: M.R.E. -> mre, M.R.S. -> mrs, M R S -> mrs.
        mrs_initialism_text = re.sub(
            r"\bm\s*[\.\-_ ]*\s*r\s*[\.\-_ ]*\s*([se])\b",
            lambda m: "mr" + m.group(1),
            normalized,
        )
        # Reconoce siglas adicionales del despacho pronunciadas letra por letra.
        # SMRS / S.M.R.S. / S M R S y SRM / S.R.M. / S R M.
        mrs_initialism_text = re.sub(
            r"\bs\s*[\.\-_ ]*\s*m\s*[\.\-_ ]*\s*r\s*[\.\-_ ]*\s*s\b",
            "smrs", mrs_initialism_text,
        )
        mrs_initialism_text = re.sub(
            r"\bs\s*[\.\-_ ]*\s*r\s*[\.\-_ ]*\s*m\b",
            "srm", mrs_initialism_text,
        )
        mrs_initialism_text = re.sub(r"[^a-z0-9ñ]+", " ", mrs_initialism_text).strip()

        mrs_known_variant = bool(re.search(
            r"\b(?:mrs|smrs|srm|mre|mrse|mrese|mres|mdrs|marrese|merrese|emere?se|mrc)\b",
            mrs_initialism_text,
        ))

        # Contextos que hacen inequívoca la referencia al despacho. MR solo
        # cuenta cuando está ligado a uno de estos contextos; no se acepta MR
        # aislado en cualquier parte de la conversación.
        mrs_context_pattern = (
            r"(?:corporativo(?:\s+juridico)?|despacho|juridico|consultor(?:es)?|consultoria|"
            r"le\s+habl(?:o|amos)|habl(?:o|amos)|le\s+llam(?:o|amos)|llam(?:o|amos)|"
            r"somos|por\s+parte\s+de)"
        )
        mr_token_pattern = r"mr[a-z0-9ñ]*"
        mrs_mr_context_variant = bool(
            re.search(
                rf"\b{mrs_context_pattern}\b.{{0,60}}\b{mr_token_pattern}\b",
                mrs_initialism_text,
            )
            or re.search(
                rf"\b{mr_token_pattern}\b.{{0,60}}\b(?:corporativo|despacho|juridico|consultores?|consultoria)\b",
                mrs_initialism_text,
            )
        )
        mrs_smr_context_variant = bool(re.search(
            r"\b(?:consultor(?:es)?|despacho|juridico|corporativo)\s+(?:de\s+)?smr\b",
            mrs_initialism_text))

        # Formas explícitas completas también son válidas. Para MR simple se
        # exige el contexto anterior.
        company_aliases = company_alias_evidence(text, segments)
        identifies_mrs_explicit = mrs_known_variant
        identifies_mrs_asr = bool(mrs_known_variant or mrs_mr_context_variant or mrs_smr_context_variant or company_aliases)
        identifies_mrs = bool(identifies_mrs_explicit or mrs_mr_context_variant or mrs_smr_context_variant or company_aliases)
        mrs_asr_variant = mrs_known_variant
        mrs_presentation_context = bool(re.search(mrs_context_pattern, mrs_initialism_text))

        represents_bradescard = any_of([
            "en representacion de bradescard",
            "en representacion al banco de bradescard",
            "en representacion a bradescard",
            "representamos a bradescard",
            "de parte de bradescard",
            "en representacion",
        ])
        false_bradescard_identity = any_of([
            "habla bradescard",
            "soy de bradescard",
            "llamo de bradescard",
            "le llamo de bradescard",
        ])
        advisor_name = any_of([
            "mi nombre es",
            "le atiende",
            "le saluda",
            "su servidor",
            "su servidora",
        ])

        asks_person = any_of([
            "puedo comunicar",
            "puede comunicar",
            "me comunica",
            "se encuentra",
            "hablo con",
            "tengo el gusto",
        ])
        relationship_validation = relationship != "" or any_of([
            "con quien tengo el gusto",
            "con quien tuve el gusto",
            "que parentesco",
            "es familiar",
            "es conocido",
            "es conocida",
        ])

        callback = any_of([
            "que se comunique",
            "se contacte",
            "se ponga en contacto",
            "se pueda poner en contacto",
            "se pueda comunicar",
            "pueda comunicarse",
            "comunicarse con",
            "marque al",
            "llame al",
            "numero de telefono",
            "telefono",
        ])
        leaves_message = any_of([
            "dejar un recado",
            "le puedo dejar un recado",
            "le dejo el recado",
            "recado",
            "mensaje",
            "mensajito",
        ])

        # RECADO REF1/REF2: análisis contextual del destinatario del recado.
        # "soy yo" puede responder a la identificación del REFERENTE, no del titular.
        # Select the observed workflow before comparing the spreadsheet label.
        # A mislabeled holder must not become an unconfirmed family recado.
        recado_expected = bool(family)
        recado_applies = bool(family)
        recado_family_evidence = [e["phrase"] for e in recado_assessment["family"]]
        # Distinguir "no vive aquí" de "no conozco"; el primero no niega parentesco.
        recado_unknown_explicit = unknown_debtor_statement(text, segments)
        # Negativas explícitas a tomar/transmitir el mensaje: no equivalen a recado válido.
        recado_refusal = bool(re.search(
            r"\b(?:yo tampoco voy a andar|no voy a andar)\b.{0,50}\b(?:buscando|pasando|mensaje)|"
            r"\b(?:no tengo (?:con que|donde) (?:anotar|apuntar)|no puedo anotar|"
            r"no tengo como anotarlo|no me interesa recibir el recado)\b",
            normalized,
        ))
        recado_declines = bool(re.search(
            r"\b(?:no (?:le|se) (?:voy a|puedo|quiero) (?:dar|pasar|mandar) (?:el )?(?:recado|mensaje)|"
            r"no soy (?:su )?mensajer[oa]|no tengo (?:como|forma de) (?:contactarl[oa]|avisarl[oa]))\b", normalized))
        recado_transmitted = bool(re.search(
            r"\b(?:le (?:voy a|puedo) (?:pasar|dar|mandar|hacer llegar) (?:el )?(?:recado|mensaje)|"
            r"(?:le|se lo) (?:comento|aviso|envio|mando|digo)|"
            r"en cuanto (?:lo|la) vea le (?:comento|digo|aviso)|"
            r"(?:diga(?:le)?|indiquele|mencionele|comentele|avis(?:e|ele)) (?:por favor )?que|"
            r"(?:le puedo dejar|le dejo|le voy a dejar|le voy a dictar) (?:un |el )?(?:numero|recado|mensaje)|"
            r"(?:le dejare|le estaria dejando|le estare dejando) (?:un |el )?(?:numero|recado|mensaje)|"
            r"(?:le menciona que|le mencion[eo] que|es un numero para (?:que|aquellos)|"
            r"(?:indiquele|digale|mencionele) (?:a|al|a la) ))\b", normalized))
        recado_transmitted=recado_transmitted or any(
            e.get('method') in {'REPETICION_NUMERO_CONTACTO_SOLICITADA','ACEPTA_INFORMACION_Y_RECIBE_CONTACTO',
                               'SOLICITA_DICTADO_TRAS_ESPERA_CON_CONTACTO_COMPLETO'}
            for e in recado_assessment['acceptance'])
        recado_transmitted = recado_transmitted or bool(recado_assessment.get('directed_messages')) or message_for_named_person
        recado_transmitted = recado_transmitted or any(e.get('relay_purpose_confirmed') for e in recado_assessment['acceptance'])
        recado_transmitted = recado_transmitted or bool(
            confirmed_recado.get('valid') and confirmed_recado.get('message_delivered'))
        if confirmed_recado.get('valid'):
            callback_message = directed_callback_message(text, segments)
            if callback_message:
                recado_assessment['message'] = callback_message
                recado_transmitted = True
        if contact_type=='NO CONOCEN A DEUDOR':
            message_refusal_validation = {'confirmed':False,'evidence':[],'reason':'El recado no aplica a quien desconoce al titular.'}
        # Un rechazo explícito bloquea la aprobación aunque el gestor haya dictado un número.
        # "Le puedo dejar" es una solicitud del gestor, NO prueba aceptación del interlocutor.
        # Si el texto carece de confirmación, se conserva REVISAR (no se fabrica una aprobación).
        from app.services.message_contact_evidence import unfinished_callback_offer
        message_delivery_validation = (unfinished_callback_offer(text, segments)
            if contact_type not in {'TITULAR','NO CONOCEN A DEUDOR'} and (leaves_message or recado_expected or recado_assessment['acceptance'])
            else {'review_required':False,'reason':'','evidence':[]})
        if confirmed_recado.get('valid') and confirmed_recado.get('callback_delivered'):
            message_delivery_validation = {'review_required':False,'reason':'Contacto confirmado por usuario.','evidence':[]}
        recado_recibido_explicito = bool(recado_assessment["acceptance"])
        recado_refusal = bool(recado_refusal or recado_assessment["refusal"])
        # La pregunta de si puede anotar no demuestra que se dictó un mensaje.
        recado_callback = bool(re.search(
            r"\b(?:se contacte|se ponga en contacto|se pueda poner en contacto|se puede poner en contacto|contactarse|que (?:se comuniquen?|(?:nos |me )?(?:llame|marque))|"
            r"(?:se|pueda) comunicar con nosotros|se comunique (?:inmediatamente |a la brevedad )?(?:al|con nosotros)|puede comunicarse|"
            r"(?:me|nos) (?:pued[ae]|podria|podia|pudiera) (?:regalar|regresar) (?:una? |la )?llamada|"
            r"numero (?:telefonico|de telefonico|de telefono|de contacto|de atencion))\b",
            normalized))
        recado_callback = recado_callback or bool(recado_assessment.get('directed_messages'))
        from app.services.message_dialogue_evidence import callback_modal_instruction
        recado_callback = recado_callback or bool(callback_modal_instruction(text,segments))
        from app.services.message_exchange import polite_return_request
        polite_return=polite_return_request(text,segments)
        if polite_return:
            recado_callback=True;recado_transmitted=True
            recado_assessment['polite_return_request']=polite_return
        from app.services.recado_receipt_resolution import expanded_return_instruction
        expanded_return=expanded_return_instruction(text,segments)
        recado_callback=recado_callback or bool(expanded_return)
        if expanded_return and recado_recibido_explicito:
            from app.services.message_dialogue_evidence import callback_available
            recado_transmitted=recado_transmitted or callback_available(text,segments)
        recado_callback = recado_callback or bool(re.search(
            r'\bque (?:le )?(?:marque|llame) (?:a |al |a ese |ese |a este |este )?(?:numero|telefono)\b', normalized))
        recado_callback = recado_callback or bool(
            confirmed_recado.get('valid') and confirmed_recado.get('callback_delivered'))
        from app.services.status_message_evidence import return_purpose
        from app.services.message_dialogue_evidence import callback_available
        traced_return = return_purpose(text,segments)
        # Combinar los hechos ya validados, no una lista parcial de nombres
        # de extractores: recepción + propósito de retorno + contacto dado.
        # Se conservan rechazo, entrega inconclusa y todos los bloqueos aparte.
        directed_receipt=bool(recado_assessment['acceptance'])
        if traced_return and directed_receipt and callback_available(text,segments):
            recado_callback = True
            recado_transmitted = True
            recado_assessment['return_purpose'] = traced_return
        from app.services.message_workflow import directed_notification
        directed_notice=directed_notification(text,segments)
        if directed_notice:
            recado_callback=True;recado_transmitted=True
            recado_assessment['directed_notification']=directed_notice
        from app.services.message_workflow import workflow_validation
        recovered_callback=(context.get('_context_audio_validation')or{})
        if recovered_callback.get('valid')and recovered_callback.get('message_receipt')and not message_refusal_validation.get('confirmed'):
            recado_assessment['acceptance'].append(recovered_callback['message_receipt'])
            recado_recibido_explicito=True

        from app.services.message_dialogue_evidence import negated_return_only
        if (recovered_callback.get('valid')and recovered_callback.get('callback')
                and recado_assessment['acceptance'] and (recado_transmitted or leaves_message)
                and not message_refusal_validation.get('confirmed')and not negated_return_only(text)):
            recado_callback=True
            message_delivery_validation={'review_required':False,
                'reason':'Contacto corroborado por dos relecturas locales del mismo audio; se conserva el ASR original.',
                'evidence':[e for e in recovered_callback['evidence']if e['purpose']=='callback']}
        message_workflow_validation=workflow_validation(text,segments,recado_assessment,
            recado_callback and (recado_transmitted or leaves_message),
            message_refusal_validation,message_delivery_validation,confirmed_recado,recovered_callback)
        # La imposibilidad temporal o un aviso condicionado a encontrar al
        # titular no sustituyen el resultado final de recepción.
        recado_refusal=recado_declines=message_refusal_validation.get('confirmed',False)
        if recado_refusal:
            # Un tercero no está obligado a recibir un mensaje; no cobrar al
            # gestor una etapa que el interlocutor rechazó expresamente.
            # La negativa no dispensa identificación, trato ni privacidad.
            message_delivery_validation={'review_required':False,
                'reason':'El tercero rechazó expresamente el recado; el contacto no es exigible.',
                'evidence':message_refusal_validation.get('evidence')or[]}
        recado_real=message_workflow_validation['complete']
        # Criterio 8: el tercero recibe el recado, pero manifiesta que no
        # puede contactar al titular. El estatus sigue siendo RECADO, sin
        # inventar un número de retorno ni la transmisión efectiva.
        no_puede_transmitir_recado=bool(
            not recado_real and message_workflow_validation['recipient_accepted']
            and message_workflow_validation['directed_body']
            and not message_workflow_validation['final_refusal']
            and recipient_statement(text,segments,
                r'\b(?:no (?:tengo|tenemos) (?:como|forma|manera|modo) de '
                r'(?:contactarl[oa]|contactar|avisarl[oa]|avisar|localizarl[oa]|localizar|'
                r'comunicarme|comunicarnos|comunicarme con|comunicarnos con)|'
                r'no (?:puedo|podemos) (?:contactarl[oa]|contactar|avisarl[oa]|avisar|'
                r'localizarl[oa]|localizar|comunicarme|comunicarnos))\b'))
        # Regla 146 confirmada: un RECADO aceptado y dirigido no se invalida
        # por omisión del teléfono de retorno; se descuentan 15 puntos.
        # Distinto caso: el gestor SÍ ofrece/dicta un número, pero el ASR
        # no permite corroborarlo. Esa ambigüedad conserva revisión.
        from app.services.message_contact_evidence import unfinished_callback_offer
        pending_callback=unfinished_callback_offer(text,segments)
        callback_offer_unverified=bool(pending_callback['review_required']
            and not message_workflow_validation['callback_available']
            and not (confirmed_recado.get('valid') and confirmed_recado.get('callback_delivered')))
        recado_sin_contacto_confirmado=bool(
            message_workflow_validation['recipient_accepted']
            and message_workflow_validation['directed_body']
            and not message_workflow_validation['callback_available']
            and not message_workflow_validation['final_refusal']
            and not (confirmed_recado.get('valid') and confirmed_recado.get('callback_delivered'))
            and not callback_offer_unverified
            and not re.search(r'\b(?:numero|telefono|contacto)\b[^.!?]{0,40}\d{3,}',normalized))
        recado_estatus_acreditado=bool(
            recado_real or no_puede_transmitir_recado or recado_sin_contacto_confirmado
            or message_workflow_validation.get('message_received'))
        message_workflow_validation['recado_aceptado_sin_poder_transmitir']=no_puede_transmitir_recado
        message_workflow_validation['recado_sin_contacto_confirmado']=recado_sin_contacto_confirmado
        message_workflow_validation['contacto_ofrecido_no_verificable']=callback_offer_unverified
        if recado_sin_contacto_confirmado:
            message_delivery_validation={
                'review_required':False,
                'reason':'Recado aceptado sin teléfono de retorno: falta acreditada; deducir 15 puntos, no bloquear aprobación.',
                'evidence':message_workflow_validation['events'],
                'deduction_code':'PEN_RECADO_SIN_CONTACTO_RETORNO'}
        elif (contact_type!='TITULAR' and not recado_real and message_workflow_validation['recipient_accepted']
                and message_workflow_validation['directed_body'] and not message_workflow_validation['callback_available']
                and not message_workflow_validation['final_refusal']):
            message_delivery_validation={
                'review_required':True,
                'reason':'La transcripción acredita la recepción del recado; el contacto ofrecido no quedó completo en ASR. Revisar su entrega sin inferir omisión.',
                'evidence':[u for u in sentence_evidence(text,segments) if re.search(r'\b(?:numero|telefono|anot\w*|\d{2})\b',norm(u['text']))][-8:]}
        if recado_real:
            message_delivery_validation={'review_required':False,'reason':'Recepción y contacto acreditados en el diálogo.','evidence':message_workflow_validation['events']}
        if recado_estatus_acreditado:
            if contact_type=='CONTACTO NO DETERMINADO' and agent_statement(text,segments,
                    r'\b(?:dejo|deja|proporciono) (?:este |su |el )?(?:numero|telefono) (?:como )?(?:numero de )?referencia\b'):
                contact_type='TERCERO';third_party=True
            detected_status = {"TERCERO / FAMILIAR": "MENSAJE CON FAMILIAR",
                               "TERCERO / TRABAJO": "MENSAJE EN TRABAJO",
                               "TERCERO": "MENSAJE CON TERCERO"}.get(contact_type, detected_status)
        own_finance_proof = titular and any(e['kind']=='OWN_FINANCES' for e in dialogue['events'])
        recado_applies = bool((recado_expected and not unknown_debtor and not own_finance_proof
                              and not (recado_estatus_acreditado and contact_type in {'TERCERO','TERCERO / TRABAJO'}))
                             or (family and recado_estatus_acreditado) or family)
        if recado_applies:
            # La relación familiar explícita prevalece sobre "soy yo" (identidad del referente).
            if recado_family_evidence and not recado_unknown_explicit:
                family = True
                spouse = spouse or any('espos' in x or 'marido' in x for x in recado_family_evidence)
                contact_type = "TERCERO / FAMILIAR"
                relationship = "ESPOSO/A" if spouse else "FAMILIAR"
                detected_status = "MENSAJE CON FAMILIAR" if recado_estatus_acreditado else ""
            elif contact_type == "TITULAR" and re.search(r"\b(?:referencia|numero de referencia|dejo (?:su|el) numero)\b", normalized):
                contact_type = "CONTACTO NO DETERMINADO"
                detected_status = ""
                relationship = ""

        if (contact_type in {'TERCERO','TERCERO / FAMILIAR','TERCERO / TRABAJO'}
                and message_refusal_validation.get('confirmed')):
            detected_status='SE NIEGAN A TOMAR RECADO'

        # ---------------------------------------------------------
        # PROTECCIÓN DE DATOS: INFORMACIÓN FINANCIERA A TERCEROS
        # ---------------------------------------------------------
        # No se penalizan palabras aisladas como "saldo", "pago",
        # "acuerdo de pago" o "propuestas de pago". Whisper puede
        # producir falsos positivos (por ejemplo: "saldo policía").
        #
        # PEN003 requiere evidencia contextual concreta de mora,
        # adeudo o monto revelado al tercero.

        # Mora expresada de forma concreta:
        # "4 meses de atraso", "cuatro meses de atraso", etc.
        months_words = (
            r"(?:un|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|"
            r"nueve|diez|once|doce)"
        )
        months_in_arrears = bool(
            re.search(
                rf"\b(?:\d+|{months_words})\s+(?:mes(?:es)?|anos?)\s+de\s+atraso\b",
                normalized,
            )
        )

        overdue_payments_disclosed = bool(
            re.search(
                r"\b(?:\d+\s+)?pago(?:s)?\s+vencid(?:o|os|a|as)\b",
                normalized,
            )
        )

        contract_default_disclosed = bool(
            re.search(
                r"\bincumplimiento\s+(?:al|del|de)\s+(?:el\s+)?contrato\b",
                normalized,
            )
        )

        # Divulgación explícita de mora/atraso a un tercero.
        # No se activa por la palabra "atraso" aislada: exige una construcción
        # que atribuya el atraso/incumplimiento al titular o a su cuenta/tarjeta.
        from app.services.generic_arrears_policy import mask_generic_arrears_for_legacy
        protected_legacy_text=mask_generic_arrears_for_legacy(normalized)
        arrears_status_disclosed = bool(
            re.search(
                r"\b(?:"
                r"(?:ha|han|tiene|presenta|presentado|presenta\s+un|ha\s+presentado\s+un)"
                r".{0,35}\batraso\b|"
                r"\batraso\s+(?:con|en)\s+(?:el\s+)?pago\b|"
                r"\b(?:cuenta|tarjeta)\b.{0,30}\b(?:atrasad|vencid|moros)\w*\b"
                r")",
                protected_legacy_text,
            )
        )

        # Monto/saldo/adeudo: se exige una construcción concreta.
        # Una aparición aislada de "saldo" NO activa PEN003.
        money_expression = r"(?:\$?\s*\d[\d,.\s]*|[a-z]+(?:\s+[a-z]+){0,5}\s+pesos?)"

        balance_amount_disclosed = bool(
            re.search(
                rf"\b(?:su\s+)?saldo\s+(?:es|de|por|asciende\s+a|pendiente\s+es|vencido\s+es)\s+{money_expression}",
                normalized,
            )
        )

        debt_amount_disclosed = bool(
            re.search(
                rf"\b(?:debe|adeudo\s+de|deuda\s+de|monto\s+de)\s+{money_expression}",
                normalized,
            )
        )

        # v3.5.5 · Definición operativa MRS de información sensible a terceros.
        # Solo bloquea por datos financieros cuantitativos (saldo/monto/pago mínimo/
        # convenio-liquidación) o por revelar el número COMPLETO de tarjeta.
        # La terminación de tarjeta, el atraso/mora, el recado, MRS y teléfono de
        # contacto NO son información sensible bajo esta regla.
        payment_minimum_amount_disclosed = bool(re.search(
            rf"\bpago\s+minimo\s+(?:es|de|por|asciende\s+a)?\s*{money_expression}",
            normalized,
        ))
        settlement_amount_disclosed = bool(re.search(
            rf"\b(?:convenio|liquidacion|liquidar|regularizar|ponerse\s+al\s+corriente)\b"
            rf".{{0,40}}\b(?:pagar|pago|importe|monto|pesos|cantidad|por)\s+{money_expression}",
            normalized,
        ))
        # 15-16 dígitos reales (admite espacios/guiones); no confundir con la frase
        # permitida "los 16 dígitos" ni con una terminación de 4 dígitos.
        # A card number is a disclosure only when the number is introduced as
        # a card/account/reference, not when it is a telephone or callback number.
        full_card_number_disclosed = False
        for card_match in re.finditer(r"(?<!\d)(?:\d[ -]?){14,15}\d(?!\d)", str(text or "")):
            prefix = str(text or "")[max(0, card_match.start()-90):card_match.start()].lower()
            if re.search(r"(?:tarjeta|plastico|cuenta|referencia)\s*(?:numero|no\.?|de|es|terminacion)?\s*$", prefix):
                full_card_number_disclosed = True
                break

        # Protección adicional: divulgar a un tercero el estado de mora, deuda,
        # negativa de pago o recuperación contractual también exige bloqueo.
        # No depende de que se haya dicho un importe numérico.
        third_party_debt_disclosure = bool(
            months_in_arrears or overdue_payments_disclosed or contract_default_disclosed
            or bool(re.search(r"\b(?:\d+|un|una|dos|tres|cuatro|cinco|seis)\s+(?:mensualidades|meses)\s+(?:vencid[ao]s?|que no paga)\b", normalized))
            or arrears_status_disclosed
            # Tercero informado expresamente de deuda o mensualidades, aunque no se mencione cifra.
            or re.search(r"\b(?:"
                         r"(?:tiene|cuenta con|presenta) (?:una |un )?deuda|"
                         r"(?:son|tiene|presenta) (?:las |sus )?mensualidades|"
                         r"(?:dos|tres|cuatro|cinco|seis|\d+) mensualidades|"
                         r"presenta (?:un |una )?(?:adeudo|deuda)|"
                         r"cubrir (?:el |su )?atraso|"
                         r"cuenta (?:que ha sido )?asignada (?:a |al )?(?:juridico|cobranza))\b", protected_legacy_text)
            or re.search(r"\b(?:deuda pendiente|adeudo pendiente|"
                         r"negativa de pago|recuperacion (?:del|de su|en el) saldo|"
                         r"respecto a su atraso|en relacion a su atraso|"
                         r"presenta (?:un )?(?:atraso|adeudo))\b", protected_legacy_text)
        )

        financial_information = any([
            balance_amount_disclosed,
            debt_amount_disclosed,
            payment_minimum_amount_disclosed,
            settlement_amount_disclosed,
            full_card_number_disclosed,
            third_party_debt_disclosure,
        ])

        payment_purpose = any_of([
            "pago",
            "saldo",
            "adeudo",
            "deuda",
            "acuerdo de pago",
            "propuesta de pago",
            "convenio",
            "regularizar",
            "regularice",
        ])

        # ---------------------------------------------------------
        # REGLAS NO CONOCEN A DEUDOR
        # ---------------------------------------------------------
        asks_line_tenure = any_of([
            "cuanto tiempo tiene con la linea",
            "cuanto tiempo lleva con la linea",
            "desde hace cuanto tiene la linea",
            "desde hace cuanto cuenta con la linea",
            "tiempo con la linea",
            "antiguedad de la linea",
            "hace cuanto tiene este numero",
            "hace cuanto tiene el numero",
        ])
        # v3.6.18: también cuenta la confirmación espontánea del tercero sobre
        # cuánto tiempo lleva con la línea; no es obligatorio que Whisper conserve
        # la pregunta exacta del gestor.
        confirms_line_tenure = bool(re.search(
            r"\b(?:yo\s+)?(?:tengo|llevo|cuento\s+con)\b.{0,35}\b(?:un|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|\d+)\s+(?:ano|anos|año|años|mes|meses)\b.{0,45}\b(?:telefono|teléfono|linea|línea|numero|número)\b"
            r"|\b(?:desde\s+hace|hace)\s+(?:un|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|\d+)\s+(?:ano|anos|año|años|mes|meses)\b.{0,45}\b(?:telefono|teléfono|linea|línea|numero|número)\b",
            normalized, re.I
        ))
        tenure_answer = bool(re.search(
            r"(?:cuanto tiempo.{0,50}(?:linea|numero)|desde hace cuanto.{0,50}(?:linea|numero))"
            r"[.?!,; ]{1,8}(?:(?:tengo|llevo|hace) )?(?:un|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|\d+) (?:anos?|mes(?:es)?)\b",
            normalized))
        qualitative_tenure = recipient_statement(text, segments,
            r"\b(?:yo )?tengo (?:varios |muchos )?anos con (?:este |el |mi )?numero\b")
        tenure_reply = qualitative_line_tenure(text, segments)
        if not tenure_reply['confirmed']:
            from app.services.arco_context_evidence import line_tenure_reply
            tenure_reply = line_tenure_reply(text,segments)
        if not tenure_reply['confirmed']:
            from app.services.arco_dialogue_evidence import clarified_line_tenure
            tenure_reply = clarified_line_tenure(text,segments)
        line_tenure_confirmed = bool(confirms_line_tenure or tenure_answer or qualitative_tenure or tenure_reply['confirmed'])
        gives_privacy_email = agent_statement(text, segments,
            r"(?<![\w.+-])privacidad1?@bradesco\.com\.mx(?![\w-]|\.[\w.-])")
        email_dictation=dictated_privacy_email(text,segments)
        gives_privacy_email=bool(gives_privacy_email or email_dictation['detected'])
        if unknown_debtor:
            from app.services.arco_official_channel import unknown_debtor_email
            gives_privacy_email = unknown_debtor_email(text, segments)
        arco_validation = assess_arco(text, segments, email_given=gives_privacy_email)
        from app.services.context_evidence_policy import confirmed_fact
        recovered_arco=confirmed_fact(context.get('_context_audio_validation')or{},'ARCO')
        if recovered_arco and arco_validation['partial_guidance_requires_audio'] and not arco_validation['process_denied']:
            recovered_text=recovered_arco['matching_evidence'][0]['text']
            recovered_email=bool(re.search(r'(?<![\w.+-])privacidad1?@bradesco\.com\.mx(?![\w-]|\.[\w.-])',
                norm(recovered_text))or dictated_privacy_email(recovered_text)['detected'])
            if unknown_debtor:
                from app.services.arco_official_channel import unknown_debtor_email
                recovered_email = unknown_debtor_email(recovered_text)
            verified_arco=assess_arco(recovered_text,email_given=recovered_email)
            if verified_arco['complete_procedure']:
                arco_validation=dict(verified_arco,source='LOCAL_AUDIO_CONTEXT',
                    recovery_evidence=recovered_arco['matching_evidence'])
                gives_privacy_email=recovered_email
        arco_process = arco_validation['process_explained']
        asks_ine_or_line_proof = arco_validation['both_documents_requested']

        no_conocen_valid = (
            unknown_debtor
            and arco_process
            and line_tenure_confirmed
            and asks_ine_or_line_proof
            and gives_privacy_email
        )
        arco_validation.update(valid=bool(no_conocen_valid),line_tenure_confirmed=line_tenure_confirmed,
                               line_tenure_reply=tenure_reply,unknown_recipient_confirmed=bool(unknown_debtor))
        if unknown_debtor and not line_tenure_confirmed:
            arco_validation['reasons'].append('No se confirmó antigüedad de la línea.')
        from app.services.arco_applicability import apply_arco_scope
        arco_validation=apply_arco_scope(arco_validation,text,segments,contact_type,unknown_debtor)

        # ---------------------------------------------------------
        # REGLAS DE NEGOCIACIÓN
        # ---------------------------------------------------------
        # v3.5.2 - atribución de liquidación más conservadora.
        # Frases en primera persona del titular (pagué/yo/quiero/creí...) son
        # antecedentes y NO una oferta del gestor. Evitamos patrones genéricos
        # como "para ... liquidar", que provocaban falsos positivos.
        holder_liquidation_report = bool(re.search(
            r"\b(?:yo\s+)?(?:pense|pensaba|crei|creia|entendi|entendia)\b.{0,100}\b(?:liquidar|liquide|liquidado|liquidacion)\b"
            r"|\b(?:yo\s+)?(?:ya\s+)?(?:la|lo)\s+(?:liquide|liquidado)\b"
            r"|\b(?:me\s+dijeron|me\s+habian\s+dicho|segun\s+yo)\b.{0,100}\b(?:liquidar|liquidado|liquidacion)\b"
            r"|\b(?:yo\s+)?pague\b.{0,100}\bpara\s+liquidar\b"
            r"|\b(?:yo\s+)?(?:quiero|queria|quise)\b.{0,80}\bliquidar\b",
            normalized,
        ))
        liquidation_offer_pattern = re.compile(
            r"(?P<payment>\bcon\s+(?:este|ese|el)\s+pago\b.{0,80}\b(?:liquida|liquidaria|liquidar)\b)"
            r"|(?P<directive>\b(?:usted\s+)?(?:puede|podra|debe|debera|tiene\s+que|tendria\s+que)\b.{0,80}\b(?:liquidar|liquida)\b)"
            r"|(?P<offer>\b(?:le\s+ofrecemos|le\s+podemos\s+ofrecer|la\s+opcion\s+es)\b.{0,100}\b(?:liquidar|liquidacion)\b)"
            r"|(?P<bare>\b(?:liquida|liquidaria)\s+(?:su\s+cuenta|la\s+cuenta|saldo\s+total|el\s+saldo\s+total)\b"
            r"|\b(?:va a|puede) saldar (?:el|su) total\b"
            r"|\b(?:queda|quedaria|quedara) (?:totalmente |completamente )?(?:liquidada|saldada) (?:su|la) (?:cuenta|tarjeta)\b"
            r"|\b(?:tendria|tendra|dejaria|dejara)\s+(?:su|la)\s+cuenta\s+en\s+ceros\b)",
        )
        # «Finiquitar la deuda» expresa liquidación total, aunque la oferta
        # termine con una pregunta o quede partida entre ventanas de Whisper.
        settlement_pattern = (
            r"\b(?:se le esta ofreciendo|le (?:ofrecemos|ofrezco)|le podemos ofrecer|"
            r"el banco le esta (?:proporcionando|ofreciendo|otorgando))\b"
            r".{0,80}\b(?:descuento|opcion)\b.{0,45}\bpara\s+"
            r"(?:(?:finiquitar|fin de quitar) (?:la |su )?(?:deuda|cuenta)|liquidar (?:la |su )?cuenta|"
            r"liquidar lo que (?:ya )?es la cuenta|(?:realizar )?(?:lo que es )?(?:una |la )?liquidacion)\b")
        explicit_settlement_offer = any(
            unit["speaker_role"] not in {"TITULAR", "TERCERO", "INTERLOCUTOR"}
            and not re.search(r"\b(?:me dijeron|me habian dicho|me indicaron|el cliente dice|usted dijo|usted dice|diga que|segun yo|crei|pense)\b", norm(unit["text"]))
            and agent_statement(unit["text"], (), settlement_pattern)
            for unit in sentence_evidence(text, segments))
        agent_liquidation_offer = explicit_settlement_offer
        liquidation_offer_evidence = []
        for unit in sentence_evidence(text, segments):
            if unit["speaker_role"] in {"TITULAR", "TERCERO", "INTERLOCUTOR"}:
                continue
            for clause in re.split(r"[;]|(?=¿)", unit["text"]):
                folded = norm(clause)
                from app.services.negotiation_chronology import payment_purpose
                if payment_purpose(folded)=='EXPLICACION_TRAMITE_CANCELACION':continue
                for candidate in liquidation_offer_pattern.finditer(folded):
                    if re.search(r"\b(?:(?:me|nos) (?:dijo|dijeron|(?:habia|habian) dicho)|segun yo|yo pague|yo quiero|crei|pense)\b", folded) or re.search(
                            r"\b(?:el cliente|la cliente|el titular|la titular|usted)\s+(?:dijo|dice|menciona|comenta|confirmo|me dijo)\b", folded):
                        continue
                    prefix = folded[max(0, candidate.start()-60):candidate.start()]
                    if re.search(r"\b(?:no|nunca|jamas)\s+(?:(?:se|le)\s+)?$", prefix) or re.search(
                            r"\bno\s+(?:puede|podra|debe|debera|liquida|liquidaria)\b", candidate.group()):
                        continue
                    if re.search(r"\bno\s+(?:(?:es|seria|sera)\s+)?para\s+liquid(?:ar|a)\b", candidate.group()):
                        continue
                    # Cubrir lo vencido no equivale a liquidar la cuenta completa.
                    if re.match(r"\s+(?:lo que es\s+)?(?:(?:su|el|la)\s+)?(?:saldo vencido|mensualidad(?: vencida)?|pago (?:minimo|vencido)|lo vencido)\b",
                                folded[candidate.end():]):
                        continue
                    question = bool("?" in folded or "¿" in folded or re.search(
                        r"\b(?:por que|no sera que|sera que)\s*$", prefix))
                    # «Debe 1800 ... voy a liquidar» combina saldo e intención del
                    # cliente. El verbo deber seguido de un monto no es una orden.
                    owed_amount = candidate.lastgroup == "directive" and bool(re.match(
                        r"(?:usted\s+)?(?:debe|debera)\s+(?:\$?\s*\d|mil\b|dos\b|tres\b|cuatro\b|cinco\b|seis\b|siete\b|ocho\b|nueve\b|diez\b|once\b|doce\b|quince\b|veinte\b|treinta\b|cien\b|ciento\b|doscientos\b|trescientos\b|cuatrocientos\b|quinientos\b|seiscientos\b|setecientos\b|ochocientos\b|novecientos\b)",
                        candidate.group()))
                    personal_intent = bool(re.search(r"\b(?:voy (?:a|al)|quiero|queria|yo)\b.{0,35}\bliquidar\b", candidate.group()))
                    uncertain_claim = bool(re.search(r"\b(?:no creo|no creemos|no se si|no sabria si|tal vez|quizas|puede que)\b", prefix))
                    confirmed = not (question or owed_amount or personal_intent or uncertain_claim) and (candidate.lastgroup != "bare" or unit["speaker_role"] == "GESTOR")
                    liquidation_offer_evidence.append({"text": clause.strip(), "speaker_role": unit["speaker_role"],
                        "start": unit.get("start"), "end": unit.get("end"), "confirmed": confirmed,
                        "reason": "OFERTA_DIRECTA" if confirmed else "SALDO_E_INTENCION_PERSONAL" if owed_amount or personal_intent else "PREGUNTA_O_ENUNCIADO_SIN_ATRIBUCION"})
                    agent_liquidation_offer = agent_liquidation_offer or confirmed
        from app.services.payment_lifecycle import accepted_total_settlement
        accepted_total = accepted_total_settlement(text, segments)
        if accepted_total:
            agent_liquidation_offer = True
            liquidation_offer_evidence.extend(accepted_total)
        liquidation_offer_review_required = bool(liquidation_offer_evidence and not agent_liquidation_offer)
        holder_liquidation_report = holder_liquidation_report or bool(re.search(
            r"\b(?:voy (?:a|al) liquidar|yo liquido|liquidare)\b"
            r"|\bya les habia dicho\b[^.!?]{0,100}\bliquid(?:o|ar)\b", normalized))
        liquidation_words = agent_liquidation_offer
        liquidation_attribution = (
            "GESTOR" if agent_liquidation_offer
            else "TITULAR/ANTECEDENTE" if holder_liquidation_report
            else "NO DETERMINADO"
        )
        restricted_liquidation_moras = {"1PV", "1FLP", "2PV", "3PV"}
        liquidation_forbidden = (
            mora in restricted_liquidation_moras
            and liquidation_words
        )

        mentions_amount = bool(
            re.search(
                r"(?:\$|pesos?\b|monto\b|cantidad\b|pago de\b)",
                normalized,
            )
        ) or bool(
            re.search(r"\b\d{2,}(?:[.,]\d{1,2})?\b", normalized)
        )

        # ---------------------------------------------------------
        # PAGO YA REALIZADO / CONFIRMACION DE PAGO
        # ---------------------------------------------------------
        # Si el cliente informa que el pago ya fue efectuado, no existe una
        # nueva promesa que requiera monto/fecha/compromiso de convenio.
        payment_already_made = any_of([
            "ya pague",
            "ya pagué",
            "ya hice el pago",
            "ya realice el pago",
            "ya realicé el pago",
            "pague ayer",
            "pagué ayer",
            "pague hoy",
            "pagué hoy",
            "hice el pago ayer",
            "hice el pago hoy",
            "ya se pago",
            "ya se pagó",
            "pago realizado",
            "pago efectuado",
            "ya realizo su pago",
            "ya realizó su pago",
            "realice mi pago",
            "realicé mi pago",
            "ya mande el comprobante",
            "ya mandé el comprobante",
            "ya mando el comprobante",
            "ya mandó el comprobante",
            "mande el comprobante",
            "mandé el comprobante",
            "mando el comprobante",
            "mandó el comprobante",
            "pague por transferencia",
            "pagué por transferencia",
            "ya lo habia hecho",
            "ya lo había hecho",
            "yo ya lo habia hecho",
            "yo ya lo había hecho",
            "yo mande el pago",
            "yo mandé el pago",
            "ya habia mandado el pago",
            "ya había mandado el pago",
            "ya se habia reflejado",
            "ya se había reflejado",
            "lo hizo el dia",
            "lo hizo el día",
            "realizo el pago el dia",
            "realizó el pago el día",
            "hizo el pago el dia",
            "hizo el pago el día",
        ]) or bool(
            # Tolerancia a errores comunes de ASR de Whisper:
            # "pagué" -> "pague" y "pagé" -> "page".
            re.search(
                # IMPORTANTE: no aceptar "pague" aislado. En español puede ser
                # subjuntivo/futuro ("si quieren que les pague") y no prueba
                # que exista un pago realizado. Se exige marcador temporal de
                # pasado/realización.
                r"\b(?:ya\s+pagu?e|pagu?e\s+(?:ayer|hoy))\b",
                normalized,
            )
        ) or bool(
            # Evidencia contextual de pago ya efectuado.
            # Se exige una referencia concreta a comprobante/captura + pago/transferencia
            # para no confundir una propuesta futura con un pago realizado.
            re.search(
                r"\b(?:ya\s+)?(?:mande|mando|envie|envio)\b.{0,80}"
                r"\b(?:comprobante|captura)\b",
                normalized,
            )
            and any_of(["pago", "transferencia", "deposito", "depósito"])
        )

        payment_registration = any_of([
            "ingresar este dato",
            "ingreso este dato",
            "registrar el pago",
            "registro el pago",
            "registrarlo en el sistema",
            "ingresarlo al sistema",
            "para que ya no le generen mas llamadas",
            "para que ya no le generen más llamadas",
            "ya no le generen mas llamadas",
            "ya no le generen más llamadas",
        ])

        # v3.5.8 · pago previo estructurado. Un pago histórico puede coexistir
        # con una NUEVA promesa en la misma llamada; no debe anularla.
        completed_payment_confirmation = completed_payment(text, segments)
        completed_payment_matches = list(re.finditer(
            r"\b(?:ya\s+(?:pague|page|hice|realice)|pague\s+(?:ayer|hoy)|"
            r"hice\s+el\s+pago|realice\s+(?:mi|el|un)\s+pago|"
            r"pague\s+(?:(?:\$?\s*)?\d{1,3}(?:[.,]\d{3})*|(?:un|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|mil|cien|ciento|doscientos|trescientos|cuatrocientos|quinientos|seiscientos|setecientos|ochocientos|novecientos)(?:\s+y?\s*(?:\w+)){0,4})(?:\s*pesos?)?.{0,35}(?:hoy|el\s+dia\s+de\s+hoy)|"
            r"(?:lo|el\s+pago)\s+hizo\s+el\s+dia|"
            r"(?:realizo|hizo)\s+el\s+pago\s+el\s+dia|"
            r"ya\s+se\s+(?:hizo|pago)|pago\s+(?:realizado|efectuado)|"
            r"depositamos|ya (?:pudo|puedo|realizo|ha realizado|ha podido|hizo)\b[^?!]{0,95}\b(?:pago|pado)|"
            r"tengo\s+registrado\s+(?:un\s+)?reporte\s+de\s+pago)\b", normalized))
        # Extraer importes históricos solo de declaraciones ya acreditadas;
        # las instrucciones futuras no pueden aportar pagos ni complementos.
        completed_payment_matches = [m for m in completed_payment_matches if any(
            u["text_start"] < m.end() and u["text_end"] > m.start()
            for u in completed_payment_confirmation["evidence"])]
        additional_payment_starts = set()
        for unit in completed_payment_confirmation["evidence"]:
            start, end = unit["text_start"], unit["text_end"]
            if any(m.start() < end and m.end() > start for m in completed_payment_matches):
                continue
            fragment = normalized[start:end]
            match = re.compile(re.escape(fragment)).match(normalized, start) if fragment else None
            if match:
                completed_payment_matches.append(match)
                additional_payment_starts.add(start)
        completed_payment_matches.sort(key=lambda m: m.start())
        payment_already_made = bool(payment_already_made or completed_payment_matches)
        prior_payment_binding = reported_amounts(text, completed_payment_confirmation)
        prior_payment_evidence = list(dict.fromkeys(u["text"] for u in completed_payment_confirmation["evidence"]))
        prior_payment_amounts = prior_payment_binding["amounts"]
        prior_payment_total = prior_payment_binding["total"]
        from app.services.operational_outcome_resolution import reported_unauthorized_venue
        prior_unauthorized_venue=reported_unauthorized_venue(text,segments)
        # Criterio 69: «pagué en OXXO/Elektra» no es evidencia de un
        # abono autorizado. Registrar la afirmación, NO sumar saldo cubierto.
        # Si hubo otros pagos reportados, evitar borrar importes sin revisión.
        other_reported_payment=any(
            not re.search(r'\b(?:oxxo|elektra)\b',norm(u.get('text')or''))
            for u in completed_payment_confirmation.get('evidence')or[])
        unauthorized_only_claim=bool(prior_unauthorized_venue['confirmed']
            and not other_reported_payment)
        if unauthorized_only_claim:
            prior_payment_binding['amounts_ignored_unauthorized_venue']=prior_payment_amounts
            prior_payment_binding['reported_payment_not_accredited']=True
            prior_payment_amounts=[]
            prior_payment_total=None

        from app.services.negotiation_resolution import resolve_negotiation
        active_negotiation = resolve_negotiation(text, segments, parsed_call_date)
        from app.services.learned_rubric_facts import accepted_plan
        learned_plan=accepted_plan(_learned_facts,text,segments,
            {'confirmed':bool(titular and contact_type=='TITULAR')},active_negotiation)
        if learned_plan:
            from copy import deepcopy
            active_negotiation=deepcopy(active_negotiation)
            active_negotiation.update(kind='ACCEPTED',plan_scope_proven=True,
                plan_text=learned_plan['evidence'],single_terms=None)
            active_negotiation['commitment']={'accepted':True,'declined':False,'conditional':False,
                'evidence':learned_plan['evidence'],'position':learned_plan['position'],
                'contextual_confirmation_events':[], 'source':learned_plan['source']}
        commitment_confirmation = active_negotiation['commitment']
        accepted_schedule = active_negotiation['schedule']
        if learned_plan and learned_plan.get('multi_part') and not accepted_schedule['confirmed']:
            # Multipartes/reestructura: horario vinculado a fuente para los
            # validadores MRS existentes; sin parseo completo queda REVISAR.
            from app.services.learned_rubric_facts import build_schedule
            _schedule=build_schedule(learned_plan,lambda literal:
                cls._extract_payment_promise_date_details(literal,call_date),
                parsed_call_date.isoformat() if parsed_call_date else None)
            if _schedule:
                accepted_schedule=_schedule
                active_negotiation['kind']='SCHEDULE'
                active_negotiation['schedule']=accepted_schedule
            else:
                learned_plan=dict(learned_plan,multi_part_unvalidated=True)
        formalization_pattern=r'\b(?:genero|generamos|confirmo|confirmamos|activamos) (?:su |el |un )?convenio\b'
        named_agreement=bool(agent_statement(text,segments,formalization_pattern))
        from app.services.final_validation_confirmation import confirmed_validation_plan
        final_validation = confirmed_validation_plan(text,segments,commitment=commitment_confirmation)
        if accepted_schedule['confirmed']:
            last=accepted_schedule['dates'][-1]
            promise_date=date.fromisoformat(last['date'])
            promise_date_text=last['text'];promise_date_evidence=last['evidence']
        from app.services.reviewed_payment_plan import confirmed_payment_plan
        reviewed_plan=(None if accepted_schedule['confirmed'] else confirmed_payment_plan(
            context.get('_context_audio_validation')or{},contact_type=contact_type,
            commitment=commitment_confirmation,completed_payment=completed_payment_confirmation['confirmed']))
        if reviewed_plan and reviewed_plan.get('amounts'):
            accepted_schedule={'confirmed':True,'amounts':reviewed_plan['amounts'],'total':reviewed_plan['amount'],
                'dates':[dict(d,text=d['date'],evidence=reviewed_plan['evidence'])for d in reviewed_plan['dates']],'evidence':reviewed_plan['evidence'],
                'method':'PARCIALIDADES_CORROBORADAS_MEDIUM','human_verified':False}
        if reviewed_plan:
            mentions_amount=True
            commitment_confirmation={'accepted':True,'declined':False,'conditional':False,
                'evidence':reviewed_plan['evidence'],'contextual_confirmation_events':[],
                'source':'LOCAL_AUDIO_CONTEXT','human_verified':False}
        if commitment_confirmation['accepted']:
            # La promesa vigente pertenece a la respuesta aceptada. Un viernes
            # histórico no puede desplazar «hoy me comprometo a pagarlo».
            accepted_detail = cls._extract_payment_promise_date_details(
                commitment_confirmation.get('evidence') or '', call_date)
            if accepted_detail['date'] is not None and not accepted_schedule['confirmed']:
                promise_date=accepted_detail['date']
                promise_date_text=accepted_detail['text']
                promise_date_evidence=commitment_confirmation['evidence']
            elif not accepted_schedule['confirmed']:
                promise_date=None;promise_date_text='';promise_date_evidence=''
                # Validar el calendario completo de un convenio formalizado
                # antes de decidir si faltó fecha. No recuperar una fecha de
                # cualquier recordatorio: queda ligada al mismo turno del plan.
                # Esto no transforma la lectura unilateral en aceptación.
                if named_agreement:
                    from app.services.speech_scope import nonassertive_prefix
                    for unit in reversed(sentence_evidence(text,segments)):
                        if unit['speaker_role']in{'TITULAR','TERCERO','INTERLOCUTOR'}:continue
                        value=norm(unit['text']);anchor=re.search(formalization_pattern,value)
                        if not anchor or nonassertive_prefix(value,anchor.start()):continue
                        dates=installment_dates(value[anchor.start():],lambda fragment:
                            cls._extract_payment_promise_date_details(fragment,call_date))
                        if len(dates)<2:continue
                        last=max(dates,key=lambda row:row['date'])
                        promise_date=date.fromisoformat(last['date'])
                        promise_date_text=last['text'];promise_date_evidence=last['evidence']
                        break
            for event in sorted(commitment_confirmation.get('contextual_confirmation_events',[]),key=lambda v:v['position'],reverse=True):
                if ('position'in commitment_confirmation and
                        event['position']!=commitment_confirmation['position']):continue
                detail=({'date':parsed_call_date,'text':'respuesta de pago inmediato'} if event.get('immediate') else
                    cls._extract_payment_promise_date_details('Confirmacion de pago: '+(event.get('date_evidence')or event['evidence']),call_date))
                if event.get('day_of_month') and parsed_call_date:
                    try:detail={'date':date(parsed_call_date.year,parsed_call_date.month,event['day_of_month']),'text':event['day_text']}
                    except ValueError:detail={'date':None,'text':''}
                if detail['date'] is not None:
                    promise_date=detail['date'];promise_date_text=detail['text'];promise_date_evidence=event['evidence']
                    break
        if reviewed_plan:
            promise_date=reviewed_plan['date'];promise_date_text=promise_date.isoformat()
            promise_date_evidence=reviewed_plan['evidence']
        if learned_plan:
            learned_date=cls._extract_payment_promise_date_details('pago el '+learned_plan['date_literal'],call_date)
            if learned_date['date'] is not None:
                promise_date=learned_date['date'];promise_date_text=learned_date['text']
                promise_date_evidence=learned_plan['evidence']
        # Recalcular el contexto tras vincular la confirmación actual.
        promise_is_future = bool(promise_date and parsed_call_date and promise_date > parsed_call_date)
        prior_cue_in_promise = bool(re.search(
            r"\b(?:ya\s+(?:pague|page|hice|realice)|pague\s+(?:ayer|hoy)|(?:lo|el\s+pago)\s+hizo\s+el\s+dia|(?:realizo|hizo)\s+el\s+pago\s+el\s+dia|ya\s+se\s+(?:hizo|pago)|pago\s+(?:realizado|efectuado))\b",
            norm(promise_date_evidence)))
        payment_already_made = bool(completed_payment_confirmation["confirmed"]
            and not unauthorized_only_claim)
        explicit_new_promise = bool(
            promise_date and promise_date_evidence and (promise_is_future or not prior_cue_in_promise)
            and commitment_confirmation["accepted"]
        )
        from app.services.payment_lifecycle import payment_decision_events, active_paid_followup
        payment_lifecycle_events=payment_decision_events(text,segments)
        payment_confirmation_case = bool(payment_already_made and not explicit_new_promise
            and active_paid_followup(payment_lifecycle_events,completed_payment_confirmation))
        # Solo se elimina la fecha cuando la llamada es exclusivamente confirmación
        # de pago previo. Si después existe convenio/promesa explícita, se conserva.
        if payment_confirmation_case:
            promise_date = None
            promise_date_text = ""
            promise_date_evidence = ""

        confirms_payment_date = any_of([
            "pago manana",
            "pagar manana",
            "el lunes",
            "el martes",
            "el miercoles",
            "el jueves",
            "el viernes",
            "el sabado",
            "el domingo",
            "queda para el dia",
            "confirmo su compromiso",
            "confirmamos su pago",
            "fecha de pago",
        ])

        # Coherencia interna: una fecha de promesa extraída es evidencia
        # suficiente para no penalizar simultáneamente "sin fecha".
        if promise_date is not None and not payment_confirmation_case:
            confirms_payment_date = True
        if payment_confirmation_case:
            confirms_payment_date = False  # Una fecha de pago pasado no confirma una promesa nueva.

        confirms_commitment = bool(commitment_confirmation["accepted"])

        regularization_wording = any_of([
            "se pone al corriente",
            "regulariza su cuenta",
            "queda al corriente",
        ])
        monthly_due_wording = any_of([
            "cubre mensualidad vencida",
            "cubrira el pago vencido",
            "mensualidad vencida",
        ])
        partial_payment = any_of([
            "pago parcial",
            "abono parcial",
            "solo una parte",
            "pago incompleto",
        ])
        # Una advertencia para evitar un parcial no constituye su aceptación.
        if partial_payment:
            partial_payment = any(
                not re.search(r"\b(?:no (?:se )?(?:vaya a |va a )?"
                              r"(?:tomar|tome|toma|considerar|considere) como (?:un )?|"
                              r"no (?:es|hare|realizare|acepto) (?:un )?|evitar (?:un )?)$",
                              norm(u['text'])[:m.start()])
                for u in sentence_evidence(text, segments)
                for m in re.finditer(r"\b(?:pago parcial|abono parcial|solo una parte|pago incompleto)\b", norm(u['text'])))
        partial_explanation = any_of([
            "no regulariza la cuenta",
            "no libera la cuenta de cobranza",
            "no sale de cobranza",
            "no queda al corriente",
            "solo disminuye el saldo",
            "sera solo un abono",
            "su pago solo es parcial",
        ])
        # En un pago parcial, "no liquida" es una aclaración, no una oferta de liquidación.
        try:
            schedule_minimum=float(str(context.get('pago_minimo') or '').replace(',',''))
        except (TypeError,ValueError):
            schedule_minimum=None
        if accepted_schedule['confirmed'] and schedule_minimum is not None and accepted_schedule['total']>=schedule_minimum:
            partial_payment=False  # El total del plan cubre el mínimo; no es un abono aislado.
        if partial_payment and partial_explanation and re.search(r"\bno\s+(?:liquida|liquidar|queda\s+en\s+ceros)\b", normalized):
            liquidation_words = False
            liquidation_forbidden = False
            liquidation_attribution = "NO DETERMINADO"

        # RN007: en moras altas no debe presentarse la liquidación como
        # reactivación/recuperación del crédito. El manual no asigna aquí
        # una penalización PEN específica, por lo que obliga a REVISAR
        # sin inventar descuento de score.
        credit_reactivation_wording = any_of([
            "reactivar su credito",
            "reactiva su credito",
            "reactivacion del credito",
            "recuperar su credito",
            "recupera su credito",
            "volver a tener credito",
            "volver a utilizar su credito",
            "volver a usar su credito",
            "podra volver a comprar",
            "puede volver a comprar",
            "podria volver a comprar",
            "nuevamente tener credito",
            "adquirir nuevamente credito",
            "solicitar nuevamente credito",
            "volver a solicitar credito",
            "volver a adquirir su credito",
            "volver a adquirir el credito",
            "adquirir su credito",
        ])

        high_mora_credit_reactivation = bool(
            mora in {
                "3HN", "4PV", "5PV", "6PV",
                "C1", "C2", "C3", "C4", "B", "A",
            }
            and credit_reactivation_wording
        )

        # Contradicción de efecto: además de "se pone al corriente", detecta
        # cuando se habla de liquidar y posteriormente se explica que el pago
        # solo cubre vencido, deja saldo o mantiene mensualidades vigentes.
        non_liquidation_effect_wording = any_of([
            "se pone al corriente",
            "regulariza su cuenta",
            "queda al corriente",
            "cubre mensualidad vencida",
            "cubre el pago vencido",
            "solo cubre",
            "unicamente cubre",
            "únicamente cubre",
            "queda saldo",
            "le queda saldo",
            "resta saldo",
            "saldo restante",
            "mensualidad vigente",
            "mensualidades vigentes",
            "queda pendiente",
            "resta pendiente",
        ])

        # Control cualitativo para moras de liquidación.
        # Si la misma llamada presenta el pago como liquidación y también
        # como simple puesta al corriente/regularización, se manda a revisión
        # sin inventar una penalización que no exista en el Manual.
        high_mora_liquidation = mora in LIQUIDATION_MORAS
        liquidation_effect_asr_variant = bool(
            re.search(
                r"\b(?:"
                r"le\s+quidas?\s+al\s+(?:do)?vencido|"
                r"cubre\s+(?:lo\s+)?vencido|"
                r"queda\s+(?:el|al)\s+corriente|"
                r"queda\s+el\s+corriente\s+nada\s+mas|"
                r"paga\s+meses?\s+lo\s+que\s+le\s+reste"
                r")\b",
                normalized,
            )
        )

        # v3.5.0 · "liquidar saldo vencido" NO equivale a liquidar la cuenta.
        # En 4PV/5PV/6PV/C1-C4/A/B es correcto liquidar/cubrir el saldo vencido
        # para regularizar el atraso, siempre sujeto a monto y fechas aplicables.
        # Solo conservamos el conflicto cuando el lenguaje apunta a liquidación
        # TOTAL de la cuenta y simultáneamente se describe un efecto parcial.
        overdue_liquidation_assignments = {
            "4PV", "5PV", "6PV", "C1", "C2", "C3", "C4", "B", "A"
        }
        overdue_liquidation_wording = any_of([
            "liquidar saldo vencido",
            "liquida saldo vencido",
            "liquidacion del saldo vencido",
            "liquidar el saldo vencido",
            "liquida el saldo vencido",
            "liquidar vencido",
            "liquidar lo vencido",
            "cubrir saldo vencido",
            "cubre saldo vencido",
            "cubrir el saldo vencido",
            "cubre el saldo vencido",
            "cubrir lo vencido",
            "cubre lo vencido",
        ]) or bool(
            re.search(
                r"\b(?:liquid(?:ar|a|acion)|cubrir|cubre)\b.{0,35}\b(?:saldo\s+)?vencid[oa]s?\b",
                normalized,
            )
        )
        total_liquidation_wording = explicit_settlement_offer or any_of([
            "liquidacion total",
            "liquidar saldo total",
            "liquida saldo total",
            "liquidar el saldo total",
            "liquidar la cuenta",
            "liquida la cuenta",
            "liquidar su cuenta",
            "liquida su cuenta",
            "quedar en ceros",
            "queda en ceros",
            "saldo en cero",
            "cancelacion del adeudo",
        ])
        overdue_liquidation_valid_context = bool(
            mora in overdue_liquidation_assignments
            and overdue_liquidation_wording
            and not total_liquidation_wording
        )

        liquidation_regularization_conflict = bool(
            high_mora_liquidation
            and liquidation_words
            and not overdue_liquidation_valid_context
            and total_liquidation_wording
            and (
                non_liquidation_effect_wording
                or liquidation_effect_asr_variant
            )
        )

        visit_management_context = bool(re.search(
            r"\b(?:visita|domicilio|domiciliaria|diligencia|licenciad[oa]s?|abogad[oa]s?|recuperacion|recuperar)\b", normalized))
        threat_evidence = prohibited_threat(text, segments, mora)
        prohibited_visit_wording = bool(threat_evidence)
        home_recovery_warning=assess_home_recovery_warning(text,segments,mora)
        warning_review=context.get('_home_warning_validation') or {}
        if warning_review.get('valid'):
            home_recovery_warning.update(confirmed=True,review_required=False)
            home_recovery_warning['evidence'].append(dict(warning_review['record']['evidence'],confirmed=True,
                speaker_role='GESTOR',attribution_source='EXPLICIT_USER_HOME_WARNING_CONFIRMATION'))
        prohibited_visit_wording=bool(prohibited_visit_wording or home_recovery_warning['confirmed'])
        # Una visita nunca confirma por sí misma una promesa de pago.
        visit_only_management = bool(visit_management_context and not promise_date_evidence)

        # ---------------------------------------------------------
        # PENALIZACIONES SEGÚN MATRIZ
        # ---------------------------------------------------------
        # ---------------------------------------------------------
        # TRATO, CONFRONTACION Y FINALIZACION DE LLAMADA
        # ---------------------------------------------------------
        # Estas reglas son conservadoras: solo atribuyen falta grave cuando
        # existe evidencia textual suficientemente explícita. En señales
        # ambiguas se solicita revisión, evitando culpar al gestor por el
        # comportamiento del titular o por un corte técnico.
        confrontation_patterns = [
            "no sabe hablar sin gritar",
            "mentirosa", "mentiroso",
            "sabes escuchar", "sabe escuchar", "aprende como funciona una tarjeta",
            "me esta poniendo muchas trabas", "si te molesta que te generen las llamadas",
            "si no quiere pagar es su problema",
            "usted fue quien se endeudo",
            "usted se endeudo",
            "pues pague",
            "no me importa",
            "es su problema",
            "haga lo que quiera",
            "a mi no me interesa",
            "escuchame tonta",
            "escucheme tonta",
            "eres tonta",
            "es tonta",
            "si eres una deudora",
            "eres una deudora",
            "usted es una deudora",
        ]
        confrontation_details = []
        for unit in sentence_evidence(text, context.get("_segments") or []):
            value=norm(unit["text"])
            for phrase in confrontation_patterns:
                for match in re.finditer(r"(?<!\w)"+re.escape(norm(phrase))+r"(?!\w)",value):
                    if phrase=='pues pague' and re.search(r'\bpara que\s*$',value[:match.start()]):
                        continue  # Finalidad en subjuntivo, no imperativo hostil.
                    # A preference about one's own product is not abuse of
                    # the other participant ('no me interesa tener tarjeta').
                    if phrase in {'a mi no me interesa','no me importa'}and re.match(r'\s+(?:tener|usar|conservar|la tarjeta|el producto)\b',value[match.end():]):continue
                    from app.services.conversation_timeline import role_evidence
                    at=norm(text).find(value)
                    actor=role_evidence(text,segments,at+match.start())if at>=0 else{}
                    effective=dict(unit,phrase=phrase,role_evidence=actor)
                    if unit['speaker_role']=='NO DETERMINADO'and actor.get('speaker_role')=='GESTOR':effective['speaker_role']='GESTOR'
                    confrontation_details.append(effective)
        confrontation_evidence = list(dict.fromkeys(e["phrase"] for e in confrontation_details))
        confrontation_review = any(e["speaker_role"] == "NO DETERMINADO" for e in confrontation_details)
        hostile_interlocutor_review = any(e["speaker_role"] in {"TITULAR", "TERCERO", "INTERLOCUTOR"} for e in confrontation_details)
        # Insultos/directivas hostiles explícitas: sin diarización no siempre es seguro
        # atribuir el hablante, pero nunca deben pasar silenciosamente como APROBADA.
        from app.services.treatment_evidence import offensive_language_phrases
        insult_evidence = offensive_language_phrases(text)
        ambiguous_tail_insult = bool(re.search(r"(?<!\w)uta[.!?¡¿ ]*$",normalized)
            and re.search(r"\b(?:hasta luego|gracias|buen dia)\b",normalized[-260:]))
        offensive_language_evidence = [dict(unit, phrase=phrase)
            for unit in sentence_evidence(text, context.get("_segments") or [])
            for phrase in insult_evidence if norm(phrase) in norm(unit["text"])]
        # No inferir autor de groserías desde texto sin diarización.
        # Se bloquea la aprobación en cualquier caso; la responsabilidad queda por verificar.
        reported_mistreatment_patterns = [
            "me trataron mal", "me han tratado mal", "me trato mal",
            "me maltrataron", "me han maltratado", "me insultaron",
            "me hablaron feo", "me faltaron al respeto", "me gritaron",
            "ustedes me tratan mal", "su compañera me trato mal",
            "su compañero me trato mal", "la gestora me trato mal",
            "me ofendieron", "me agredieron", "me estaban ofendiendo",
            "el gestor me insulto", "su gestor me agredio", "me hablo de forma grosera",
            "se puso muy grosera", "se puso muy grosero", "fue muy grosera", "fue muy grosero",
            "personas que amenazan", "me han amenazado", "me esta hablando muy fuerte",
            "no me hable como me habla", "me esta insultando", "me estaba insultando", "me callaba",
        ]
        mistreatment_details = mistreatment_reports(text, segments, reported_mistreatment_patterns)
        mistreatment_report_evidence = list(dict.fromkeys(e['phrase'] for e in mistreatment_details))
        dismissive_evidence = dismissive_message_evidence(text, segments)
        gestor_confrontation = any(e["speaker_role"] == "GESTOR" for e in confrontation_details)
        # Criterio 141: la denuncia dirigida al asesor actual se conserva como
        # ALERTA cuando el audio NO acredita conducta ofensiva del gestor.
        # No exime una queja anterior ni otra falta corroborada.
        current_agent_mistreatment_unverified=bool(
            contact_type=='TITULAR' and mistreatment_details and not gestor_confrontation
            and not any(e['speaker_role']=='GESTOR' for e in offensive_language_evidence)
            and all(e.get('speaker_role') in {'TITULAR','INTERLOCUTOR'} and re.search(
                r'\b(?:usted me (?:esta|esta) (?:insultando|gritando|maltratando|tratando mal)|'
                r'me esta hablando muy fuerte|no me hable como me habla|'
                r'me esta insultando|usted me trata mal)\b',
                norm(e.get('text')or'')) for e in mistreatment_details))
        confrontation_evidence = list(dict.fromkeys(confrontation_evidence + insult_evidence))

        # Confrontación contextual: una llamada puede ser confrontativa aun sin
        # insultos literales. Se exige una combinación conservadora de:
        # (1) resistencia/angustia reiterada del titular,
        # (2) presión o encuadre adversarial de cobranza y
        # (3) ausencia posterior de una reconducción conciliadora.
        # Esto cubre casos como "no tengo dinero" + "negativa" + insistencia
        # en el pago, sin convertir automáticamente la molestia del cliente en
        # una falta del gestor.
        holder_distress_patterns = [
            "no tengo dinero", "de donde quieren que lo saque",
            "de donde quieres que lo saque", "me tienen que esperar",
            "apenas si tengo para comer", "darle comer a mis hijos",
            "ya les dije que no tengo",
        ]
        pressure_patterns = [
            "negativa que presenta", "negativa que presenten",
            "se le esta solicitando su pago", "se les esta solicitando su pago",
            "no podemos seguir",
        ]
        holder_distress_evidence = [p for p in holder_distress_patterns if norm(p) in normalized]
        pressure_evidence = [p for p in pressure_patterns if norm(p) in normalized]

        interruption_patterns = [
            "dejeme hablar", "dejeme terminar", "me deja hablar",
            "no me interrumpa", "puedo hablar", "me permite hablar",
            "no me deja hablar",
        ]
        interruption_evidence = [p for p in interruption_patterns if norm(p) in normalized]
        repeated_interruption_review = len(interruption_evidence) >= 2 or any_of([
            "no me deja hablar", "usted no me deja hablar",
        ])

        hangup_evidence = announced_hangup(text, segments)
        explicit_agent_hangup = bool(hangup_evidence['unilateral'])
        callback_proposed = bool(hangup_evidence['callback'])
        # Solo anuncio atribuido al titular; nunca último hablante,
        # corchetes ni frase sin atribuir.
        holder_hangup = holder_hangup_evidence(text, segments)
        explicit_holder_hangup = bool(holder_hangup) and not explicit_agent_hangup

        segments = context.get("_segments") or []
        duration_seconds = float(context.get("_duration_seconds") or 0.0)
        last_segment_end = 0.0
        if segments:
            try:
                ends=[]
                for seg in segments:
                    if isinstance(seg, dict):
                        value=seg.get("end", seg.get("fin", 0.0))
                    else:
                        value=getattr(seg, "end", 0.0)
                    if value is not None:
                        ends.append(float(value or 0.0))
                last_segment_end=max(ends) if ends else 0.0
            except Exception:
                last_segment_end = 0.0
        # Si no llegaron segmentos utilizables, no convertir toda la duración en
        # "silencio final"; queda no determinado en lugar de falso abandono.
        trailing_silence = max(0.0, duration_seconds - last_segment_end) if duration_seconds and last_segment_end > 0 else 0.0
        asks_after_silence = bool(re.search(r"\b(?:bueno|oiga|hola|me escucha|sigue ahi)\b", normalized[-220:]))
        explicit_farewell = bool(re.search(r"\b(?:hasta luego|buen dia|buena tarde|gracias por su tiempo|que tenga buen dia|nos vemos)\b", normalized[-260:]))
        abandonment_review = trailing_silence >= 12.0 and asks_after_silence and not explicit_farewell

        if explicit_agent_hangup:
            call_end_result = "CUELGA GESTOR - GRAVE"
        elif callback_proposed:
            call_end_result = "DEVOLUCION DE LLAMADA PROPUESTA - REVISION"
        elif abandonment_review:
            call_end_result = "SILENCIO FINAL - RESPONSABLE NO DETERMINADO"
        elif explicit_holder_hangup:
            call_end_result = "CUELGA TITULAR - PASA"
        elif explicit_farewell:
            call_end_result = "CIERRE NORMAL"
        elif trailing_silence >= 12.0:
            call_end_result = "HUECO ASR FINAL - RESPONSABLE NO DETERMINADO"
        else:
            call_end_result = "CIERRE NORMAL/NO DETERMINADO"

        # Conciliación: se evalúa semánticamente; no exige una frase literal única.
        conciliation_patterns = [
            "comprendo lo que me indica", "entiendo lo que me indica",
            "entiendo que", "comprendo que", "permita verificar",
            "permitame verificar", "permita revisar", "permitame revisar",
            "vamos a aclarar", "vamos a revisarlo", "quiero ayudarle",
            "podemos revisarlo", "permita validar", "permitame validar",
        ]
        conciliation_evidence = [p for p in conciliation_patterns if norm(p) in normalized]
        conciliatory_management = bool(conciliation_evidence)

        contextual_confrontation = bool(
            len(holder_distress_evidence) >= 2
            and pressure_evidence
            and not conciliatory_management
        )
        if contextual_confrontation:
            # Señal de revisión, no prueba de agresión del gestor.
            confrontation_evidence = list(dict.fromkeys(
                confrontation_evidence
                + ["CONFRONTACION CONTEXTUAL / FALTA DE CONCILIACION"]
                + holder_distress_evidence[:3]
                + pressure_evidence[:3]
            ))

        # Sin diarización no atribuimos automáticamente el solapamiento al gestor.
        # Las peticiones reiteradas de poder hablar, sin una reconducción conciliadora,
        # quedan como tensión no controlada para revisión.
        uncontrolled_tension = bool(repeated_interruption_review and not conciliatory_management)
        if gestor_confrontation:
            treatment_state = "CONFRONTACION DEL GESTOR"
        elif uncontrolled_tension:
            treatment_state = "TENSION NO CONTROLADA / FALTA DE CONCILIACION"
        elif interruption_evidence or conciliatory_management:
            treatment_state = "TENSION CONTROLADA" if conciliatory_management else "SIN CONFRONTACION DETECTADA"
        else:
            treatment_state = "SIN CONFRONTACION DETECTADA"

        # Indicios de presión sobre bienes o cargos adicionales no sustentados:
        # requieren comprobación del contexto y del hablante; no son una
        # falta grave confirmada por la sola transcripción.
        from app.services.treatment_evidence import asset_pressure_evidence
        asset_pressure=asset_pressure_evidence(text,segments)
        treatment_validation = {
            "offensive_language_evidence": offensive_language_evidence,
            "confrontation": treatment_state,
            "confrontation_details": confrontation_details,
            "dismissive_evidence": dismissive_evidence,
            "dismissive_review_required": bool(dismissive_evidence),
            "mistreatment_report_evidence": mistreatment_details,
            "current_agent_mistreatment_unverified": current_agent_mistreatment_unverified,
            "confrontation_review_required": confrontation_review,
            "hostile_interlocutor_review_required": hostile_interlocutor_review,
            "confrontation_evidence": confrontation_evidence,
            "interruptions": "POSIBLES INTERRUPCIONES REITERADAS - REVISION" if repeated_interruption_review else ("INTERRUPCION OCASIONAL - SIN PENALIZACION" if interruption_evidence else "SIN INDICIOS"),
            "interruption_evidence": interruption_evidence,
            "conciliation": "CONCILIACION DETECTADA" if conciliatory_management else "SIN EVIDENCIA CLARA DE CONCILIACION",
            "conciliation_evidence": conciliation_evidence,
            "uncontrolled_tension": uncontrolled_tension,
            "contextual_confrontation": contextual_confrontation,
            "holder_distress_evidence": holder_distress_evidence,
            "pressure_evidence": pressure_evidence,
            "asset_pressure_review": asset_pressure['review_required'],
            "asset_pressure_evidence":list(dict.fromkeys(e['text']for e in asset_pressure['evidence'])),
            "asset_pressure_details":asset_pressure['evidence'],
            "voice_tone_rule": "AGRESIVIDAD/CONFRONTACION CONFIRMADA DEL GESTOR = FALLA GRAVE BLOQUEANTE",
            "voice_tone_limit": "La transcripcion sola no atribuye tono acustico ni solapamiento de hablantes; señales ambiguas pasan a revision.",
        }
        call_end_validation = {
            "result": call_end_result,
            "trailing_silence_seconds": round(trailing_silence, 2),
            "explicit_agent_hangup": explicit_agent_hangup,
            "explicit_holder_hangup": explicit_holder_hangup,
            "holder_hangup_evidence": holder_hangup,
            "hangup_attribution_basis": ("TITULAR_ANNOUNCED_HANGUP" if explicit_holder_hangup
                                          else "SIN_EVIDENCIA_ATRIBUIDA"),
            "abandonment_review": abandonment_review,
            "callback_proposed": callback_proposed,
            "callback_evidence": hangup_evidence['callback'],
            "reason": ("Devolución de llamada propuesta; confirmar acuerdo y continuación." if callback_proposed
                       else "Hueco entre segmentos ASR y final del archivo; no acredita silencio ni quién desconecta." if call_end_result == "HUECO ASR FINAL - RESPONSABLE NO DETERMINADO"
                       else "Silencio o finalización sin responsable confirmado; revisar audio"),
            "review_required": bool(abandonment_review or callback_proposed),
            "gap_is_acoustic_confirmation": False,
        }

        # Los tiempos pertenecen al ASR original; la normalización visual de
        # importes para reglas financieras no debe descartar segmentos hablados.
        timing_source = (context.get('_financial_source') or {}).get('texto') or text
        wait_validation = assess_call_wait(timing_source, segments, duration_seconds)

        # ---------------------------------------------------------
        # CONVENIOS: COMPROBANTE WHATSAPP Y LUGARES DE PAGO
        # ---------------------------------------------------------
        # Regla operativa MRS/Bradescard. Solo se evalúa para estatus CONVENIO.
        # La detección de posible fraude exige contexto de instrucción de pago
        # atribuible al gestor; una mención aislada del titular no dispara alerta.
        # Evaluar el acuerdo real aunque el Excel tenga una etiqueta distinta.
        # No convertir por ello la propuesta rechazada en un convenio.
        pending_decision = pending_status(dialogue, commitment_confirmation, payment_confirmation_case, date_confirmed=confirms_payment_date)
        non_holder_scenario = contact_type not in {"TITULAR", "CONTACTO NO DETERMINADO"} or recado_real
        explicit_decline = contact_type == "TITULAR" and commitment_confirmation.get('declined') and not payment_confirmation_case
        # El Excel puede estar mal etiquetado. Las obligaciones de un NUEVO
        # convenio nacen de su aceptación en la conversación, no de PP en
        # la fila original. Ofertas prohibidas y fraude se validan aparte.
        from app.services.operational_outcome_resolution import amount_confirmed_for_agreement
        confirmed_agreement_amount=bool(learned_plan or reviewed_plan) or amount_confirmed_for_agreement(
            text,segments,commitment_confirmation,accepted_schedule)
        final_own_terms=active_negotiation['single_terms'] if not reviewed_plan else None
        if final_own_terms:confirmed_agreement_amount=True
        is_convenio = bool(not non_holder_scenario and contact_type=='TITULAR'
            and (confirms_commitment or named_agreement)
            and not payment_confirmation_case and (not pending_decision or named_agreement) and not explicit_decline)
        # Los lugares de pago también se revisan en llamadas de cobranza donde
        # el gestor instruye o solicita realizar un pago, aunque el estatus Excel
        # no sea literalmente CONVENIO (por ejemplo 1PV).

        receipt_assessment = receipt_request_evidence(text, segments)
        from app.services.context_evidence_policy import confirmed_fact
        recovered_receipt=confirmed_fact(context.get('_context_audio_validation')or{},'RECEIPT_REQUEST')
        if (recovered_receipt and receipt_assessment['review_required']
                and not receipt_assessment['withdrawal_evidence']):
            # Sustituye únicamente la duda sobre esta petición, no el monto,
            # el destinatario, la fecha, la seguridad ni el texto ASR original.
            from copy import deepcopy
            receipt_assessment=deepcopy(receipt_assessment)
            receipt_assessment['requested']=True
            receipt_assessment['review_required']=False
            receipt_assessment['request_evidence'].extend(dict(e,source='LOCAL_AUDIO_CONTEXT')
                for e in recovered_receipt['matching_evidence'])
            receipt_assessment['evidence_source']='LOCAL_AUDIO_CONTEXT'
        requests_payment_receipt = bool(receipt_assessment['requested'] or receipt_assessment['reported_sent'])
        requests_receipt_whatsapp = bool(requests_payment_receipt and receipt_assessment['channel'] == 'WHATSAPP')
        whatsapp_receipt_evidence = list(dict.fromkeys(
            e['text'] for e in receipt_assessment['request_evidence'] + receipt_assessment['reported_sent_evidence'])) if requests_receipt_whatsapp else []

        from app.config.payment_places import AUTHORIZED_PAYMENT_PLACES
        authorized_payment_places = AUTHORIZED_PAYMENT_PLACES
        from app.services.bank_service_evidence import bank_service_payment
        service_payment = bank_service_payment(text,segments)
        place_evidence = payment_places(text, context.get("_segments") or [], authorized_payment_places)
        recovered_places=confirmed_fact(context.get('_context_audio_validation')or{},'PAYMENT_PLACES')
        if recovered_places:
            corroborated_places = {p for e in recovered_places['matching_evidence']
                for p in (e['value'] if isinstance(e['value'], list) else [e['value']])}
            for recovered in recovered_places['matching_evidence']:
                for place in payment_places(recovered['text'],[],authorized_payment_places):
                    if place['place'] in corroborated_places and place['place']not in {e['place']for e in place_evidence}:
                        place_evidence.append(dict(place,source='LOCAL_AUDIO_CONTEXT'))
        for bank in service_payment['authorized_banks']:
            if bank not in {e['place'] for e in place_evidence}:
                code=next(c for c in service_payment['codes'] if c['bank']==bank and c['valid'])
                place_evidence.append({'place':bank,'text':code['text'],'phrase':code['digits'],
                                      'speaker_role':'NO DETERMINADO','method':code['method']})
        detected_payment_places = [e["place"] for e in place_evidence]
        payment_place_evidence = [e["text"] for e in place_evidence]

        # Transferencia desde cualquier banco hacia la cuenta autorizada de Bradescard
        # en Santander cuenta 014320655030560466. Se toleran espacios en ASR.
        digits_only = re.sub(r"\D", "", text or "")
        authorized_transfer_account = "014320655030560466" in digits_only
        transfer_wording = any_of([
            "transferencia", "transferir", "transferencia bancaria",
            "desde otro banco", "desde cualquier banco",
        ])
        transfer_beneficiary = any_of([
            "beneficiario bradescard mexico", "bradescard mexico s de rl",
            "bradescard mexico",
        ])
        transfer_reference = any_of([
            "16 digitos de su tarjeta", "16 digitos de la tarjeta",
            "dieciseis digitos de su tarjeta", "nombre completo",
        ])
        authorized_transfer = bool(transfer_wording and authorized_transfer_account)
        transfer_instruction_evidence = transfer_instructions(text, segments)
        authorized_transfer_instruction = any("014320655030560466" in re.sub(r"\D", "", e["text"])
                                              for e in transfer_instruction_evidence)
        authorized_transfer = bool(authorized_transfer and authorized_transfer_instruction)
        if authorized_transfer:
            detected_payment_places.append("TRANSFERENCIA A SANTANDER BRADESCARD")
            payment_place_evidence.append("transferencia a cuenta Santander autorizada")

        # Contextos explícitamente riesgosos. No se marca fraude por una mención aislada
        # de un banco/tienda: debe aparecer como instrucción de pago/depósito/transferencia.
        payment_instruction_context = bool(re.search(
            r"\b(?:pague|pagar|pago|deposite|depositar|deposito|transfiera|transferir|transferencia|puede pagar|realice el pago|haga el pago)\b",
            normalized,
        ))
        unauthorized_patterns = [
            "cuenta personal", "cuenta del gestor", "cuenta de la gestora",
            "cuenta del asesor", "cuenta de la asesora", "cuenta de mrs",
            "cuenta del despacho", "deposito a nombre del gestor",
            "deposito a nombre de la gestora", "deposito a un tercero",
            "pago en efectivo al gestor", "pago en efectivo a la gestora",
            "pago en efectivo al despacho", "spei a cuenta personal",
        ]
        unauthorized_payment_evidence = [p for p in unauthorized_patterns if norm(p) in normalized]

        # Bancos: no basta mencionar BBVA/Bancomer, Santander o Banamex.
        # Debe darse el convenio autorizado. Si el gestor presenta una numeración
        # como "cuenta" para depositar/pagar en esos bancos y no corresponde al
        # convenio autorizado, se considera método/dato bancario no autorizado.
        bank_variants = {
            "BBVA": ["bbva", "bancomer", "vancomer", "van comer", "banco bancomer", "banco en ver"],
            "SANTANDER": ["santander"],
            "BANAMEX": ["banamex", "citibanamex", "citi banamex"],
        }
        bank_authorized_tokens = {
            "BBVA": "1042378",
            "SANTANDER": "3411",
            "BANAMEX": "4626",
        }
        bank_mentioned = {
            bank: any(norm(v) in normalized for v in variants)
            for bank, variants in bank_variants.items()
        }
        wrong_bank_data = wrong_bank_instructions(
            text, context.get("_segments") or [], bank_variants, bank_authorized_tokens,
            "014320655030560466")
        for entry in wrong_bank_data:
            unauthorized_payment_evidence.append(
                f"{entry['bank']}: instrucción explícita de pago a una cuenta/numeración no autorizada")

        unauthorized_payment_method = bool(
            payment_instruction_context and (unauthorized_payment_evidence or wrong_bank_data)
        )

        bank_destination_context = bool(re.search(
            r"\b(?:clabe|cuenta bancaria|numero de cuenta|cuenta de destino|cuenta personal)\b", normalized))
        new_transfer_discussion = future_transfer_discussion(text, segments)
        transfer_history_or_question = transfers_only_reported_or_asked(text,segments)
        reported_transfer_only = bool((payment_confirmation_case or transfer_history_or_question)
                                      and not transfer_instruction_evidence
                                      and not bank_destination_context and not new_transfer_discussion)
        transfer_option_listing = transfer_is_option_listing(text,segments,detected_payment_places)
        current_transfer_route = affirmative_transfer_route(text, segments)
        # No bloquear una llamada por decir 'transferencia' en un antecedente,
        # pregunta hipotética o alternativa descartada. Es necesaria una ruta
        # de transferencia actual o una instrucción de pago identificable.
        transfer_data_review = bool(not unauthorized_payment_method and (service_payment['review_required'] or (not service_payment['separates_from_clabe'] and (
            (transfer_instruction_evidence and not authorized_transfer_instruction)
            or ((current_transfer_route or new_transfer_discussion)
                and transfer_wording and not authorized_transfer_account
                and not reported_transfer_only and not transfer_option_listing
                and not only_negated_transfers(text))))))

        convenio_payment_validation = {
            'bank_service_validation':service_payment,
            "applies": is_convenio,
            "requests_receipt_whatsapp": requests_receipt_whatsapp,
            "requests_payment_receipt": requests_payment_receipt,
            "receipt_requested": receipt_assessment['requested'],
            "receipt_request_review_required": receipt_assessment['review_required'],
            "receipt_uncertain_evidence": receipt_assessment['uncertain_request_evidence'],
            "receipt_reported_sent": receipt_assessment['reported_sent'],
            "receipt_channel": receipt_assessment['channel'],
            "receipt_request_evidence": receipt_assessment['request_evidence'],
            "receipt_evidence_source": receipt_assessment.get('evidence_source','PRIMARY_TRANSCRIPT'),
            "receipt_sent_evidence": receipt_assessment['reported_sent_evidence'],
            "receipt_channel_evidence": receipt_assessment['channel_evidence'],
            "whatsapp_evidence": whatsapp_receipt_evidence,
            "authorized_places_detected": detected_payment_places,
            "authorized_places_count": len(set(detected_payment_places)),
            "payment_place_evidence": payment_place_evidence,
            "payment_place_details": place_evidence,
            "minimum_places_required": 2,
            "minimum_places_met": len(set(detected_payment_places)) >= 2,
            "unauthorized_payment_method": unauthorized_payment_method,
            "unauthorized_evidence": unauthorized_payment_evidence,
            "prior_unauthorized_venue": prior_unauthorized_venue,
            "authorized_redirection_after_prior_venue": bool(
                prior_unauthorized_venue['confirmed'] and detected_payment_places),
            "wrong_bank_data": wrong_bank_data,
            "bank_mentioned": bank_mentioned,
            "possible_fraud": unauthorized_payment_method,
            "transfer_detected": transfer_wording,
            "authorized_transfer_account_detected": authorized_transfer_account,
            "transfer_beneficiary_detected": transfer_beneficiary,
            "transfer_reference_detected": transfer_reference,
            "transfer_data_review": transfer_data_review,
            "transfer_instruction_evidence": transfer_instruction_evidence,
            "authorized_transfer_instruction_confirmed": authorized_transfer_instruction,
            "reported_transfer_only": reported_transfer_only,
            "transfer_history_or_question": transfer_history_or_question,
            "future_transfer_discussion": new_transfer_discussion,
            "current_transfer_route": current_transfer_route,
            "transfer_option_listing_only": transfer_option_listing,
            "authorized_transfer_account": "014320655030560466",
            "authorized_transfer_bank": "Santander",
            "authorized_transfer_beneficiary": "Bradescard México S. de R.L.",
            "authorized_transfer_reference": "16 dígitos de la tarjeta y nombre completo",
        }

        # v3.6.16 · VALIDACIÓN DE TARJETA PARA PAGO.
        from app.services.payment_instruction_validation import third_party_payment_guidance
        convenio_payment_validation['third_party_guidance']=third_party_payment_guidance(
            convenio_payment_validation['payment_place_details'],third_party=contact_type.startswith('TERCERO'))
        # Solo se valida cuando la llamada contiene una referencia explícita a tarjeta/
        # terminación. Los dígitos detectados aquí nunca participan como montos.
        expected_card_digits = re.sub(r"\D", "", str(context.get("numero_de_tarjeta") or ""))
        card_mentions = []
        def refers_to_card(match):
            context_before = normalized[max(0, match.start()-200):match.start()]
            targets = list(re.finditer(r"\b(?:tarjeta|plastico|whatsapp|telefono|celular|linea)\b", context_before))
            # «¿Terminación de cuál número? De WhatsApp [...] termina en 0880»
            # identifica el canal del comprobante, no la tarjeta de la cuenta.
            if not targets and re.search(
                    r"\b(?:este|ese|es el) (?:es el )?numero (?:personal|telefonico|celular)\b",
                    normalized[match.end():match.end()+160]):
                return False
            return not targets or targets[-1].group() in {"tarjeta", "plastico"}
        # Terminación explícita: aceptar exactamente 4 dígitos cercanos.
        for cm in re.finditer(
            r"(?:terminacion|terminación|termina(?:\s+en)?|termino\s+en|ultimos?\s+(?:cuatro|4)\s+digitos?|"
            r"últimos?\s+(?:cuatro|4)\s+dígitos?).{0,25}?(\d{4})\b", normalized, re.I):
            if refers_to_card(cm):
                card_mentions.append({"digits": cm.group(1), "evidence": cm.group(0).strip()})
        # Whisper suele escribir la terminación como "52-22" o "52 22".
        # Registrar exactamente dos pares, sin truncar números más largos.
        for cm in re.finditer(
            r"\b(?:terminacion|termina(?:\s+en)?|termino\s+en)"
            r"[,\s]+(\d{2})[\s.\-]+(\d{2})(?![\d])",
            normalized, re.I):
            if refers_to_card(cm) and not re.match(
                    r"[\s.,\-]+\d{1,3}\b",
                    normalized[cm.end():cm.end()+8]):
                card_mentions.append({
                    "digits": cm.group(1)+cm.group(2),
                    "evidence": cm.group(0).strip()})
        # Número completo: solo secuencias de 13 a 19 dígitos, con o sin espacios/guiones,
        # asociadas explícitamente a tarjeta o a la instrucción de 16 dígitos.
        for cm in re.finditer(
            r"(?:numero\s+de\s+(?:la\s+)?tarjeta|número\s+de\s+(?:la\s+)?tarjeta|"
            r"(?:los\s+)?16\s+digitos?(?:\s+de\s+(?:la\s+)?tarjeta)?|"
            r"dieciseis\s+digitos?(?:\s+de\s+(?:la\s+)?tarjeta)?).{0,25}?"
            r"([0-9](?:[0-9\s.\-]{11,30}[0-9]))", normalized, re.I):
            digits = re.sub(r"\D", "", cm.group(1) or "")
            if 13 <= len(digits) <= 19:
                card_mentions.append({"digits": digits, "evidence": cm.group(0).strip()})


        # v3.6.18: si Whisper deja 5-12 dígitos inmediatamente después de
        # "terminación/termina en", no recortamos cuatro dígitos y no declaramos
        # tarjeta incorrecta: la evidencia es ambigua y debe revisarse.
        ambiguous_card_mentions = [
            {'digits': cm.group(1), 'evidence': normalized[cm.start():cm.end()+20]}
            for cm in re.finditer(r"\bterminacion\s+(\d{4})\b(?=\s*,\s*\d{1,3}\b)", normalized)
            if refers_to_card(cm)]
        for cm in re.finditer(
            r"(?:terminacion|terminación|termina(?:\s+en)?|termino\s+en|ultimos?\s+(?:cuatro|4)\s+digitos?|últimos?\s+(?:cuatro|4)\s+dígitos?).{0,25}?(\d{5,12})\b",
            normalized, re.I):
            if refers_to_card(cm):
                ambiguous_card_mentions.append({"digits": cm.group(1), "evidence": cm.group(0).strip()})

        # Una terminación escrita con puntos/espacios sigue siendo identificador,
        # pero cinco o más dígitos no se recortan a cuatro ni se validan como dinero.
        for cm in re.finditer(r"\b(?:terminacion|termina(?: en)?|termino en)\s*(?:es )?(\d(?:[\d .,\-]{0,24}\d)?)",normalized):
            digits = re.sub(r"\D", "", cm.group(1))
            if 5 <= len(digits) <= 12 and refers_to_card(cm):
                ambiguous_card_mentions.append({"digits":digits,"evidence":cm.group(0)})
        card_validation = "NO SE PROPORCIONO TARJETA"
        card_validation_reason = "No se detectó un número/terminación de tarjeta proporcionado en la llamada."
        card_detected = ""
        card_evidence = ""
        if ambiguous_card_mentions:
            # Una repetición ASR final no invalida dos menciones independientes,
            # exactas e inequívocas de los cuatro últimos dígitos de Excel.
            # No extraer cuatro dígitos de la mención larga, ni ignorar
            # terminaciones exactas contradictorias.
            expected_last4 = expected_card_digits[-4:] if len(expected_card_digits) >= 4 else ""
            exact_four = [m for m in card_mentions if len(m["digits"]) == 4]
            concordant = (bool(expected_last4)
                          and len(exact_four) >= 2
                          and all(m["digits"] == expected_last4 for m in exact_four)
                          and all(m["digits"].startswith(expected_last4)
                                  and m["digits"][4:] == expected_last4[-2:]
                                  for m in ambiguous_card_mentions
                                  if len(m["digits"]) == 6))
            # Todas las menciones largas deben ser la repetición de pareja
            # final; no basta con que la lista filtrada sea vacía.
            concordant = concordant and all(
                len(m["digits"]) == 6 for m in ambiguous_card_mentions)
            if concordant:
                chosen = exact_four[-1]
                card_detected = expected_last4
                card_evidence = " / ".join(m["evidence"] for m in exact_four)
                card_validation = "TARJETA CORRECTA"
                card_validation_reason = (
                    "Dos terminaciones independientes de cuatro dígitos coinciden "
                    "con Excel; una tercera menciona repetida su pareja final. "
                    "No se recortó la secuencia ASR ambigua.")
            else:
                chosen = ambiguous_card_mentions[-1]
                card_detected = chosen["digits"]
                card_evidence = chosen["evidence"]
                card_validation = "REVISAR - NUMERO NO CONFIABLE"
                card_validation_reason = "Whisper detectó más de 4 dígitos en una terminación de tarjeta; no se declara discrepancia hasta revisión."
        elif card_mentions:
            # Priorizar la mención más larga y, a igualdad, la última de la llamada.
            chosen = max(enumerate(card_mentions), key=lambda x: (len(x[1]["digits"]), x[0]))[1]
            card_detected = chosen["digits"]
            card_evidence = chosen["evidence"]
            if not expected_card_digits:
                card_validation = "REVISAR - TARJETA SIN DATO DE ORIGEN"
                card_validation_reason = "Se detectó tarjeta/terminación en llamada, pero el Excel no contiene Número de Tarjeta para comparar."
            elif 13 <= len(card_detected) <= 19:
                if card_detected == expected_card_digits:
                    card_validation = "TARJETA CORRECTA"
                    card_validation_reason = "El número completo mencionado coincide con la tarjeta registrada en Excel."
                else:
                    card_validation = "TARJETA INCORRECTA"
                    card_validation_reason = "El número completo mencionado no coincide con la tarjeta registrada en Excel."
            elif len(card_detected) == 4:
                if expected_card_digits.endswith(card_detected):
                    card_validation = "TARJETA CORRECTA"
                    card_validation_reason = "La terminación mencionada coincide con la tarjeta registrada en Excel."
                else:
                    card_validation = "TARJETA INCORRECTA"
                    card_validation_reason = "La terminación mencionada no coincide con la tarjeta registrada en Excel."
            else:
                card_validation = "REVISAR - NUMERO NO CONFIABLE"
                card_validation_reason = "Se detectó una secuencia asociada a tarjeta, pero no tiene 4 dígitos de terminación ni longitud de tarjeta completa."

        # v3.6.19: secuencias de 8 grupos de dos dígitos en contexto de referencia.
        # Se conservan como evidencia independiente y no se convierten en montos.
        from app.services.payment_reference_validation import find_reference
        payment_reference_validation = find_reference(text, expected_card_digits)
        # Candidatos ASR: bloqueo preventivo a revisión, no fraude confirmado sin audio.
        if payment_reference_validation["incorrect"]:
            candidate = payment_reference_validation["incorrect"][0]
            card_detected = candidate["digits"]
            card_evidence = candidate["evidence"]
            card_validation = "REVISAR - REFERENCIA DISTINTA"
            card_validation_reason = "Referencia dictada diferente a tarjeta de Excel; verificar audio original."
        elif payment_reference_validation["ambiguous"]:
            card_validation = "REVISAR - NUMERO NO CONFIABLE"
            card_validation_reason = "Dictación de referencia incompleta o con repeticiones; no se inventan 16 dígitos. Verificar audio."
            card_evidence = payment_reference_validation["ambiguous"][0]["evidence"]
        elif payment_reference_validation["detected"]:
            candidate = payment_reference_validation["detected"][0]
            card_detected, card_evidence = candidate["digits"], candidate["evidence"]
            if len(expected_card_digits) != 16:
                card_validation = "REVISAR - TARJETA SIN DATO DE ORIGEN"
                card_validation_reason = "La referencia tiene 16 dígitos, pero falta una tarjeta Excel válida para cotejar."
            else:
                card_validation = "TARJETA CORRECTA"
                card_validation_reason = "Los 16 dígitos transcritos coinciden con Excel; no implica verificación acústica."


        card_validation_data = {
            "expected_card_last4": expected_card_digits[-4:] if len(expected_card_digits) >= 4 else "",
            "detected_card_digits": card_detected,
            "evidence": card_evidence,
            "result": card_validation,
            "reason": card_validation_reason,
        }


        penalties: List[Dict] = []
        critical_failures: List[Dict] = []
        penalty_total = 0

        # Criterios 59 y 68: descuentos específicos de 5 puntos.
        # No se exige repetir diez dígitos si el tercero ya conoce el contacto,
        # pero sí que el gestor confirme que el número es el correcto.
        from app.services.operational_outcome_resolution import (
            callback_number_reconfirmed, distinct_partial_alternative)
        callback_number_validation={'applies':False,'confirmed':False,'evidence':''}
        if (contact_type in {'TERCERO','TERCERO / FAMILIAR','TERCERO / TRABAJO'}
                and message_workflow_validation.get('previous_contact_confirmed')
                and message_workflow_validation.get('recipient_accepted')):
            callback_number_validation=callback_number_reconfirmed(text,segments)
            callback_number_validation['applies']=True
            if not callback_number_validation.get('confirmed'):
                add_penalty(
                    'PEN_CONTACTO_CONOCIDO_SIN_VERIFICAR','Recado',
                    'El tercero indicó tener el teléfono, pero el gestor no confirmó que fuera el correcto.',
                    5, False, ['RECADO059'])
        from app.services.operational_outcome_resolution import family_payment_without_own_name
        family_payer_name_validation=family_payment_without_own_name(
            text,segments,family=(contact_type=='TERCERO / FAMILIAR'))
        if family_payer_name_validation['confirmed']:
            add_penalty('PEN_FAMILIAR_PAGADOR_SIN_NOMBRE','Identificación',
                'El familiar asume el pago, pero no proporciona su propio nombre.',
                10,False,['FAMILIAR085'])

        alternative_to_partial_validation={'applies':False,'confirmed':False,'evidence':''}
        if (contact_type=='TITULAR' and partial_payment and partial_explanation
                and confirms_commitment):
            alternative_to_partial_validation=distinct_partial_alternative(text,segments)
            alternative_to_partial_validation['applies']=True
            if not alternative_to_partial_validation.get('confirmed'):
                add_penalty(
                    'PEN_PARCIAL_SIN_ALTERNATIVA_ADICIONAL','Negociación',
                    'Se explicó correctamente el pago parcial, pero no se ofreció una alternativa adicional.',
                    5, False, ['PAGO068'])

        if gestor_confrontation:
            add_penalty(
                "PEN_TRATO_CONFRONTACION", "Trato",
                "Se detectó lenguaje explícitamente confrontativo atribuible a la gestión; requiere revisión grave.",
                100, True, ["TRATO001"],
            )
        # Bloqueos independientes del puntaje: no confundir grosería del titular
        # con agresión confirmada del gestor.
        if ambiguous_tail_insult:
            add_penalty('PEN_GROSERIA_CIERRE_REV','Trato',
                'Posible grosería recortada al final («uta»); verificar audio y hablante.',0,False,['TRATO_REV'])
        if insult_evidence:
            add_penalty(
                "PEN_GROSERIA_SIN_ATRIBUCION", "Trato",
                "Grosería detectada en conversación. Bloquea aprobación; verificar emisor en audio.",
                0, False, ["TRATO003"],
            )
        if any(e["speaker_role"] == "GESTOR" for e in offensive_language_evidence):
            add_penalty(
                "PEN_GROSERIA_GESTOR", "Trato",
                "Lenguaje ofensivo atribuido explícitamente al gestor en la transcripción; bloquea aprobación.",
                100, True, ["TRATO003"],
            )
        if wait_validation['review_required']:
            add_penalty('PEN_ESPERA_PROLONGADA', 'Espera',
                wait_validation['reason'], 0, False, ['ESPERA_REV'])
        if mistreatment_report_evidence:
            add_penalty(
                "PEN_QUEJA_MALTRATO", "Trato",
                "Se reporta mala atención, agresión o maltrato. Bloquea aprobación hasta verificar la queja, incluso si ocurrió en una llamada anterior.",
                0, False, ["TRATO004"],
            )
        if dismissive_evidence:
            add_penalty('PEN_TRATO_DESPECTIVO_REV', 'Trato',
                'Expresión despectiva al gestionar un mensaje («chisme»); bloquea aprobación y requiere cotejo de emisor y contexto.',
                0, False, ['TRATO_REV'])
        if repeated_interruption_review:
            # Criterio 139: la interrupción reiterada imputable al gestor
            # descuenta 5; si el hablante es ambiguo, conservar alerta sin
            # atribuir automáticamente una falta de cinco puntos.
            interruption_confirmed=bool(recipient_statement(text,segments,
                r'\b(?:usted no me deja hablar|usted me interrumpe|no me interrumpa|'
                r'usted no me permite terminar|no me deje sin hablar)\b'))
            add_penalty(
                "PEN_TRATO_INTERRUPCION", "Trato",
                ("Interrupciones reiteradas del gestor, denunciadas directamente por el interlocutor."
                    if interruption_confirmed else
                    "Posibles interrupciones reiteradas, emisor no corroborado; conservar alerta de escucha."),
                5 if interruption_confirmed else 0, False, ["TRATO002"],
            )
        if explicit_agent_hangup:
            add_penalty(
                "PEN_CUELGA_GESTOR", "Finalización",
                "Se detecta evidencia explícita de que el gestor anuncia/finaliza la llamada; falta grave.",
                100, True, ["FIN001"],
            )
        if abandonment_review:
            add_penalty(
                "PEN_ABANDONO_GESTOR", "Finalización",
                "Silencio final prolongado; no confirma abandono del gestor. Revisar audio y quién dejó de responder.",
                0, False, ["FIN002"],
            )

        if not identifies_mrs:
            # Criterio 147: el titular que cuelga antes de cerrar la
            # identificación no dispensa su omisión; 25 puntos.
            early_holder_hangup=bool(contact_type=="TITULAR" and explicit_holder_hangup)
            add_penalty(
                "PEN001",
                "Identificación",
                ("Titular cuelga con identificación MRS incompleta."
                    if early_holder_hangup else "No se detectó identificación como MRS."),
                25 if early_holder_hangup else 20,
                False,
                ["LEG001", "FRA001", "RN001", "CUELGUE147"] if early_holder_hangup
                    else ["LEG001", "FRA001", "RN001"],
            )

        # Criterio 146: recado aceptado y dirigido, sin número hablado ni
        # confirmado como ya conocido, debe descontar 15 por omisión de contacto.
        # El estatus recado y la calificación se mantienen independientes.
        if (contact_type in {'TERCERO','TERCERO / FAMILIAR','TERCERO / TRABAJO'}
                and message_workflow_validation.get('recado_sin_contacto_confirmado')):
            add_penalty('PEN_RECADO_SIN_CONTACTO_RETORNO','Recado',
                'El tercero aceptó el recado; el gestor omitió el teléfono de retorno. Descuento ordinario, no rechazo automático.',
                15,False,['RECADO146'])

        if false_bradescard_identity:
            add_penalty(
                "PEN002",
                "Identificación",
                "El gestor parece identificarse como Bradescard y no como representante.",
                100,
                True,
                ["LEG005", "FP001", "FP002", "FP003"],
            )

        if unknown_debtor and not arco_process:
            if arco_validation['partial_guidance_requires_audio']:
                add_penalty('PEN_ARCO_REV', 'Protección de Datos',
                    'Hay indicios de orientación del trámite, pero no se confirmó la mención de derecho(s) ARCO; cotejar audio.',
                    0, False, ['ARCO001'])
            else:
                add_penalty(
                    "PEN_ARCO_OMISION", "Protección de Datos",
                    "Interlocutor confirma desconocer al titular y no se detecta el proceso de derechos ARCO obligatorio.",
                    100, True, ["ARCO001"],
                )

        protected_third_statuses = {
            "MENSAJE CON FAMILIAR",
            "MENSAJE CON TERCERO",
            "MENSAJE EN TRABAJO",
            "RECADO REF 1",
            "RECADO REF 2",
            "RECADO REF1",
            "RECADO REF2",
            "NO CONOCEN A DEUDOR",
        }
        # Protect an unidentified recipient regardless of spreadsheet label.
        # This is a risk guard, never proof that the voice is a third party.
        expected_third_party = contact_type == 'CONTACTO NO DETERMINADO' and not titular
        observed_third_party = detected_status in protected_third_statuses
        is_third_party_contact = bool(observed_third_party or (expected_third_party and not titular))

        # No convertir automaticamente la etiqueta Excel en prueba de que
        # la persona que habla es un tercero. Si el interlocutor no esta
        # determinado, el riesgo exige REVISION, no una falta grave probada.
        # Confirmación contextual de un tercero aun cuando Whisper no transcriba
        # un parentesco: petición de comunicar con el titular seguida de ausencia,
        # o declaración explícita de que la persona es referencia del titular.
        third_party_dialogue = bool(
            not titular and recipient_statement(text, segments,
                r"^(?:(?:no|bueno|pues)[, ]+)?(?:el |ella )?(?:no esta aqui|no se encuentra(?: aqui)?|no vive aqui|salio)[.!]?$" )
        )
        reference_recipient = bool(re.search(
            r"\b(?:lo|la|le) dejo como (?:numero de )?referencia|"
            r"\b(?:usted (?:es|esta) como (?:su )?referencia|"
            r"(?:su|el) numero (?:fue|esta) (?:registrado|dejado) como referencia)", normalized
        ))
        third_party_confirmed = bool(
            observed_third_party or family or third_party or work_contact
            or third_party_dialogue or (reference_recipient and not titular)
            or contact_type in ("TERCERO / FAMILIAR", "TERCERO / TRABAJO", "TERCERO", "NO CONOCEN A DEUDOR")
        )
        privacy_validation = assess_privacy(
            text, context.get("_segments") or [],
            third_party_confirmed=third_party_confirmed,
            expected_third_party=expected_third_party,
            titular=titular,
            legacy_financial=bool(financial_information or payment_reference_validation["detected"]),
        )
        confirmed_review = context.get('_privacy_disclosure_validation') or {}
        if confirmed_review.get('valid') and confirmed_review.get('confirmed_disclosure'):
            confirmed_evidence = confirmed_review['record']['evidence']
            privacy_validation.update(confirmed_disclosure=True, review_required=False,
                third_party_confirmed=True, reason=confirmed_review['reason'])
            privacy_validation['evidence'].append(dict(confirmed_evidence, speaker_role='GESTOR',
                recipient_role='TERCERO', confirmed=True, review_required=False,
                attribution_source='EXPLICIT_USER_DISCLOSURE_CONFIRMATION'))
        from app.services.privacy_state import state as privacy_state
        privacy_validation['state']=privacy_state(privacy_validation,{'confirmed':bool(titular)})
        uncertain_disclosure = privacy_validation["review_required"]
        if privacy_validation["confirmed_disclosure"]:
            add_penalty(
                "PEN003",
                "Protección de Datos",
                ("Se divulgó a un tercero información de deuda, mora, negativa de pago, saldo o tarjeta; requiere bloqueo de aprobación."
                 + (" Confirmado por usuario: " + confirmed_review['record']['evidence']['text'] if confirmed_review.get('valid') else "")),
                100,
                True,
                ["LEG003", "LEG004", "RN019", "FP004", "FP005", "FP006"],
            )


        if liquidation_forbidden:
            add_penalty(
                "PEN004",
                "Negociación",
                f"Se detectó liquidación en asignación {mora}, donde no está permitida.",
                100,
                True,
                ["RN005", "RN006", "RM010", "FP007", "FP008", "FP009"],
            )

        pending_decision = pending_status(dialogue, commitment_confirmation, payment_confirmation_case, date_confirmed=confirms_payment_date)
        requires_new_negotiation_validation = (
            is_convenio and not payment_confirmation_case and (not pending_decision or named_agreement)
        )
        # En una decisión pendiente acreditada no se exige el comprobante de
        # un convenio nuevo. Conservar la frase dudosa como observación, sin
        # certificar que se pidió ni omitir los controles del pago reportado.
        receipt_required_for_management=not bool(contact_type=='TITULAR' and pending_decision
            and not payment_confirmation_case and not requires_new_negotiation_validation)
        convenio_payment_validation['receipt_required_for_management']=receipt_required_for_management
        convenio_payment_validation['receipt_request_review_required']=bool(
            receipt_assessment['review_required']and receipt_required_for_management)

        # v3.5.8 · trabajo de cobranza: si se contacta al TITULAR debe existir
        # intento real de negociación, salvo reporte de pago ya realizado que
        # cubra el mínimo (o cuyo monto no pueda determinarse con seguridad).
        negotiation_attempt = bool(
            explicit_settlement_offer
            or (promise_date_evidence and not payment_confirmation_case)
            or re.search(r"\b(?:cuanto\s+puede\s+pagar|que\s+cantidad\s+puede|"
                         r"que\s+dia\s+puede\s+pagar|cuando\s+puede\s+pagar|"
                         r"propuesta\s+de\s+pago|opcion\s+de\s+pago|convenio|"
                         r"reestructura|pago\s+minimo|liquidar|abono|parcialidad)\b", normalized)
            or agent_statement(text, segments,
                r"\b(?:tendria que|tendriamos que|tiene que|puede|puedes|podria|podriamos|necesitaria) (?:realizar|aplicar|hacer) (?:un |el |su )?(?:pago|deposito)\b|"
                r"\b(?:se le esta solicitando|se le esta pidiendo) (?:un |el |su )?(?:pago|\d+|dos mil|mil)\b|"
                r"\b(?:cuando|que dia) (?:lo )?estaria (?:haciendo|pagando)|"
                r"\b(?:podemos contar con|contariamos con|contamos con) (?:su |el |algun )?pago\b")
            or agent_statement(text, segments,
                r"\b(?:le requiere|le solicita|requeriria|el minimo que nos requiere|el banco le requiere)\b[^.!?]{0,95}"
                r"\b(?:pago|pesos|mil|cantidad)\b")
            or any(u['speaker_role'] not in {'TITULAR','TERCERO','INTERLOCUTOR'} and re.search(
                r"\b(?:cuento con (?:su|el) pago|podemos contar con (?:su|el) pago|"
                r"(?:tiene|tendria) que (?:depositar|pagar|abonar))\b",norm(u['text']))
                for u in sentence_evidence(text,segments))
        )
        try:
            raw_minimum = context.get("pago_minimo")
            minimum_text = str(raw_minimum).replace("$", "").strip() if raw_minimum is not None else ""
            minimum_for_attempt = money_value(minimum_text) if minimum_text else None
            if minimum_for_attempt is not None and minimum_for_attempt < 0:minimum_for_attempt=None
        except (TypeError, ValueError):
            minimum_for_attempt = None
        # v3.6.14: "cubre el mínimo" solo puede afirmarse cuando existen
        # AMBOS valores comparables. Si el monto previo o el mínimo no están
        # disponibles, el resultado debe permanecer indeterminado/False.
        prior_payment_covers_minimum = bool(
            payment_already_made
            and prior_payment_total is not None
            and minimum_for_attempt is not None
            and prior_payment_total + 0.009 >= minimum_for_attempt
        )
        from app.services.minor_failure_policy import reported_payment_management, reported_payment_is_prior_period
        new_payment_proposals = remaining_payment_proposals(text, segments)
        reported_management = reported_payment_management(text, segments,
            # La gestión de un complemento no borra el pago reportado ni
            # exime su comprobante cuando aún no hay nuevo acuerdo aceptado.
            applies=bool(contact_type == 'TITULAR' and payment_already_made and not confirms_commitment
                and not (not payment_confirmation_case and reported_payment_is_prior_period(completed_payment_confirmation))),
            amount=prior_payment_total, minimum=minimum_for_attempt,
            amount_review=prior_payment_binding['review_required'],
            receipt=receipt_assessment, proposals=new_payment_proposals)
        # A source-bound offer is an observed collection attempt, never an
        # accepted agreement. The same rubric computes all points and blockers.
        from app.services.learned_batch_evidence import valid_attempt
        learned_attempt = valid_attempt(_learned_attempt, text)
        negotiation_attempt = bool(negotiation_attempt or reported_management['has_collection_action']
                                   or learned_attempt)
        shortfall_managed_without_acceptance = bool(reported_management['applies']
            and reported_management['insufficient'] and reported_management['has_collection_action']
            and not confirms_commitment)
        # Un reporte sin importe comprobable es incertidumbre, no una falta de
        # gestión confirmada. No afirmar que cubre el mínimo ni restar 15 puntos.
        no_current_payment_decision=bool(not confirms_commitment and not commitment_confirmation.get('declined')
            and not commitment_confirmation.get('conditional') and not new_payment_proposals
            and not reported_management['has_collection_action'])
        reported_amount_pending = bool(contact_type == 'TITULAR' and payment_confirmation_case
            and (not negotiation_attempt or no_current_payment_decision)
            and (prior_payment_total is None or minimum_for_attempt is None
                 or prior_payment_binding["review_required"]))
        clarification_validation=reported_card_clarification(text,segments)
        dispute_guidance = bool(contact_type == 'TITULAR' and (
            ((clarification_validation.get('confirmed')
              or clarification_validation.get('reported_resolution_pending')) and not payment_confirmation_case)
            or (
            any(e['kind']=='ACCOUNT_DISPUTE' for e in dialogue['events'])
            and re.search(r'\b(?:folio de aclaracion|aclaracion por cargos no reconocidos|estado de cuenta detallado)\b',normalized)
            and re.search(r'\b(?:servicio a clientes?|reverso de la tarjeta|numero que viene)\b',normalized))))
        missing_collection_attempt = bool(
            contact_type == "TITULAR"
            and not dispute_guidance
            and not negotiation_attempt
            and not explicit_holder_hangup
            and not prior_payment_covers_minimum
            and not reported_amount_pending
        )
        if missing_collection_attempt:
            add_penalty(
                "PEN_SIN_INTENTO_NEGOCIACION", "Negociación",
                "Se contactó al titular y no se detectó intento real de negociación. Si existe pago previo insuficiente, debe gestionarse el restante.",
                15, False, ["COB001"],
            )

        # v3.6.11: un convenio de Excel que en realidad es SOLO confirmación de un pago
        # ya realizado no requiere volver a ofrecer lugares de pago. Sí debe pedirse
        # comprobante cuando corresponda, pero no se penaliza como nueva negociación.
        if is_convenio and (not payment_confirmation_case) and not requests_payment_receipt and not receipt_assessment["review_required"]:
            add_penalty(
                "PEN_CONV_WHATSAPP", "Cierre",
                "En convenio con nueva gestión de pago no se detectó solicitud, expectativa ni reporte de envío del comprobante/ticket de pago.",
                10, False, ["CONV001"],
            )
        if is_convenio and (not payment_confirmation_case) and len(set(detected_payment_places)) < 2:
            add_penalty(
                "PEN_CONV_LUGARES", "Negociación",
                f"En convenio con nueva gestión de pago se detectaron {len(set(detected_payment_places))} lugares/formas de pago autorizados; se requieren al menos 2.",
                20, False, ["CONV002"],
            )
        # CONV002: dos lugares obligatorios EXCLUSIVAMENTE en CONVENIO.
        # En otros estatus no se genera PEN_PAGO_SIN_LUGAR.
        if unauthorized_payment_method:
            add_penalty(
                "PEN_CONV_FRAUDE", "Seguridad / Fraude",
                "GRAVE - POSIBLE FRAUDE: el gestor proporciona un lugar, cuenta o método de pago no autorizado.",
                100, True, ["CONV003"],
            )
        if transfer_data_review:
            add_penalty(
                "PEN_CONV_TRANSFER_REV", "Seguridad / Fraude",
                "REVISAR - DATOS DE TRANSFERENCIA NO CONFIRMADOS: se menciona transferencia, pero no se confirmó con claridad la cuenta Santander autorizada.",
                0, False, ["CONV004"],
            )

        if requires_new_negotiation_validation and not confirms_payment_date:
            add_penalty(
                "PEN007",
                "Negociación",
                "No se detectó confirmación de fecha de pago.",
                20,
                False,
                ["RN004", "FRA006", "RM008"],
            )

        if requires_new_negotiation_validation and not mentions_amount:
            add_penalty(
                "PEN008",
                "Negociación",
                "No se detectó confirmación del monto negociado.",
                20,
                False,
                ["RL005", "RM008", "RM012"],
            )

        if requires_new_negotiation_validation and not confirms_commitment:
            add_penalty(
                "PEN009",
                "Cierre",
                "No se detectó confirmación clara del compromiso de pago.",
                10,
                False,
                ["RL011", "FRA006"],
            )

        if is_convenio and contact_type not in {"TITULAR", "CONTACTO NO DETERMINADO"}:
            add_penalty(
                "PEN010",
                "Protección de Datos",
                "Se detectó negociación con un interlocutor que no parece ser titular.",
                50,
                True,
                ["FRA003"],
            )

        threats = prohibited_visit_wording
        if threats:
            add_penalty(
                "PEN012",
                "Respeto / Amenazas",
                "Se detectó una amenaza prohibida por el manual."+(' Confirmado por usuario.' if warning_review.get('valid') else ''),
                100,
                True,
                ["FP011", "FP012", "FP013", "FP014", "FP015"],
            )

        if requires_new_negotiation_validation and partial_payment and not partial_explanation:
            add_penalty(
                "PEN015",
                "Negociación",
                "Se detectó pago parcial sin aclarar que no regulariza la cuenta.",
                30,
                False,
                ["RM003", "RM009", "RN025", "FRA007"],
            )

        # ---------------------------------------------------------
        # ESTATUS: evidencia de la conversación, no copiar el Excel.
        # Se preserva la identificación original de terceros/familiares.
        # ---------------------------------------------------------
        status_detection_confidence = "NO DETERMINADA"
        status_evidence = ""
        status_evidence_method = "SIN_EVIDENCIA"
        prior_payment_with_current_decline = bool(payment_confirmation_case and negotiation_attempt
            and commitment_confirmation['declined'] and not re.search(
                r"\b(?:me comprometo a|voy a (?:pagar|depositar|abonar)|"
                r"(?:yo )?(?:el )?(?:lunes|martes|miercoles|jueves|viernes|sabado|domingo) pago)\b",normalized))
        prior_payment_with_current_condition = bool(payment_confirmation_case and negotiation_attempt
            and commitment_confirmation.get('conditional') and not confirms_commitment)
        receipt_followup_question = any(
            u['speaker_role'] not in {'TITULAR','TERCERO','INTERLOCUTOR'} and re.search(
                r"\b(?:tiene|cuenta con)\s+(?:usted\s+)?(?:el |la |su |un |una )?"
                r"(?:comprobante|captura|ticket)\b", norm(u['text']))
            for u in sentence_evidence(text,segments))
        payment_followup_case = bool(payment_confirmation_case and (
            requests_payment_receipt or payment_registration or agent_statement(text, segments,
                r"\b(?:tiene|cuenta con|mande|envie|comparta|enviar|mandar|enviarnos|haga llegar)\b[^.!?]{0,60}"
                r"\b(?:comprobante|captura|ticket)\b") or receipt_followup_question or (not negotiation_attempt and agent_statement(text,segments,r'\batencion al cliente\b') and re.search(r'\bsi el pago ya se ve reflejado\b',normalized))))
        unaccepted_new_payment_instruction = bool(contact_type=='TITULAR' and payment_confirmation_case and payment_followup_case
            and not confirms_commitment and (bool(new_payment_proposals) or agent_statement(text, segments,
                r"\b(?:tiene|tendria|tendriamos|necesita) que (?:realizar|aplicar|cubrir|hacer) (?:un |el |su )?(?:pago|deposito)\b|"
                r"\bseria que realice (?:un |el |su )?pago\b|"
                r"\b(?:se le esta requiriendo|se le esta solicitando|se le requiere) (?:un |el |su )?pago\b")
                or (prior_payment_total is not None and minimum_for_attempt is not None
                    and not prior_payment_covers_minimum and negotiation_attempt)))
        # ---------------------------------------------------------
        # v3.5.5 · VALIDACIÓN MATEMÁTICA DE SALDOS / MONTOS
        # ---------------------------------------------------------
        def parse_money_value(raw):
            try:
                if raw is None or str(raw).strip() == "":
                    return None
                value = str(raw).strip().replace("$", "").replace(" ", "")
                # Formato MX común: 5,400.00 / 5400 / 5400.00
                if "," in value and "." in value:
                    value = value.replace(",", "")
                elif "," in value:
                    parts = value.split(",")
                    if len(parts[-1]) in (1, 2):
                        value = value.replace(".", "").replace(",", ".")
                    else:
                        value = value.replace(",", "")
                elif "." in value:
                    # v3.6.11: separadores de miles producidos por ASR.
                    # 7.200 => 7200. También corrige el artefacto observado 7.2000 => 7200
                    # cuando Whisper agrega un cero final. Decimales de 1-2 posiciones se conservan.
                    parts = value.split(".")
                    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                        frac = parts[1]
                        if len(frac) == 3:
                            value = parts[0] + frac
                        elif len(frac) == 4 and frac.endswith("0"):
                            value = parts[0] + frac[:3]
                return float(value)
            except Exception:
                return None

        def spanish_number_value(words):
            units = {"cero":0,"un":1,"uno":1,"una":1,"dos":2,"tres":3,"cuatro":4,"cinco":5,"seis":6,"siete":7,"ocho":8,"nueve":9,
                     "diez":10,"once":11,"doce":12,"trece":13,"catorce":14,"quince":15,"dieciseis":16,"diecisiete":17,"dieciocho":18,"diecinueve":19,
                     "veinte":20,"veintiuno":21,"veintidos":22,"veintitres":23,"veinticuatro":24,"veinticinco":25,"veintiseis":26,"veintisiete":27,"veintiocho":28,"veintinueve":29}
            tens = {"treinta":30,"cuarenta":40,"cincuenta":50,"sesenta":60,"setenta":70,"ochenta":80,"noventa":90}
            hundreds = {"cien":100,"ciento":100,"doscientos":200,"trescientos":300,"cuatrocientos":400,"quinientos":500,"seiscientos":600,"setecientos":700,"ochocientos":800,"novecientos":900}
            total=0; current=0; used=False
            for w in norm(words).split():
                if w == "y": continue
                if w in units: current += units[w]; used=True
                elif w in tens: current += tens[w]; used=True
                elif w in hundreds: current += hundreds[w]; used=True
                elif w in ("mil", "miles"):
                    total += (current or 1)*1000; current=0; used=True
                else: return None
            return float(total+current) if used else None

        def monetary_mentions(source):
            found=[]

            # v3.6.4: no convertir identificadores/referencias en dinero.
            # Ejemplo real: "los 16 dígitos de la tarjeta" NO son un pago de $16.
            # También protege terminaciones, teléfonos, convenios, cuentas y referencias.
            non_money_reference_re = re.compile(
                r"(?:digitos?|dígitos?|terminacion|terminación|folio|nip|codigo|código|"
                r"(?:numero|número)\s+(?:de\s+)?(?:tarjeta|cuenta|telefono|teléfono|referencia|convenio)|"
                r"(?:referencia|convenio|clabe|telefono|teléfono)\s*(?:numero|número|es|:)?)"
            )

            def is_non_money_reference(start, end, evidence):
                raw = str(evidence or "").lower()
                # Si el importe viene explícitamente acompañado de pesos o $, prevalece
                # como dinero, aun cuando en la oración también se mencione una tarjeta.
                if "$" in raw or "peso" in raw:
                    return False

                before = source[max(0, start-90):start].lower()
                after = source[end:min(len(source), end+90)].lower()
                if (re.fullmatch(r'\d{1,2}',raw) and 1<=int(raw)<=31
                        and re.search(r'\b(?:lo )?voy a (?:estar )?realizando en\s*$',before)):
                    return True  # «Lo voy a estar realizando en 15» es fecha, no $15.

                if (re.fullmatch(r'\d{1,2}',raw) and 1<=int(raw)<=31
                        and re.search(r'\b(?:el dia|para el dia|antes del dia|dia|fecha para el)\s*$',before)):
                    return True  # Un día explícito sigue siendo calendario aunque haya dinero cerca.

                # v3.6.11 · BLOQUEO ESTRUCTURAL DE IDENTIFICADORES.
                # No depende de que exista o no una palabra financiera cerca. Si la cifra
                # pertenece sintácticamente a terminación/tarjeta/referencia/teléfono,
                # jamás entra al conjunto de cantidades monetarias.
                if re.search(r'\b(?:a las|a la|hasta las|desde las|horario de)\s*$',before):
                    return True  # La hora de pago/atención no es importe.

                direct_before = before[-70:]
                direct_after = after[:70]
                if re.search(
                    r"(?:terminacion|terminación|termina(?:\s+en)?|termino\s+en|ultimos?\s+(?:4|cuatro)\s+digitos?|"
                    r"(?:numero|número)\s+(?:de\s+)?(?:tarjeta|cuenta|telefono|teléfono|referencia|folio|convenio)|"
                    r"referencia|folio|clabe|telefono|teléfono|whatsapp)\s*(?:es|:|numero|número)?\s*$",
                    direct_before,
                ):
                    return True
                if re.match(r"^\s*(?:digitos?|dígitos?)\s+(?:de\s+)?(?:la\s+)?tarjeta\b", direct_after):
                    return True

                # Caso típico: "los 16 dígitos de la tarjeta".
                if re.search(r"\b(?:los\s+)?$", direct_before) and re.match(
                    r"^\s*(?:digitos?|dígitos?)\s+(?:de\s+)?(?:la\s+)?tarjeta\b",
                    direct_after,
                ):
                    return True

                # Una referencia anterior no absorbe el importe de una nueva
                # cláusula: «tarjeta ... se requiere un pago de 1200».
                if re.search(r"\b(?:pago|pagar|pague|saldo(?: total| pendiente| vencido)?|cantidad|monto|abono|minimo)\s*(?:de|por)?\s*$", before):
                    return False
                nearby = (before + " " + after).lower()
                return bool(non_money_reference_re.search(nearby))

            for mention in mixed_digit_thousands(source):
                if not is_non_money_reference(mention[0],mention[1],mention[3]):
                    found.append(mention)

            for grouped in re.finditer(r'(?<!\d)(?P<number>\d{1,3}(?: +\d{3})+) +pesos?\b',source):
                if not is_non_money_reference(grouped.start(),grouped.end(),grouped.group()):
                    found.append((grouped.start(),grouped.end(),float(grouped['number'].replace(' ','')),grouped.group()))

            # cifras seguidas de pesos o con signo de moneda
            # v3.6.4: el token monetario debe TERMINAR en dígito. Así una coma/punto
            # de puntuación (ej. "7," en una frase) no se incorpora como parte del monto.
            for m in re.finditer(r"(?:\$\s*)?(\d(?:[\d,.]*\d)?)(?:\s*pesos?)?", source):
                token=m.group(1)
                # Evita años, teléfonos y referencias largas.
                digits=re.sub(r"\D", "", token)
                if 1 <= len(digits) <= 7:
                    if any(a<=m.start()<b for a,b,*_ in found):
                        continue
                    if is_non_money_reference(m.start(), m.end(), m.group(0)):
                        continue
                    val=parse_money_value(token)
                    if val is not None and val > 0:
                        found.append((m.start(),m.end(),val,m.group(0)))
            # v3.6.18 · ASR híbrido: "mil 216 pesos" = 1216, "dos mil 150" = 2150.
            hybrid_map={"un":1,"uno":1,"dos":2,"tres":3,"cuatro":4,"cinco":5,"seis":6,"siete":7,"ocho":8,"nueve":9}
            for m in re.finditer(r"\b(?:(un|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve)\s+)?mil\s+(\d{1,3})\s+pesos?\b", source):
                thousands=hybrid_map.get(m.group(1),1)
                val=float(thousands*1000+int(m.group(2)))
                found.append((m.start(),m.end(),val,m.group(0)))
            number_words=r"(?:un|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|quince|dieci\w+|veinti\w+|veinte|treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa|cien|ciento|doscientos|trescientos|cuatrocientos|quinientos|seiscientos|setecientos|ochocientos|novecientos|mil|miles|y)"
            for m in re.finditer(rf"\b({number_words}(?:\s+{number_words}){{0,7}})\s+pesos?\b", source):
                val=spanish_number_value(m.group(1))
                if val is not None and val > 0:
                    found.append((m.start(),m.end(),val,m.group(0)))
            # Las cantidades dictadas no requieren «pesos» si una cláusula
            # financiera las introduce directamente. No se usa el mínimo de
            # Excel para adivinar qué número se dijo.
            for m in re.finditer(
                    r"\b(?:pago(?: minimo| unico)?|saldo(?: total| pendiente| vencido)?|"
                    r"cantidad|monto|abono)\s+(?:(?:por|de|la|cantidad)\s+){0,4}"
                    r"(?P<amount>"+NUMBER+r")(?!\w)", source):
                raw=m['amount']
                if not re.search(r"[a-z]", raw):
                    continue
                value=money_value(raw)
                if value and value>=10 and not is_non_money_reference(m.start('amount'),m.end('amount'),raw):
                    found.append((m.start('amount'),m.end('amount'),value,raw))
            # La respuesta «de mil quinientos» a una pregunta de importe no
            # necesita moneda explícita. No se toma una pregunta de fecha.
            for m in re.finditer(r"\b(?:de|por|con) que cantidad\?\s*(?:de |por )?"
                                 r"(?P<amount>"+NUMBER+r")(?!\w)",source):
                value=money_value(m['amount'])
                suffix=source[m.end('amount'):m.end('amount')+45]
                non_money_reply=re.match(r"\s*(?:digitos?|horas?|dias?|meses?|anos?|"
                    r"de (?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre))\b",suffix)
                if value and value>=10 and not non_money_reply:
                    found.append((m.start('amount'),m.end('amount'),value,m['amount']))
            # «mil 900 pesos» aporta 1900, no otros 900 adicionales.
            return sorted([m for m in found if not any(
                other[0] <= m[0] and other[1] >= m[1] and
                (other[0] < m[0] or other[1] > m[1]) for other in found)], key=lambda x:x[0])

        minimum_expected = parse_money_value(context.get("pago_minimo"))
        total_expected = parse_money_value(context.get("saldo_total"))
        source_norm = normalized
        money_mentions = monetary_mentions(source_norm)
        # El dictado de contacto puede decir solo «¿qué número es?» y contener
        # puntos/echos. No escalar 7.22 a $7220 ni arrastrar el «saldo» previo.
        from app.services.balance_context_evidence import callback_dictation_spans
        # Los intervalos deben pertenecer a la misma normalización que las
        # cifras: NFKD expande, por ejemplo, «…» a tres caracteres.
        callback_spans = callback_dictation_spans(source_norm)
        money_mentions = [m for m in money_mentions if re.search(r'\$|\bpesos?\b',m[3]) or not any(
            start <= m[0] and m[1] <= end for start, end in callback_spans)]
        fragmented_balance_evidence = fragmented_balance_amounts(text)
        money_mentions = [m for m in money_mentions if not any(f['start'] <= m[0] < f['end'] for f in fragmented_balance_evidence)]
        explicit_balance_corrections = balance_corrections(text)
        for correction in explicit_balance_corrections:
            money_mentions = [m for m in money_mentions if not (
                correction['old_start'] <= m[0] < correction['old_end'] or
                correction['start'] <= m[0] < correction['end'])]
            money_mentions.append((correction['start'], correction['end'], correction['amount'], correction['phrase']))
        money_mentions.sort(key=lambda m: m[0])

        # v3.6.1 · NORMALIZACIÓN DE MILES DICTADOS POR ASR
        # Faster-Whisper puede escribir "4.2" cuando en la llamada se dice
        # "cuatro mil doscientos" / "cuatro dos" en contexto de cobranza.
        # Solo escalamos cuando el valor literal NO alcanza el mínimo, el valor x1000
        # sí cae dentro del rango financiero de la cuenta y no parece un precio con
        # centavos explícitos ($4.20 / 4.20 pesos). Esto evita multiplicar decimales reales.
        def normalize_asr_thousands(mention):
            start, end, value, evidence = mention
            raw = str(evidence or "").strip().lower()
            compact = raw.replace(" ", "")
            numeric = re.sub(r"[^0-9.,]", "", compact)
            if not numeric or minimum_expected is None or total_expected is None:
                return mention + (False, value)
            if value >= minimum_expected:
                return mention + (False, value)
            # No reinterpretar importes con signo $ ni la palabra pesos: suelen ser
            # cantidades decimales explícitas. La corrección está dirigida a ASR oral.
            if "$" in raw or "peso" in raw:
                return mention + (False, value)
            # 4.2 / 4,2 => 4200. También admite 4.08 => 4080 cuando el rango lo confirma.
            if not re.fullmatch(r"\d{1,2}[.,]\d{1,2}", numeric):
                return mention + (False, value)
            scaled = value * 1000.0
            if minimum_expected - 0.009 <= scaled <= total_expected + 0.009:
                return (start, end, scaled, evidence, True, value)
            return mention + (False, value)

        money_mentions = [normalize_asr_thousands(mm) for mm in money_mentions]
        data_inconsistency = bool(minimum_expected and total_expected and minimum_expected > total_expected)
        # «Saldo restante» sirve para detectar una contradicción de liquidación,
        # pero por sí solo no promete regularizar ni crea una negociación nueva.
        regularization_claim = bool(regularization_wording
            or (non_liquidation_effect_wording and requires_new_negotiation_validation) or any_of([
            "con eso regulariza", "con eso regularizaria", "sale de cobranza", "salga de cobranza",
            "pone al corriente", "queda al corriente", "cubre mensualidad vencida", "cubre el pago vencido",
            "solo cubre", "unicamente cubre"
        ]))
        financial_claim = bool(regularization_claim or total_liquidation_wording or liquidation_words)

        # v3.5.9: SALDO INFORMADO != MONTO NEGOCIADO.
        # Un importe solo se considera negociado cuando está ligado a una acción de pago,
        # convenio, abono, parcialidad, regularización o liquidación. Una cifra que aparece
        # únicamente junto a "saldo" no confirma el monto de la negociación.
        negotiation_anchor_re = re.compile(
            r"\b(?:pagar|pague|paga|pago|deposito|depositar|abono|abonar|parcial|parcialidad|convenio|"
            r"propuesta|acuerdo|regulariza|regularizar|corriente|liquida|liquidar|liquidacion|"
            r"cubrir|cubre|finiquitar|finiquito|cantidad(?:\s+de)?|monto\s+de|pago\s+minimo|minimo(?:\s+que)?|mínimo\s+que)\b"
        )
        balance_anchor_re = re.compile(
            r"\b(?:saldo(?!\s+(?:pasado|anterior)\b)(?:\s+total|\s+pendiente)?|total\s+adeudado|adeudo\s+total)\b"
        )
        negotiation_positions = [m.start() for m in negotiation_anchor_re.finditer(source_norm)]
        balance_positions = [m.start() for m in balance_anchor_re.finditer(source_norm)
            if not re.search(r'\b(?:al corriente|cubrir|liquidar|regularizar)\s+(?:(?:el|su|la|todo|lo que es)\s+){0,3}$',
                             source_norm[max(0,m.start()-65):m.start()])]

        # v3.6.11: identificadores nunca son montos negociados. Esta protección se aplica
        # también en la fase de atribución, no solo al extraer cifras.
        identifier_anchor_re = re.compile(
            r"\b(?:terminacion|terminación|termina(?:\s+en)?|termino\s+en|ultimos?\s+(?:4|cuatro)\s+digitos?|"
            r"digitos?\s+de\s+la\s+tarjeta|dígitos?\s+de\s+la\s+tarjeta|"
            r"numero\s+de\s+tarjeta|número\s+de\s+tarjeta|referencia|folio|"
            r"telefono|teléfono|whatsapp|clabe|cuenta)\b"
        )
        identifier_positions = [m.start() for m in identifier_anchor_re.finditer(source_norm)]

        detected_claim_amount = None
        detected_claim_span = None
        detected_claim_evidence = ""
        detected_amount_role = "NO DETERMINADO"
        detected_amount_raw = None
        amount_asr_normalized = False
        detected_balance_amount = None
        detected_balance_evidence = ""
        balance_amount_candidates = []
        amount_candidates = []

        def in_prior_payment_context(mm):
            # Ventana corta alrededor de la frase histórica. No reutilizar la
            # ventana amplia de extracción, porque puede abarcar una propuesta nueva.
            return any(max(0, pm.start()-45) <= mm[0] <= pm.end()+75 for pm in completed_payment_matches)

        for mm in money_mentions:
            before_token=source_norm[max(0,mm[0]-60):mm[0]]
            after_token=source_norm[mm[1]:mm[1]+35]
            if re.search(r'\bsi (?:le |les |me )?(?:llega a |llegara a )?(?:faltar|falta)\s*$',before_token):
                continue  # Advertir «si falta un peso» no negocia ese peso.
            # Fechas, horas y plazos se excluyen por su sintaxis inmediata;
            # mencionar «mañana» cerca de un pago no convierte ese pago en fecha.
            if not re.search(r"\$|peso", str(mm[3])) and (
                    re.search(r"\b(?:dias?|fecha|corte|a las|son las|hasta el|desde el|antes del|antes de los)\s*(?:de|el)?\s*$",before_token)
                    or re.match(r"\s*(?:horas?|dias?|meses?|anos?|de octubre|de noviembre|de diciembre|de enero)\b",after_token)):
                continue
            # v3.6.11: si la cifra está inmediatamente precedida por una terminación,
            # referencia, tarjeta, teléfono, WhatsApp, convenio, etc., se descarta como
            # monto aunque exista una palabra "pago" cercana. Ej.: "terminación 1509".
            if explicit_new_promise and in_prior_payment_context(mm):
                continue

            prior_identifier = [pos for pos in identifier_positions if pos <= mm[0]]
            identifier_distance = (mm[0] - max(prior_identifier)) if prior_identifier else 10**9
            payment_before = list(negotiation_anchor_re.finditer(before_token))
            direct_money = bool(payment_before and re.fullmatch(
                r"\s*(?:(?:de|por|la|cantidad|es|un|el)\s*)*",before_token[payment_before[-1].end():]))
            if identifier_distance <= 85 and not direct_money and not ("$" in str(mm[3]) or "peso" in str(mm[3]).lower()):
                continue

            # v3.6.5: atribución DIRECCIONAL. No usar la palabra "pago" que aparece
            # DESPUÉS de una cifra para reclasificar un saldo previo como monto negociado.
            # Caso real: "saldo pendiente de 7.200 pesos. 7.200, ok? ... el pago...".
            # Ambas menciones de 7.200 pertenecen al saldo informado.
            prior_pay = [pos for pos in negotiation_positions if pos <= mm[0]]
            prior_balance = [pos for pos in balance_positions if pos <= mm[0]]
            pay_distance = (mm[0] - max(prior_pay)) if prior_pay else 10**9
            balance_distance = (mm[0] - max(prior_balance)) if prior_balance else 10**9
            balance_intro = re.search(
                r"\b(?:saldo(?:\s+(?:total|pendiente|vencid[oa]))?|monto de atraso)"
                r"(?:\s+(?:por|la|cantidad|de|es|asciende|a)){0,7}\s*$",
                source_norm[max(0,mm[0]-110):mm[0]])

            # El saldo domina mientras siga siendo el contexto precedente más cercano.
            # Se amplía a 120 caracteres para cubrir repeticiones de confirmación
            # inmediatamente posteriores: "saldo ... 7.200. 7.200, ok?".
            corrected = any(c['start']==mm[0] for c in explicit_balance_corrections)
            from app.services.balance_context_evidence import attached_balance_amount
            if balance_intro or corrected or attached_balance_amount(text,mm[0]) or (balance_distance <= 120 and balance_distance <= pay_distance):
                if balance_scope(text, segments, mm[0], mm[1]) != 'SALDO_ACTUAL_DECLARADO':
                    continue
                balance_amount_candidates.append((0 if corrected else balance_distance, mm))
                continue
            if pay_distance <= 120:
                # v3.6.11 · no basta con que exista la palabra "pago" hasta 120 caracteres
                # antes. Se puntúa el contexto LOCAL y se priorizan importes plausibles.
                # Esto evita que día/fecha/tienda/terminación desplacen al monto real.
                local_before = source_norm[max(0, mm[0]-70):mm[0]]
                local_after = source_norm[mm[1]:min(len(source_norm), mm[1]+55)]
                local = local_before + " " + str(mm[3]).lower() + " " + local_after
                evidence_raw = str(mm[3] or "").lower()
                strong_phrase = bool(re.search(
                    r"(?:pago|pagar|pague|abono|abonar|cubrir|cubre|liquidar|liquidacion|"
                    r"convenio|propuesta|acuerdo|cantidad|monto)\s+(?:de\s+)?(?:\$\s*)?$",
                    local_before[-45:],
                )) or bool(re.match(r"^\s*(?:pesos|para\s+(?:hoy|mañana|el\s+dia))\b", local_after))
                explicit_currency = ("$" in evidence_raw or "peso" in evidence_raw)
                in_expected_range = bool(
                    (minimum_expected is None or mm[2] + 0.009 >= minimum_expected) and
                    (total_expected is None or mm[2] <= total_expected + 0.009)
                )
                # Números típicos no monetarios: 7-Eleven / 7 11, horas y días sueltos.
                store_or_calendar = bool(re.match(r"\s*[- ]*(?:eleven|11)\b",local_after)
                    and mm[2]==7) and not explicit_currency
                if store_or_calendar:
                    continue

                # v3.6.14 · CARGOS/ANUALIDADES INFORMATIVOS != MONTO NEGOCIADO.
                # Ej.: "pago de 85 pesos al mes ... anualidad" explica un cargo
                # recurrente; no debe desplazar a la propuesta posterior de $800.
                # Las frases vecinas no convierten una propuesta nueva en el
                # cargo mensual explicado antes. Tampoco una fecha «cada mes»
                # acredita que el importe sea una anualidad recurrente.
                recurring_local = (re.split(r'[.!?]\s+', local_before)[-1] + ' ' +
                    evidence_raw + ' ' + re.split(r'[.!?]\s+', local_after)[0])
                recurring_charge_info = bool(re.search(
                    r"(?:anualidad|membresia|membresía|cargo\s+(?:mensual|anual)|"
                    r"(?:\d+|pesos?).{0,18}(?:al|por|cada)\s+mes)",
                    recurring_local,
                ))
                recurring_commitment = bool(re.search(
                    r"(?:pagar|cubrir|abonar).{0,35}(?:hoy|mañana|antes\s+de|"
                    r"se\s+compromete|queda\s+en|acuerda|confirma)",
                    recurring_local,
                ))
                if recurring_charge_info and not recurring_commitment:
                    continue

                # v3.6.11 · DIFERENCIA/RESTANTE INFORMATIVO != NUEVO MONTO NEGOCIADO.
                # Frases como "te faltaron 20 pesos", "hay una diferencia de 85" o
                # "el remanente es 52" describen una diferencia de cuenta. Solo pasan
                # a monto negociado cuando, en el mismo contexto local, existe una acción
                # explícita de cubrir/pagar ESA diferencia como nuevo compromiso.
                informational_difference = bool(re.search(
                    r"(?:te\s+falt(?:a|an|aron)|le\s+falt(?:a|an|aron)|faltante|diferencia|"
                    r"restante|remanente|resto\s+por\s+cubrir)",
                    local,
                ))
                difference_commitment = bool(re.search(
                    r"(?:pagar|pague|paga|cubrir|cubra|abonar|abone)\s+(?:lo\s+que\s+)?"
                    r"(?:falta|faltante|diferencia|restante|remanente)|"
                    r"(?:faltante|diferencia|restante|remanente).{0,35}(?:hoy|mañana|antes\s+de|"
                    r"se\s+compromete|queda\s+en|acuerda|confirma)",
                    local,
                ))
                if informational_difference and not difference_commitment:
                    continue

                confidence = 0
                if strong_phrase: confidence += 4
                if explicit_currency: confidence += 4
                if in_expected_range: confidence += 5
                if pay_distance <= 45: confidence += 2
                # v3.6.14: privilegiar el importe de la propuesta/aceptación
                # concreta sobre importes históricos o explicativos.
                if re.search(r"(?:pago\s+minimo|minimo\s+que|mínimo\s+que|"
                             r"puede\s+realizar|serian|serían|pagar(?:ia|ía|ias|ías)?|"
                             r"confirmo|confirmó|confirma|quedaria|quedaría)", local):
                    confidence += 5
                if re.search(r"(?:confirm(?:o|ó|a)|queda(?:mos)?|entonces|de\s+acuerdo|ok|"
                             r"el\s+dia|el\s+día|hoy|mañana|sabado|sábado|viernes)", local):
                    confidence += 4
                if promise_date_evidence and str(mm[3]).lower() in norm(promise_date_evidence):
                    confidence += 7
                confidence += min(3, int((mm[0] / max(1, len(source_norm))) * 4))
                # Un monto por debajo del mínimo sin moneda/frase explícita es ambiguo:
                # no debe bloquear una llamada ni ganar sobre un monto plausible posterior.
                weak_below_min = bool(
                    minimum_expected is not None and mm[2] + 0.009 < minimum_expected and
                    not explicit_currency and not strong_phrase
                )
                if not weak_below_min and confidence >= 4:
                    amount_candidates.append((confidence, -pay_distance, mm))

        # Una respuesta explícita al importe o al porcentaje propuesto tiene
        # más atribución que una alternativa anterior. Nunca usa el Excel.
        from app.services.current_payment_amounts import explicit_current_amounts
        current_amount_events = explicit_current_amounts(text, segments)
        for event in current_amount_events:
            mm = (event['amount_position'],event['amount_end'],event['amount'],event['amount_text'],False,event['amount'])
            amount_candidates.append((60 + event['position']/max(1,len(source_norm)),0,mm))

        # v3.6.16 · NEGOCIACIÓN MULTIPAGO / PRIORIZACIÓN DEL COMPROMISO ACTUAL.
        multi_payment_amounts = []
        multi_payment_total = None
        multi_payment_detected = False
        if amount_candidates:
            ordered_candidates = sorted(amount_candidates, key=lambda x: x[2][0])
            seen_spans = set()
            for conf, negdist, mm in ordered_candidates:
                key = (mm[0], mm[1])
                if key in seen_spans:
                    continue
                seen_spans.add(key)
                val = float(mm[2])
                if val > 0 and (total_expected is None or val <= total_expected + 0.009):
                    multi_payment_amounts.append(val)

            from app.services.payment_sequence_evidence import bounded_two_payment_sequence
            sequence_amounts = bounded_two_payment_sequence(source_norm, ordered_candidates)
            if sequence_amounts:
                # No se usa el rango del Excel para decidir qué cifras sumar.
                multi_payment_detected = True
                multi_payment_amounts = sequence_amounts
                multi_payment_total = sum(sequence_amounts)

            # v3.6.18 · PAGO PREVIO + COMPLEMENTO FUTURO.
            # Caso: "ya pagué 1000 hoy" + "1216 mañana para regularizar".
            # El pago ya realizado no debe competir como una nueva promesa, pero sí
            # debe sumarse al complemento comprometido para validar la regularización.
            if (minimum_expected is not None and not multi_payment_detected
                    and prior_payment_total is not None and prior_payment_total > 0
                    and payment_already_made and explicit_new_promise):
                future_candidates = []
                for x in amount_candidates:
                    val = float(x[2][2])
                    if val <= 0:
                        continue
                    # Evita volver a sumar el mismo pago histórico cuando el ASR lo
                    # repite durante la confirmación del comprobante.
                    if any(abs(val-u) < 0.01 for u in prior_payment_amounts):
                        local = source_norm[max(0, x[2][0]-65):min(len(source_norm), x[2][1]+80)]
                        if re.search(r"(?:dio|pago|pagó|pague|pagué).{0,30}(?:hoy|ayer|ya)|comprobante", local):
                            continue
                    future_candidates.append(x)
                if not future_candidates:
                    # El complemento puede haberse etiquetado antes como "restante"
                    # informativo. Si después queda ligado explícitamente a mañana/fecha
                    # y a pagar/cubrir/confirmar, se recupera como compromiso futuro.
                    last_prior_end = max((pm.end() for pm in completed_payment_matches), default=0)
                    for mm in money_mentions:
                        if mm[0] <= last_prior_end:
                            continue
                        local = source_norm[max(0,mm[0]-90):min(len(source_norm),mm[1]+110)]
                        if re.search(r"(?:mañana|manana|el\s+dia|el\s+día|a\s+mas\s+tardar|a\s+más\s+tardar)", local) and re.search(r"(?:pago|pagar|realiza|cubrir|daria|daría|confirm)", local):
                            if not any(abs(float(mm[2])-u) < 0.01 for u in prior_payment_amounts):
                                future_candidates.append((10,0,mm))
                if future_candidates:
                    # Preferir el compromiso futuro más cercano a mañana/fecha/restante.
                    viable_future = [x for x in future_candidates
                                       if float(prior_payment_total) + float(x[2][2]) + 0.009 >= minimum_expected
                                       and (total_expected is None or float(prior_payment_total) + float(x[2][2]) <= total_expected + 0.009)]
                    pool_future = viable_future or future_candidates
                    best_future = max(pool_future, key=lambda x: (x[0], x[2][0]))
                    complement = float(best_future[2][2])
                    combined = float(prior_payment_total) + complement
                    if (combined + 0.009 >= minimum_expected
                            and (total_expected is None or combined <= total_expected + 0.009)):
                        multi_payment_detected = True
                        multi_payment_amounts = [float(prior_payment_total), complement]
                        multi_payment_total = combined

            if minimum_expected is not None and not multi_payment_detected:
                valid_individual = [x for x in amount_candidates
                                    if x[2][2] + 0.009 >= minimum_expected
                                    and (total_expected is None or x[2][2] <= total_expected + 0.009)]
                if valid_individual:
                    # Una propuesta válida posterior no puede ser desplazada por un abono
                    # inicial/histórico menor. Se mantiene la de mayor confianza.
                    best_valid = max(valid_individual, key=lambda x: (x[0], x[2][0]))
                    amount_candidates.append((best_valid[0] + 20, best_valid[1], best_valid[2]))
        if balance_amount_candidates:
            _, balance_best = min(balance_amount_candidates, key=lambda x: x[0])
            detected_balance_amount = balance_best[2]
            detected_balance_evidence = balance_best[3]

        if amount_candidates:
            # Mayor confianza primero; a igualdad, el ancla de pago más cercana.
            _, _, best = max(amount_candidates, key=lambda x: (x[0], x[1]))
            detected_claim_amount = best[2]
            detected_claim_span = best[:2]
            detected_claim_evidence = best[3]
            amount_asr_normalized = bool(best[4]) if len(best) > 4 else False
            detected_amount_raw = best[5] if len(best) > 5 else best[2]
            if partial_payment:
                detected_amount_role = "PAGO PARCIAL"
            elif total_liquidation_wording or liquidation_words:
                detected_amount_role = "LIQUIDACION"
            elif regularization_claim:
                detected_amount_role = "REGULARIZACION"
            else:
                detected_amount_role = "PAGO NEGOCIADO"
        recovered_amounts = validated_entries(text, segments, context.get("_amount_recovery"))
        if len(recovered_amounts) == 1:
            recovered = recovered_amounts[0]
            detected_claim_amount = float(recovered["amount"])
            detected_amount_raw = detected_claim_amount
            detected_claim_evidence = (
                f"ASR adicional {recovered['inicio']:g}–{recovered['fin']:g}s: "
                + " | ".join(a["texto"] for a in recovered["attempts"]))
            detected_amount_role = "OFERTA RECUPERADA ASR - REVISAR"
            amount_asr_normalized = False
        financial_plan_text = norm(reviewed_plan['evidence'] if reviewed_plan else active_negotiation['plan_text'])
        plan = installment_plan(financial_plan_text, monetary_mentions(financial_plan_text))
        if active_negotiation['plan_scope_proven'] or reviewed_plan:
            # Rebuild every supported plan form within the active evidence.
            # Resetting only the old multipayment flag discarded coordinated
            # amounts such as «mil hoy y dos mil mañana» in the new closure.
            scoped_mentions = monetary_mentions(financial_plan_text)
            from app.services.payment_sequence_evidence import bounded_two_payment_sequence
            scoped_sequence = bounded_two_payment_sequence(financial_plan_text,
                [(0, 0, mention) for mention in scoped_mentions])
            multi_payment_detected = bool(scoped_sequence)
            multi_payment_amounts = scoped_sequence
            multi_payment_total = sum(scoped_sequence) if scoped_sequence else None
        if accepted_schedule['confirmed']:
            plan={'amounts':accepted_schedule['amounts'],'total':accepted_schedule['total'],
                'method':accepted_schedule['method'],'evidence':[{'text':accepted_schedule['evidence']}],
                'conflicts':[],'review_required':False}
        accepted_mentions = monetary_mentions(norm(commitment_confirmation["evidence"])) if confirms_commitment else []
        from app.services.payment_sequence_evidence import accepted_amount_values
        accepted_amounts = (set(accepted_schedule['amounts']) if accepted_schedule['confirmed'] else
            accepted_amount_values(commitment_confirmation['evidence'], accepted_mentions))
        if plan["amounts"] and accepted_amounts and not accepted_amounts.issubset(set(plan["amounts"])):
            plan["review_required"] = True
            plan["conflicts"].append({"accepted_amounts": sorted(accepted_amounts), "plan_amounts": plan["amounts"]})
        detected_balance_amount, detected_balance_evidence, plan, financial_review = apply_financial_review(
            context.get("_financial_source"), context.get("_financial_review"),
            detected_balance_amount, detected_balance_evidence, plan)
        from app.services.operational_outcome_resolution import final_plan_amounts_accepted
        if final_plan_amounts_accepted(text,commitment_confirmation,plan):
            confirmed_agreement_amount=True
        # La aceptación explícita de la recapitulación («tres pagos de 2000
        # los días 23, 30 y 7, ¿correcto? Sí») confirma el importe del plan.
        # Las fechas ya se excluyeron de accepted_amounts. No elimina
        # revisiones por plazo, discrepancias financieras o privacidad.
        accepted_recap = norm(commitment_confirmation.get('evidence') or '')
        if (commitment_confirmation.get('accepted') and plan.get('amounts')
                and not plan.get('review_required') and accepted_amounts
                and accepted_amounts.issubset(set(plan['amounts']))
                and re.search(r'\b(?:correcto|de acuerdo|acepta|confirmamos)\b[^.!]{0,35}\bsi\b',
                              accepted_recap)):
            confirmed_agreement_amount = True
        if financial_review.get('installments_applied') and plan.get('human_confirmed_final_plan'):
            confirmed_agreement_amount=bool(confirms_commitment and plan['amounts'])
        if plan["amounts"]:
            multi_payment_detected = True
            multi_payment_amounts = plan["amounts"]
            multi_payment_total = plan["total"]
        elif confirms_commitment:
            if len(accepted_amounts) == 1:
                detected_claim_amount = next(iter(accepted_amounts))
                detected_claim_evidence = accepted_mentions[-1][3]
                detected_amount_raw = detected_claim_amount
                detected_amount_role = "PAGO NEGOCIADO"
                amount_asr_normalized = False
                multi_payment_detected = False
                multi_payment_amounts = []
                multi_payment_total = None

        # Una liquidación total en parcialidades debe cuadrar con el saldo total.
        # Para regularización por mínimo, el saldo total NO es el importe exigible.
        multi_payment_balance_mismatch = bool(
            multi_payment_detected and multi_payment_total is not None
            and total_expected is not None
            and (total_liquidation_wording or liquidation_words)
            and not (mora in LIQUIDATION_MORAS and minimum_expected is not None
                     and minimum_expected <= multi_payment_total <= total_expected)
            and abs(multi_payment_total - total_expected) > 0.01
        )
        if multi_payment_detected and multi_payment_total is not None:
            detected_claim_amount = multi_payment_total
            detected_claim_evidence = " + ".join(f"{v:g}" for v in multi_payment_amounts)
            detected_amount_raw = multi_payment_total
            amount_asr_normalized = False
            detected_amount_role = "NEGOCIACION MULTIPAGO"

        elif detected_balance_amount is not None and detected_claim_amount is None:
            # Existe dinero en la llamada, pero solo atribuible al saldo informado.
            detected_amount_role = "SALDO INFORMADO"
            detected_claim_evidence = detected_balance_evidence

        if final_own_terms and not multi_payment_detected:
            detected_claim_amount=final_own_terms['amount'];detected_amount_raw=detected_claim_amount
            detected_claim_evidence=final_own_terms['evidence'];amount_asr_normalized=False
            detected_amount_role='IMPORTE_PROPIO_DEL_CIERRE_ACTUAL'
        if reviewed_plan:
            # Entra antes de validar importes, política, penalizaciones y
            # estatus; no es una aprobación ni una reetiqueta posterior.
            detected_claim_amount=reviewed_plan['amount'];detected_claim_span=None
            detected_amount_raw=detected_claim_amount;amount_asr_normalized=False
            detected_claim_evidence=reviewed_plan['evidence']
            detected_amount_role='PAGO CONFIRMADO EN RELECTURAS VINCULADAS'
            multi_payment_detected=bool(reviewed_plan.get('amounts'));multi_payment_amounts=reviewed_plan.get('amounts',[]);multi_payment_total=reviewed_plan['amount'] if multi_payment_detected else None
        amount_validation = "NO APLICA"
        amount_reason = ""
        amount_invalid = False
        amount_review = False
        explicit_partial_exception = bool(partial_payment and partial_explanation)
        # Las aclaraciones negativas obligatorias ("no queda al corriente",
        # "no liquida") no deben convertirse ellas mismas en una afirmación positiva.
        positive_effect_for_partial = bool(re.search(
            r"(?<!no\s)(?:se\s+pone\s+al\s+corriente|queda\s+al\s+corriente|regulariza(?:r)?\s+(?:su\s+)?cuenta|liquida(?:r)?\s+(?:su\s+|la\s+)?cuenta|queda\s+en\s+ceros)",
            source_norm,
        ))

        balance_validation = "NO APLICA"
        balance_reason = ""
        balance_correction_conflict = False
        if explicit_balance_corrections:
            last_correction = explicit_balance_corrections[-1]
            for _, candidate in balance_amount_candidates:
                explicit_later = re.search(r'\bsaldo(?: total| pendiente| vencido)?(?: (?:por|la|cantidad|de|es|asciende|a)){0,7}\s*$', source_norm[max(0,candidate[0]-110):candidate[0]])
                if (candidate[0] > last_correction['end'] and explicit_later
                        and abs(candidate[2]-last_correction['amount']) > .009):
                    balance_correction_conflict = True
        if detected_balance_amount is not None and total_expected is not None:
            if detected_balance_amount > total_expected + 0.009:
                balance_validation = "SALDO INFORMADO INCORRECTO - EXCEDE SALDO TOTAL"
                balance_reason = (f"Saldo informado {detected_balance_amount:g} excede el saldo total de Excel "
                                  f"{total_expected:g} por {detected_balance_amount-total_expected:g}.")
            elif detected_balance_amount + 0.009 < total_expected:
                balance_validation = "SALDO INFORMADO DIFERENTE AL SALDO TOTAL"
                balance_reason = (f"Saldo informado {detected_balance_amount:g} difiere del saldo total de Excel "
                                  f"{total_expected:g} por {detected_balance_amount-total_expected:g}.")
            else:
                balance_validation = "SALDO INFORMADO CORRECTO"
                balance_reason = f"Saldo informado {detected_balance_amount:g} coincide con el saldo total de Excel {total_expected:g}."

        if balance_correction_conflict:
            balance_validation = 'REVISAR - SALDOS CONTRADICTORIOS TRAS CORRECCION'
            balance_reason = 'Se corrigió un saldo y después se declaró otro distinto; confirmar el saldo final en audio.'

        # Un reporte previo ligado por posiciones no se transforma en monto
        # negociado porque después el cliente no acepte completar diferencia.
        # El mismo valor propuesto en otro turno conserva su validación propia.
        reported_claim_only = bool(detected_claim_span and not confirms_commitment
            and not multi_payment_detected and not recovered_amounts
            and not prior_payment_binding['review_required']
            and any(e.get('start') is not None and e.get('end') is not None
                and e['start'] <= detected_claim_span[0] and detected_claim_span[1] <= e['end']
                and abs(float(e.get('amount', -1)) - float(detected_claim_amount or 0)) < .01
                for e in prior_payment_binding.get('evidence', [])))
        historical_statement_only=bool(detected_claim_span and not confirms_commitment
            and not multi_payment_detected and not recovered_amounts
            and (re.search(r'\b(?:mi pago me volvio a llegar|(?:antes|anteriormente) me (?:cobraban|solicitaban))\b[^.!?]{0,65}$',
                source_norm[max(0,detected_claim_span[0]-120):detected_claim_span[0]])
                or re.search(r'\bhace (?:(?:menos|mas) de )?(?:un|dos|tres|\d+) mes(?:es)? '
                    r'(?:tenia|tuve) que pagar\s*$',
                    source_norm[max(0,detected_claim_span[0]-120):detected_claim_span[0]])))
        # Una conversación con tercero no acredita un convenio ni un pago
        # negociado por el titular. Los montos permanecen disponibles para
        # verificar posible divulgación indebida en privacy_validation.
        third_party_financial_context = (
            contact_type in {"TERCERO", "TERCERO / FAMILIAR", "TERCERO / TRABAJO"}
            and not requires_new_negotiation_validation
        )
        if third_party_financial_context:
            amount_validation = ("INFORMATIVO - IMPORTE EN CONTACTO CON TERCERO"if money_mentions else "NO APLICA")
            amount_reason = (
                "Importe mencionado durante contacto con tercero: no acredita "
                "negociación con titular. Conservar alertas de privacidad y recado."
            )
            amount_review = False
            amount_invalid = False
        elif data_inconsistency:
            amount_validation = "REVISAR - DATOS DE ORIGEN INCONSISTENTES"
            amount_reason = f"Pago mínimo ({minimum_expected:g}) mayor que saldo total ({total_expected:g}); revisar Excel/origen antes de penalizar."
            amount_review = True
        elif plan["review_required"]:
            amount_validation = "REVISAR - PARCIALIDADES CON IMPORTES CONTRADICTORIOS"
            amount_reason = "Se mencionan importes distintos para la misma parcialidad; confirmar el acuerdo final en audio."
            amount_review = True
        elif (not requires_new_negotiation_validation and detected_claim_amount is not None
                and ((minimum_expected is not None and detected_claim_amount<minimum_expected)
                     or (total_expected is not None and detected_claim_amount>total_expected))
                and not new_payment_proposals
                and not agent_statement(text,segments,
                    r"\b(?:tiene|tendria|tendriamos|necesita) que (?:realizar|aplicar|cubrir|hacer) (?:un |el |su )?(?:pago|deposito)\b")
                and (payment_confirmation_case or reported_claim_only or historical_statement_only or dispute_guidance
                     or (pending_decision or {}).get('method')=='ACCOUNT_DISPUTE')):
            # Un pago previo o una compra discutida no es el importe de un
            # convenio nuevo. El comprobante incierto y los saldos informados
            # se validan aparte; no se inventa cobertura del mínimo.
            amount_validation = "INFORMATIVO - IMPORTE HISTORICO O DISPUTADO"
            amount_reason = "No se compara un antecedente o compra disputada como pago negociado vigente."
            if reported_claim_only:
                detected_amount_role = 'PAGO PREVIO REPORTADO'
        elif detected_claim_amount is not None and total_expected is not None and detected_claim_amount > total_expected + 0.009:
            amount_validation = "INVALIDA - MONTO EXCEDE SALDO TOTAL"
            amount_reason = f"Monto negociado {detected_claim_amount:g} excede el saldo total {total_expected:g}."
            amount_invalid = True
        elif (mora in LIQUIDATION_MORAS and total_liquidation_wording and detected_claim_amount is not None
              and (minimum_expected is None or total_expected is None)):
            amount_validation = "REVISAR - REFERENCIA FINANCIERA INCOMPLETA"
            amount_reason = "Para cotejar la liquidación por mora se requieren pago_minimo y saldo_total de origen."
            amount_review = True
        elif detected_claim_amount is not None and minimum_expected is not None and detected_claim_amount + 0.009 < minimum_expected:
            if explicit_partial_exception and not positive_effect_for_partial:
                amount_validation = "VALIDA - PAGO PARCIAL EXPLICITO"
                amount_reason = f"Monto parcial {detected_claim_amount:g} menor al mínimo {minimum_expected:g}; permitido únicamente como abono parcial sin afirmar regularización ni liquidación."
            else:
                # v3.6.18: un importe aislado por debajo del mínimo no se convierte
                # en falla financiera bloqueante si no quedó confirmada una promesa
                # (fecha/compromiso). En ese escenario puede ser saldo, antecedente,
                # abono previo o ASR ambiguo y se envía a revisión.
                if not confirms_payment_date or not confirms_commitment:
                    amount_validation = "REVISAR - MONTO MENOR AL MINIMO SIN COMPROMISO CONFIRMADO"
                    amount_reason = f"Se detectó {detected_claim_amount:g}, menor al mínimo {minimum_expected:g}, pero no hay fecha y compromiso suficientemente confirmados para declarar una negociación inválida."
                    amount_review = True
                else:
                    amount_validation = "INVALIDA - MONTO MENOR AL MINIMO"
                    amount_reason = f"Monto negociado {detected_claim_amount:g} menor al pago mínimo requerido {minimum_expected:g}. Solo se permite si se identifica y explica expresamente como pago parcial sin regularizar ni liquidar."
                    amount_invalid = True
        elif detected_claim_amount is not None:
            # El usuario aclara que pago_minimo es la referencia para liquidar
            # en 3HN–A; no exigir el saldo total ni otro dato de autorización.
            if mora in LIQUIDATION_MORAS and minimum_expected is not None and total_expected is not None:
                amount_validation = "VALIDA - MINIMO DE LIQUIDACION SEGUN MORA"
                amount_reason = (f"En {mora}, pago_minimo de Excel ({minimum_expected:g}) es la referencia de liquidación; "
                                 f"la oferta de {detected_claim_amount:g} cubre el mínimo sin exceder el saldo total.")
            elif total_liquidation_wording and mora_policy["mode"] == "MORA_NO_CONFIGURADA":
                amount_validation = "REVISAR - MORA SIN POLITICA DE LIQUIDACION"
                amount_reason = "No se conoce la mora para determinar si el mínimo permite liquidar o solo cubrir mensualidad vencida."
                amount_review = True
            elif total_liquidation_wording and total_expected is not None and detected_claim_amount + 0.009 < total_expected:
                discount_wording = any_of(["descuento", "bonificacion", "bonificación", "quita"])
                if discount_wording:
                    amount_validation = "REVISAR - DESCUENTO NO VERIFICABLE"
                    amount_reason = f"Se ofrece liquidación por {detected_claim_amount:g} frente a saldo total {total_expected:g}; requiere validar descuento autorizado."
                    amount_review = True
                else:
                    amount_validation = "INVALIDA - LIQUIDACION TOTAL INSUFICIENTE"
                    amount_reason = f"Monto negociado {detected_claim_amount:g} está dentro del rango mínimo-total, pero no cubre el saldo total {total_expected:g} para afirmar liquidación total."
                    amount_invalid = True
            else:
                amount_validation = "VALIDA"
                if minimum_expected is not None and total_expected is not None:
                    amount_reason = f"Monto negociado {detected_claim_amount:g} se encuentra entre el pago mínimo {minimum_expected:g} y el saldo total {total_expected:g}."
                else:
                    amount_reason = f"Monto negociado identificado: {detected_claim_amount:g}."
        elif detected_claim_amount is None and balance_validation.startswith("SALDO INFORMADO INCORRECTO"):
            # v3.6.11: un saldo mal informado es una inconsistencia de información,
            # no una NEGOCIACIÓN INVÁLIDA si no existe monto negociado confirmado.
            amount_validation = balance_validation
            amount_reason = balance_reason
            amount_review = True
        elif requires_new_negotiation_validation and money_mentions:
            amount_validation = "REVISAR - MONTO NEGOCIADO NO CONFIRMADO"
            amount_reason = "Se detectaron importes en la llamada, pero no fue posible atribuir ninguno a una propuesta/compromiso de pago. Mencionar el saldo total no confirma el monto negociado."
            amount_review = True
        elif financial_claim and (minimum_expected or total_expected):
            amount_validation = "REVISAR - MONTO NO ATRIBUIBLE"
            amount_reason = "Hay una afirmación de regularización/liquidación, pero no se pudo atribuir con seguridad un monto negociado a esa afirmación."
            amount_review = True

        # Una propuesta válida no acredita que un saldo informado diferente
        # sea correcto. La discrepancia requiere revisión, sin convertirla en
        # una falla grave automática ni ocultarla detrás del nuevo importe.
        if not third_party_financial_context and fragmented_balance_evidence and not amount_invalid:
            amount_review = True
            amount_reason = 'El saldo contiene una cifra ASR fragmentada; verificar el importe en audio sin completarlo desde Excel.'
        if not third_party_financial_context and balance_correction_conflict and not amount_invalid:
            amount_review = True
            amount_reason = balance_reason
        if not third_party_financial_context and balance_validation == "SALDO INFORMADO DIFERENTE AL SALDO TOTAL" and not amount_invalid:
            amount_review = True
            amount_validation = "REVISAR - SALDO INFORMADO DIFERENTE"
            amount_reason = balance_reason
        if (not third_party_financial_context and not amount_invalid and detected_claim_amount is None and agent_statement(text, segments,
                r"\b(?:se le esta ofreciendo|le ofrecemos|le ofrezco) un descuento\b")):
            amount_review = True
            amount_validation = "REVISAR - IMPORTE DEL DESCUENTO NO CONFIRMADO"
            amount_reason = "Se ofrece un descuento, pero no se confirmó un importe atribuible a esa propuesta."

        schedule_dates = installment_dates(financial_plan_text, lambda fragment:
            cls._extract_payment_promise_date_details(fragment, call_date),expected_count=len(plan["amounts"]),
            accepted_evidence=commitment_confirmation['evidence']if confirms_commitment else '',
            call_date=parsed_call_date) if plan["amounts"] and not payment_confirmation_case else []
        if accepted_schedule['confirmed'] and plan['method']==accepted_schedule['method']:
            schedule_dates=accepted_schedule['dates']
        if len(schedule_dates) >= 2:
            last_installment = max(schedule_dates, key=lambda item: item["date"])
            promise_date = date.fromisoformat(last_installment["date"])
            promise_date_text = last_installment["text"]
            promise_date_evidence = last_installment["evidence"]
        installment_window = (two_installment_window(schedule_dates, parsed_call_date, parsed_due_date,
                              second_anchor="FIRST_PAYMENT") if mora_policy["uses_cut"]
                              else {"applies": False, "valid": False, "reasons": []})
        if installment_window.get("first_payment_valid"):
            mora_policy["window_end"] = installment_window["second_window_end"]
            mora_policy["installment_exception_source"] = "Usuario: primero dentro de tres días; segundo hasta siete días desde el primero, sin exceder vencimiento"
        # Un mes aislado y antiguo no acredita por sí mismo el año siguiente.
        # Se conserva la fecha calculada como candidato, nunca como falta grave
        # confirmada cuando el año no se expresó y el salto excede 90 días.
        date_year_rollover_review = bool(
            promise_date and parsed_call_date and promise_date.year > parsed_call_date.year
            and (promise_date - parsed_call_date).days > 90
            and not re.search(r"\b20\d{2}\b|\b(?:proximo ano|ano (?:proximo|que viene)|ano entrante)\b",
                              norm(promise_date_evidence)))
        commitment_text=norm(commitment_confirmation.get('evidence')or'')
        commitment_at=source_norm.rfind(commitment_text)if commitment_text else -1
        unaccepted_amount_after_decision=bool(confirms_commitment and not confirmed_agreement_amount
            and detected_claim_span and commitment_at>=0
            and detected_claim_span[0]>=commitment_at+len(commitment_text))
        from app.services.negotiation_chronology import handoffs,payment_purpose
        negotiation_validation = {
            'source':'LOCAL_AUDIO_CONTEXT' if reviewed_plan else 'PRIMARY_TRANSCRIPT',
            'active_negotiation':active_negotiation,
            'learned_plan_input':learned_plan,
            'handoffs':handoffs(text),
            'payment_purpose':payment_purpose(commitment_confirmation.get('evidence','')),
            'reviewed_payment_plan':({**reviewed_plan,'date':reviewed_plan['date'].isoformat()} if reviewed_plan else None),
            "mora_payment_policy": mora_policy,
            "installment_dates": schedule_dates,
            "installment_window": installment_window,
            "assignment": mora,
            "assignment_date": assignment_date,
            "limit_date": limit_date,
            "due_date": due_date,
            "call_date": call_date,
            "cut_applied": cut_applied,
            "calculated_payment_date": calculated_payment_date.isoformat() if calculated_payment_date else None,
            "promise_date": promise_date.isoformat() if promise_date else None,
            "promise_date_text": promise_date_text,
            "promise_date_evidence": promise_date_evidence,
            "promise_date_confirmed_from_call": bool(promise_date and promise_date_evidence and confirms_commitment and not date_year_rollover_review),
            "date_year_rollover_review": date_year_rollover_review,
            "commitment_evidence": commitment_confirmation,
            "accepted_schedule": accepted_schedule,
            "final_validation_confirmation": final_validation,
            "installment_validation": plan,
            "financial_review": financial_review,
            "date_rule": None,
            "date_effect": None,
            "is_negotiation": bool(requires_new_negotiation_validation and confirms_commitment
                and promise_date is not None and confirmed_agreement_amount),
            "quality_stage_applicable": requires_new_negotiation_validation,
            "financial_validation_applicable": bool(requires_new_negotiation_validation or payment_confirmation_case or detected_claim_amount is not None or detected_balance_amount is not None or amount_review),
            "dispute_guidance": dispute_guidance,
            "pending_decision": pending_decision,
            "payment_already_made": payment_already_made,
            "completed_payment_evidence": completed_payment_confirmation,
            "prior_payment_evidence": prior_payment_evidence,
            "prior_payment_amounts": prior_payment_amounts,
            "prior_payment_total": prior_payment_total,
            "prior_payment_covers_minimum": prior_payment_covers_minimum,
            "reported_payment_management": reported_management,
            "prior_payment_amount_validation": prior_payment_binding,
            "reported_payment_amount_pending": reported_amount_pending,
            "remaining_minimum_required": (max(0.0, minimum_expected - prior_payment_total) if minimum_expected is not None and prior_payment_total is not None else None),
            "negotiation_attempt_detected": negotiation_attempt,
            "missing_collection_attempt_penalty": missing_collection_attempt,
            "visit_management_detected": visit_management_context,
            "prohibited_visit_wording": prohibited_visit_wording,
            "payment_registration_detected": payment_registration,
            "payment_confirmation_case": payment_confirmation_case,
            "payment_lifecycle_events": payment_lifecycle_events,
            "payment_followup_case": payment_followup_case,
            "prior_payment_with_current_decline": prior_payment_with_current_decline,
            "prior_payment_with_current_condition": prior_payment_with_current_condition,
            "unaccepted_new_payment_instruction": unaccepted_new_payment_instruction,
            "new_payment_proposal_evidence": new_payment_proposals,
            "liquidation_detected": liquidation_words,
            "liquidation_attribution": liquidation_attribution,
            "liquidation_offer_review_required": liquidation_offer_review_required,
            "liquidation_offer_evidence": liquidation_offer_evidence,
            "holder_liquidation_report": holder_liquidation_report,
            "liquidation_allowed": mora not in restricted_liquidation_moras,
            "amount_confirmed": bool(detected_claim_amount is not None),
            "agreement_amount_confirmed": bool(confirmed_agreement_amount),
            "unaccepted_amount_after_decision":unaccepted_amount_after_decision,
            "payment_date_confirmed": confirms_payment_date,
            "commitment_confirmed": confirms_commitment,
            "regularization_wording": regularization_wording,
            "monthly_due_wording": monthly_due_wording,
            "partial_payment": partial_payment,
            "partial_explanation": partial_explanation,
            "liquidation_regularization_conflict": liquidation_regularization_conflict,
            "overdue_liquidation_wording": overdue_liquidation_wording,
            "overdue_liquidation_valid_context": overdue_liquidation_valid_context,
            "total_liquidation_wording": total_liquidation_wording,
            "liquidation_effect_asr_variant": liquidation_effect_asr_variant,
            "credit_reactivation_wording": credit_reactivation_wording,
            "high_mora_credit_reactivation": high_mora_credit_reactivation,
            "monto_detectado": detected_claim_amount,
            "importes_confirmados_contexto": current_amount_events,
            "monto_transcrito": detected_amount_raw,
            "monto_normalizado_asr": bool(amount_asr_normalized),
            "evidencia_monto": detected_claim_evidence,
            "tipo_monto_detectado": detected_amount_role,
            "multipago_detectado": bool(multi_payment_detected),
            "montos_multipago": multi_payment_amounts if multi_payment_detected else [],
            "total_multipago": multi_payment_total,
            "saldo_informado_detectado": detected_balance_amount,
            "correcciones_saldo_explicitas": explicit_balance_corrections,
            "saldo_contradictorio_tras_correccion": balance_correction_conflict,
            "saldo_fragmentado_evidencia": fragmented_balance_evidence,
            "evidencia_saldo_informado": detected_balance_evidence,
            "validacion_saldo_informado": balance_validation,
            "motivo_validacion_saldo_informado": balance_reason,
            "pago_minimo_esperado": minimum_expected,
            "saldo_total_esperado": total_expected,
            "validacion_monto": amount_validation,
            "motivo_validacion_monto": amount_reason,
            "datos_saldo_inconsistentes": data_inconsistency,
            "amount_invalid": bool(amount_invalid),
            # v3.6.14: hard_invalid identifica exclusivamente una violación
            # financiera confirmada. Falta de fecha/monto o incertidumbre no son
            # por sí mismas NEGOCIACION_INVALIDA.
            "hard_invalid": False,
            "review_required": bool(amount_review),
            "valid": True,
            "reasons": [],
        }

        # v3.6.11 · una llamada que el propio motor NO identifica como nueva
        # negociación no puede terminar como NEGOCIACION_INVALIDA por un monto aislado.
        # En ese escenario el importe queda como evidencia informativa y, si hace falta,
        # pasa a REVISAR; la invalidez financiera solo bloquea una negociación real.
        if amount_invalid and not requires_new_negotiation_validation:
            amount_invalid = False
            amount_review = True
            negotiation_validation["amount_invalid"] = False
            negotiation_validation["review_required"] = True
            negotiation_validation["validacion_monto"] = "REVISAR - IMPORTE SIN NUEVA NEGOCIACION"
            negotiation_validation["motivo_validacion_monto"] = (
                "Se detectó un importe fuera del rango esperado, pero no se confirmó una nueva negociación. "
                "No corresponde clasificarlo como negociación inválida sin propuesta/compromiso de pago."
            )
            amount_reason = negotiation_validation["motivo_validacion_monto"]

        # v3.6.14 · Separación definitiva entre invalidez financiera y revisión.
        # hard_invalid solo se activa por una regla financiera confirmada.
        negotiation_validation["hard_invalid"] = bool(
            amount_invalid or liquidation_forbidden
        )

        if amount_invalid:
            negotiation_validation["valid"] = False
            negotiation_validation["reasons"].append(amount_reason)
        elif amount_review:
            negotiation_validation["valid"] = False
            negotiation_validation["reasons"].append(amount_reason)

        from app.services.current_payment_amounts import instruction_amount_conflicts
        instruction_conflicts=(instruction_amount_conflicts(current_amount_events)
            if requires_new_negotiation_validation and not multi_payment_detected else [])
        negotiation_validation['payment_instruction_amount_conflicts']=instruction_conflicts
        if instruction_conflicts:
            negotiation_validation['valid']=False
            negotiation_validation['review_required']=True
            conflict=instruction_conflicts[-1]
            negotiation_validation['reasons'].append(
                f"El importe que se indica ingresar ({conflict['instruction_amount']:g}) difiere del aceptado ({conflict['accepted_amount']:g}); confirmar la corrección en audio.")

        if contact_type=='TITULAR'and ((reported_amount_pending and not payment_followup_case)
                or (payment_confirmation_case and prior_payment_binding["review_required"])):
            negotiation_validation["valid"] = False
            negotiation_validation["review_required"] = True
            negotiation_validation["reasons"].append(prior_payment_binding["reason"] or
                "Pago reportado sin importe y mínimo comparables; confirmar comprobante antes de dar cobertura por acreditada.")
        pure_paid_followup=bool(contact_type=='TITULAR'and payment_followup_case and not reported_management['has_collection_action'] and not new_payment_proposals and not unaccepted_new_payment_instruction
            and not prior_payment_with_current_decline and not prior_payment_with_current_condition)
        negotiation_validation['followup_coverage_validation']={
            'applies':pure_paid_followup,'reported_payment':prior_payment_total,'required_minimum':minimum_for_attempt,
            'confirmed_failure':bool(pure_paid_followup and not data_inconsistency
                and prior_payment_total is not None and minimum_for_attempt is not None and minimum_for_attempt>0
                and prior_payment_total+.009<minimum_for_attempt and not prior_payment_binding['review_required']),
            'reason':'El pago reportado es menor al mínimo de origen y el seguimiento no gestiona un complemento vigente.'}
        if pure_paid_followup and not prior_payment_covers_minimum:
            negotiation_validation['valid']=False
            negotiation_validation['review_required']=True
            negotiation_validation['reasons'].append('El seguimiento no demuestra que el pago reportado cubra el mínimo del Excel; confirmar importe y cobertura, sin acreditar el pago bancario.')
        if unaccepted_new_payment_instruction and not shortfall_managed_without_acceptance:
            negotiation_validation['valid']=False
            negotiation_validation['review_required']=True
            negotiation_validation['reasons'].append(
                'Se reporta pago previo y además se instruye un pago nuevo sin aceptación confirmada; revisar negociación vigente.')
        from app.services.accepted_schedule_evidence import unresolved_remainder_dates
        remainder_dates=unresolved_remainder_dates(text,segments)
        if requires_new_negotiation_validation and confirms_commitment and not accepted_schedule['confirmed'] and remainder_dates:
            negotiation_validation['valid']=False
            negotiation_validation['review_required']=True
            negotiation_validation['remainder_date_evidence']=remainder_dates
            negotiation_validation['reasons'].append('El remanente tiene dos fechas alternativas sin un plan final confirmado: '+remainder_dates[-1]['text'])

        if liquidation_forbidden:
            negotiation_validation["valid"] = False
            negotiation_validation["reasons"].append(
                f"Liquidación prohibida para la asignación {mora}."
            )
        if liquidation_offer_review_required:
            negotiation_validation["valid"] = False
            negotiation_validation["review_required"] = True
            negotiation_validation["reasons"].append(
                "Posible liquidación total sin atribución u oferta confirmada; revisar audio.")
        if requires_new_negotiation_validation and detected_claim_amount is None:
            negotiation_validation["valid"] = False
            negotiation_validation["reasons"].append(
                "No se pudo confirmar un monto negociado atribuible a la propuesta/compromiso de pago."
            )
        if requires_new_negotiation_validation and not confirms_payment_date:
            negotiation_validation["valid"] = False
            negotiation_validation["reasons"].append(
                "No se pudo confirmar la fecha de pago."
            )
        # v3.6.11: la regla de pago parcial solo invalida una NUEVA negociación.
        # Un importe histórico/informativo o un pago ya realizado no debe activar
        # esta causa por sí solo.
        if requires_new_negotiation_validation and partial_payment and not partial_explanation:
            negotiation_validation["valid"] = False
            negotiation_validation["reasons"].append(
                "Pago parcial sin explicación obligatoria."
            )


        if liquidation_regularization_conflict:
            negotiation_validation["valid"] = False
            negotiation_validation["reasons"].append(
                "La llamada presenta el pago como liquidación y también con un "
                "efecto que deja saldo/cubre vencido/regulariza; requiere revisión."
            )

        if high_mora_credit_reactivation:
            negotiation_validation["valid"] = False
            negotiation_validation["reasons"].append(
                "RN007: en mora alta se detectó una referencia a reactivación, "
                "recuperación o nuevo uso del crédito; requiere revisión."
            )

        if (mora in LIQUIDATION_MORAS and not payment_confirmation_case
                and agent_statement(text, segments,
                    r"\b(?:se pone al corriente|queda al corriente|regulariza su cuenta|"
                    r"cubre (?:la |una |solo la )?mensualidad vencida)\b")):
            negotiation_validation["valid"] = False
            negotiation_validation["review_required"] = True
            negotiation_validation["reasons"].append(
                f"En {mora} el mínimo corresponde a liquidación; se describe un efecto de regularización o mensualidad vencida.")

        # ---------------------------------------------------------
        # RF001-RF014 · REGLAS DE FECHAS DEL MANUAL OPERATIVO
        # ---------------------------------------------------------
        rf_by_mora = {
            "1PV": "RF001",
            "1FLP": "RF002",
            "2PV": "RF003",
            "3PV": "RF004",
            "3HN": "RF005",
            "4PV": "RF006",
            "5PV": "RF007",
            "6PV": "RF008",
            "C1": "RF009",
            "C2": "RF010",
            "C3": "RF011",
            "C4": "RF012",
            "B": "RF013",
            "A": "RF014",
        }

        rf_id = rf_by_mora.get(mora)
        negotiation_validation["date_rule"] = rf_id

        if requires_new_negotiation_validation and confirms_commitment and mora_policy["mode"] != "MORA_NO_CONFIGURADA":
            if not parsed_call_date or not promise_date:
                negotiation_validation["valid"] = False
                negotiation_validation["reasons"].append("Faltan fecha de llamada o promesa interpretable para validar el plazo por mora.")
            if not parsed_due_date:
                negotiation_validation["valid"] = False
                negotiation_validation["reasons"].append("Falta el vencimiento de origen para validar la negociación.")
            if mora_policy["uses_cut"] and parsed_limit_date is None:
                negotiation_validation["valid"] = False
                negotiation_validation["reasons"].append("Falta corte válido para determinar el efecto de regularización o mensualidad vencida.")

        if requires_new_negotiation_validation and confirms_commitment and promise_date:
            window_end = cls._parse_context_date(mora_policy["window_end"])
            if parsed_call_date and promise_date < parsed_call_date:
                negotiation_validation["valid"] = False
                negotiation_validation["reasons"].append("La fecha de una nueva promesa es anterior a la llamada.")
            if mora_policy["mode"] == "MES_DE_LLAMADA":
                if not parsed_call_date or not window_end:
                    negotiation_validation["valid"] = False
                    negotiation_validation["reasons"].append("Falta la fecha de llamada para validar el mes de liquidación.")
                elif promise_date.year != parsed_call_date.year or promise_date.month != parsed_call_date.month:
                    negotiation_validation["valid"] = False
                    negotiation_validation["reasons"].append(
                        f"Liquidación {mora}: la promesa {promise_date.isoformat()} queda fuera del mes de la llamada; "
                        f"el vencimiento posterior no amplía el plazo {window_end.isoformat()}.")
            elif mora_policy["mode"] == "CORTE_Y_VENCIMIENTO":
                if installment_window["applies"]:
                    if not installment_window["valid"]:
                        negotiation_validation["valid"] = False
                        negotiation_validation["reasons"].extend(installment_window["reasons"])
                elif parsed_call_date and promise_date > parsed_call_date+timedelta(days=3):
                    negotiation_validation["valid"] = False
                    negotiation_validation["reasons"].append("RN004: la promesa excede los tres días posteriores a la llamada.")

        if date_year_rollover_review:
            negotiation_validation['valid'] = False
            negotiation_validation['review_required'] = True
            negotiation_validation['reasons'].append('Mes de pago interpretado en un año posterior sin año explícito y con salto mayor a 90 días; confirmar fecha y contexto en audio.')

        if requires_new_negotiation_validation and promise_date and parsed_due_date:
            if promise_date > parsed_due_date:
                negotiation_validation["valid"] = False
                negotiation_validation["date_effect"] = "NEGOCIACION INVALIDA"

                reason = (
                    f"{rf_id or 'RF'}: fecha de promesa "
                    f"{promise_date.isoformat()} posterior al vencimiento "
                    f"{parsed_due_date.isoformat()}."
                )
                negotiation_validation["reasons"].append(reason)

                if not confirms_commitment or not confirmed_agreement_amount or detected_claim_amount is None or plan["review_required"] or date_year_rollover_review:
                    negotiation_validation["reasons"].append("Confirmar aceptación del plan y sus fechas antes de atribuir falta grave.")
                else:
                    add_penalty(
                        "PEN005", "Fechas", reason, 100, True, [rf_id] if rf_id else [])

            elif mora in {"1PV", "2PV", "3PV"}:
                if parsed_limit_date and promise_date <= parsed_limit_date:
                    negotiation_validation["date_effect"] = "SE PONE AL CORRIENTE"

                elif parsed_limit_date and promise_date > parsed_limit_date:
                    negotiation_validation["date_effect"] = "CUBRE MENSUALIDAD VENCIDA"

                    if regularization_wording:
                        reason = (
                            f"PEN006/{rf_id}: la promesa es posterior a la fecha límite; "
                            "corresponde explicar que cubre mensualidad vencida, "
                            "no que se pone al corriente."
                        )
                        negotiation_validation["reasons"].append(reason)

                        add_penalty(
                            "PEN006",
                            "Negociación",
                            reason,
                            30,
                            False,
                            [rf_id] if rf_id else [],
                        )

            elif mora == "1FLP":
                negotiation_validation["date_effect"] = "CUBRE MENSUALIDAD VENCIDA"

            elif mora in {
                "3HN", "4PV", "5PV", "6PV",
                "C1", "C2", "C3", "C4", "B", "A",
            }:
                negotiation_validation["date_effect"] = (
                    "LIQUIDACION DENTRO DEL MES" if parsed_call_date and promise_date.year == parsed_call_date.year
                    and promise_date.month == parsed_call_date.month else "LIQUIDACION FUERA DEL MES")

        elif payment_confirmation_case and rf_id:
            # Pago ya realizado: no existe promesa futura que evaluar por RF.
            negotiation_validation["date_effect"] = "N/A"
            negotiation_validation["promise_date"] = None

        elif requires_new_negotiation_validation and rf_id and not promise_date:
            # Sin una fecha explícita de promesa no se inventa ni se penaliza RF/PEN005.
            negotiation_validation["date_effect"] = "FECHA DE PROMESA NO DETERMINADA"

        # ---------------------------------------------------------
        # SCORE Y RESULTADO FINAL
        # ---------------------------------------------------------
        if any(p["id"] == "PEN005" for p in penalties):
            negotiation_validation["hard_invalid"] = True
        from app.services.installment_validation import unresolved_accepted_plan
        unresolved_plan=unresolved_accepted_plan(
            financial_plan_text,plan,schedule_dates,[]if active_negotiation['plan_scope_proven'] or reviewed_plan else segments)
        negotiation_validation['unresolved_accepted_plan']=unresolved_plan
        if learned_plan and learned_plan.get('multi_part_unvalidated'):
            # Parcialidades del especialista sin parseo completo/creciente:
            # no se promueven ni se ocultan tras el compromiso general.
            negotiation_validation['review_required']=True
            negotiation_validation['valid']=False
            negotiation_validation['reasons'].append(
                'Plan de varias parcialidades sin importes/fechas validados por completo; revisar calendario antes de aprobar.')
        if contact_type=='TITULAR' and not payment_confirmation_case and unresolved_plan['review_required']:
            negotiation_validation['review_required']=True
            negotiation_validation['valid']=False
            negotiation_validation['reasons'].append(unresolved_plan['reason'])
        score = max(0.0, 100.0 - float(penalty_total))
        # Puntuar solo las penalizaciones observadas. La evidencia faltante
        # conserva su bloqueo REVISAR independiente; no inventa un descuento
        # hasta 79 puntos ni se convierte por ello en una aprobación.

        # Resolver el estatus una sola vez, después de validar el plan y las
        # confirmaciones humanas. La calidad y la seguridad conservan sus puertas.
        if contact_type == "TITULAR" and not detected_status:
            from app.services.operational_outcome_resolution import (
                prior_agreement_breached, offered_payment_alternatives)
            breach_evidence=prior_agreement_breached(text,segments)
            alternatives_before_hangup=offered_payment_alternatives(
                text,segments,before_hangup=True) if explicit_holder_hangup else {'confirmed':False}
            alternatives_after_breach=offered_payment_alternatives(text,segments) if breach_evidence else {'confirmed':False}
            agreement_evidence = bool(re.search(
                r"\b(?:gener(?:o|amos|are|amos)\s+(?:su\s+|el\s+)?convenio|"
                r"su\s+convenio\s+quedaria|quedamos\s+en\s+(?:tres|dos|3|2)\s+pagos|"
                r"confirmo\s+(?:su\s+)?convenio)\b", normalized
            ))
            refusal_evidence = full_payment_refusal(commitment_confirmation)
            no_date_evidence = recipient_statement(text, segments,
                r"\b(?:no\s+se\s+cuando\s+(?:pueda|voy\s+a)\s+pagar|"
                r"no\s+puedo\s+(?:dar|confirmar)\s+(?:una\s+)?fecha|"
                r"no\s+tengo\s+fecha|lo\s+voy\s+a\s+revisar)\b")
            # Aclaración 23/11: no convertir fecha fuera de política en
            # negativa del titular. Mantener convenio y falta de calidad.
            outside_due=bool(promise_date and parsed_due_date and promise_date>parsed_due_date)
            outside_month=bool(promise_date and parsed_call_date
                and mora_policy['mode']=='MES_DE_LLAMADA'
                and (promise_date.year,promise_date.month)!=(parsed_call_date.year,parsed_call_date.month))
            outside_three_days=bool(promise_date and parsed_call_date
                and mora_policy['mode']=='CORTE_Y_VENCIMIENTO'
                and mora_policy.get('window_end')
                and promise_date>date.fromisoformat(mora_policy['window_end']))
            date_outside_operational_policy=bool(
                confirms_commitment and confirmed_agreement_amount
                and not payment_confirmation_case
                and (outside_due or outside_month or outside_three_days))
            if explicit_holder_hangup:
                # Decisión 16: aun si aceptó monto y fecha, el cuelgue del
                # titular impide cerrar el convenio. Negativa expresa prevalece.
                if refusal_evidence:
                    detected_status="NEGATIVA DE PAGO"
                    status_evidence=commitment_confirmation["evidence"]
                    status_evidence_method="NEGATIVA_EXPRESA_ANTES_DE_COLGAR"
                elif alternatives_before_hangup.get('confirmed') or (
                        confirms_commitment and promise_date is not None):
                    detected_status="NO DEFINE FECHA DE PAGO"
                    status_evidence_method="ALTERNATIVAS_O_ACUERDO_INTERRUMPIDO_POR_CUELGUE"
                    status_evidence=(alternatives_before_hangup.get('evidence')
                        or commitment_confirmation.get('evidence') or
                        "El titular terminó la llamada antes de cerrar el compromiso.")
                else:
                    detected_status="TITULAR CUELGA"
                    status_evidence_method="CUELGUE_EXPRESO_SIN_ALTERNATIVAS"
                    status_evidence="El titular anunció que terminaría la llamada antes de recibir alternativas."
                status_detection_confidence="ALTA"
            elif date_outside_operational_policy:
                detected_status="CONVENIO"
                status_detection_confidence="ALTA"
                status_evidence=commitment_confirmation.get("evidence") or promise_date_evidence
                status_evidence_method="CONVENIO_CON_FECHA_FUERA_DE_POLITICA"
            elif promise_date is not None and confirms_commitment and confirmed_agreement_amount and not payment_confirmation_case:
                detected_status = "CONVENIO"
                status_detection_confidence = "ALTA"
                status_evidence = commitment_confirmation["evidence"]
                status_evidence_method = "COMPROMISO_ACEPTADO_CON_FECHA"
            elif (confirms_commitment and promise_date is not None
                  and unresolved_plan.get('review_required')
                  and not payment_confirmation_case):
                # Un plan de parcialidades aceptado sigue siendo CONVENIO aunque
                # falte validar su desglose. Conservar la revisión financiera;
                # no convertir automáticamente el acuerdo en NO DEFINE ni aprobarlo.
                detected_status = "CONVENIO"
                status_detection_confidence = "ALTA"
                status_evidence = (commitment_confirmation.get("evidence")
                    or unresolved_plan.get('reason')
                    or "Plan de parcialidades aceptado con desglose pendiente.")
                status_evidence_method = "CONVENIO_PARCIALIDADES_PENDIENTES_VALIDACION"
            elif confirms_commitment and (promise_date is not None or agreement_evidence) and not confirmed_agreement_amount:
                detected_status = "NO DEFINE FECHA DE PAGO"
                status_detection_confidence = "ALTA"
                status_evidence = commitment_confirmation["evidence"]
                status_evidence_method = "FECHA_O_INTENCION_SIN_MONTO_CONFIRMADO"
            elif confirms_commitment and promise_date is None and not payment_confirmation_case:
                detected_status="NO DEFINE FECHA DE PAGO"
                status_detection_confidence="ALTA"
                status_evidence=commitment_confirmation["evidence"]
                status_evidence_method="COMPROMISO_SIN_FECHA_CONFIRMADA"
            elif refusal_evidence and not confirms_commitment:
                detected_status="NEGATIVA DE PAGO"
                status_detection_confidence="ALTA"
                status_evidence=commitment_confirmation["evidence"]
                status_evidence_method="NEGATIVA_EXPLICITA_DEL_INTERLOCUTOR"
            elif breach_evidence and not confirms_commitment:
                options=bool(alternatives_after_breach.get('confirmed'))
                detected_status="NO DEFINE FECHA DE PAGO" if options else "CONVENIO INCUMPLIDO"
                status_detection_confidence="ALTA"
                status_evidence=(str(breach_evidence)+' / '+alternatives_after_breach['evidence']
                    if options else str(breach_evidence))
                status_evidence_method=("INCUMPLIMIENTO_CON_ALTERNATIVAS_SIN_ACUERDO" if options
                    else "INCUMPLIMIENTO_PREVIO_SIN_ALTERNATIVAS")
            elif (clarification_validation['confirmed'] and not confirms_commitment and not negotiation_attempt
                  and not(clarification_validation.get('active_dispute_followup') and payment_confirmation_case)):
                detected_status='ACLARACION'
                status_detection_confidence='ALTA' if clarification_validation.get('active_dispute_followup') else 'MEDIA'
                status_evidence=('Cancelación reportada por el interlocutor, folio aportado y registro en sistema para detener llamadas.'
                                 if clarification_validation.get('cancellation_followup') else
                                 'Pérdida de tarjeta reportada, folio confirmado y seguimiento de resolución.')
                status_evidence_method=clarification_validation['method']
                if clarification_validation.get('active_dispute_followup'):
                    status_evidence=clarification_validation['active_dispute_evidence']
            elif shortfall_managed_without_acceptance:
                detected_status = 'NO DEFINE FECHA DE PAGO'
                status_detection_confidence = 'ALTA'
                status_evidence_method = 'PAGO_PARCIAL_GESTIONADO_SIN_COMPLEMENTO_ACEPTADO'
                status_evidence = ' / '.join(u['text'] for u in completed_payment_confirmation['evidence'][:3])
                status_evidence += ' / ' + ' / '.join(u['text'] for u in reported_management['collection_evidence'])
            elif pending_decision:
                detected_status=pending_decision['detected_status']
                status_detection_confidence=pending_decision['confidence']
                status_evidence=pending_decision['evidence']
                status_evidence_method=pending_decision['method']
            elif (no_date_evidence or commitment_confirmation["declined"] or commitment_confirmation.get("conditional")) and (not payment_confirmation_case or prior_payment_with_current_decline or prior_payment_with_current_condition) and not confirms_commitment:
                detected_status = "NO DEFINE FECHA DE PAGO"
                status_detection_confidence = "ALTA"
                status_evidence = commitment_confirmation["evidence"]
                status_evidence_method = "SIN_COMPROMISO_FIRME_RESPUESTA_EXPLICITA"
            elif payment_confirmation_case and not confirms_commitment and not (negotiation_attempt and not payment_followup_case):
                # Regla operativa confirmada 21/nov/2026: al titular que ya
                # reporta un pago y el gestor verifica/solicita comprobante
                # corresponde CONVENIO, aunque Excel diga NO DEFINE.
                # Es estatus de gestión, NO acreditación bancaria ni promesa
                # futura; el puntaje y las alertas se calculan por separado.
                # Excepción 33: un pago inferior al mínimo y rechazo de
                # completar la diferencia NO es nuevo convenio.
                unable_to_complete=recipient_statement(text,segments,
                    r'\b(?:no (?:puedo|voy a|quiero) (?:pagar|cubrir|completar|depositar)'
                    r'[^.!?]{0,55}\b(?:diferencia|resto|restante|faltante|mas)|'
                    r'no (?:tengo|cuento con) (?:el |lo |la )?(?:resto|diferencia|faltante))\b')
                declined_difference=bool(prior_payment_total is not None
                    and minimum_for_attempt is not None
                    and prior_payment_total + .009 < minimum_for_attempt
                    and (prior_payment_with_current_decline or unable_to_complete)
                    and not confirms_commitment)
                detected_status = ("NO DEFINE FECHA DE PAGO" if declined_difference else
                    "CONVENIO" if payment_followup_case and prior_payment_total is not None
                    and not prior_payment_binding['review_required'] else
                    'NO DEFINE FECHA DE PAGO' if reported_management['amount_confirmed'] else '')
                status_detection_confidence = "ALTA" if detected_status else "NO DETERMINADA"
                status_evidence_method = ("PAGO_PARCIAL_SIN_COMPLEMENTO_ACEPTADO"
                    if declined_difference else
                    "SEGUIMIENTO_PAGO_REPORTADO_CON_COMPROBANTE_SIN_ACREDITACION"
                    if payment_followup_case else "PAGO_REPORTADO_SIN_ESTATUS_ACREDITADO")
                status_evidence = " / ".join(u["text"] for u in completed_payment_confirmation["evidence"][:3])
        elif detected_status:
            status_detection_confidence = "ALTA" if contact_type == "NO CONOCEN A DEUDOR" else "MEDIA"
            if detected_status == 'SE NIEGAN A TOMAR RECADO' and message_refusal_validation.get('confirmed'):
                # El rechazo ya validado prueba el estatus, aunque no exista
                # código autorizado para reetiquetar. No inventar recepción.
                status_detection_confidence = 'ALTA'
                status_evidence_method = 'RECHAZO_EXPLICITO_DEL_RECADO'
                status_evidence = ' / '.join(e.get('text') or e.get('phrase') or ''
                    for e in message_refusal_validation.get('evidence', []))
            if recado_estatus_acreditado and detected_status.startswith('MENSAJE '):
                status_detection_confidence = 'ALTA'
                status_evidence=' / '.join(u['text'] for u in recado_assessment['acceptance'])
                status_evidence_method=('RECADO_RECIBIDO_SIN_POSIBILIDAD_DE_TRANSMITIR'
                    if no_puede_transmitir_recado else
                    'RECADO_ACEPTADO_SIN_CONTACTO_PENALIZADO'
                    if recado_sin_contacto_confirmado else
                    'RECADO_RECIBIDO_CONTACTO_PENDIENTE'
                    if not message_workflow_validation.get('callback_available') else
                    'RECADO_ACEPTADO_CON_CONTACTO')
                if confirmed_family.get('valid'):
                    status_evidence='Parentesco confirmado por usuario: '+confirmed_family['relationship']+'. '+status_evidence
                    status_evidence_method='RECADO_ACEPTADO_Y_PARENTESCO_CONFIRMADO_POR_USUARIO'
            if unknown_debtor and detected_status=='NO CONOCEN A DEUDOR' and not unknown_response['confirmed']:
                declarations=[u['text'] for u in sentence_evidence(text,segments) if unknown_debtor_statement(
                    u['text'],[{'text':u['text'],'speaker_role':u['speaker_role']}])]
                if declarations:
                    status_evidence=' / '.join(declarations)
                    status_evidence_method='DECLARACION_DESCONOCIMIENTO_TITULAR'
            if unknown_response['confirmed'] and detected_status=='NO CONOCEN A DEUDOR':
                status_evidence=unknown_response['evidence']
                status_evidence_method=unknown_response['method']

        # ---------------------------------------------------------
        # VALIDACIÓN ESPECÍFICA DEL ESTATUS EXCEL
        # ---------------------------------------------------------
        status_validation = {
            "excel_status": excel_status,
            "detected_status": detected_status,
            "contact_type": contact_type,
            "relationship": relationship,
            "matches": None,
            "valid": True,
            "reasons": [],
            "detection_confidence": status_detection_confidence,
            "evidence_method": status_evidence_method,
            "evidence": status_evidence,
            "amount_confirmed_from_dialogue": bool(confirmed_agreement_amount),
        }
        status_validation['conversation_outcome'] = {
            'detected_status': detected_status, 'contact_type': contact_type,
            'detection_confidence': status_detection_confidence,
            'evidence': status_evidence, 'evidence_method': status_evidence_method,
            'source': 'DIALOGUE_BEFORE_EXCEL_COMPARISON',
        }

        if status_evidence_method=='SEGUIMIENTO_PAGO_REPORTADO_CON_COMPROBANTE_SIN_ACREDITACION':
            status_validation.update(policy_source='CRITERIO_72_USUARIO_20261121',
                conversation_event='PAGO_REPORTADO_CON_COMPROBANTE',status_preserved_by_policy=False,
                bank_payment_verified=False)
        if payment_confirmation_case and not detected_status and not confirms_commitment:
            status_validation["valid"] = False
            status_validation["review_required"] = True
            status_validation["reasons"].append(
                "Pago anterior reportado: no equivale a ACLARACION; no existe estatus operativo confirmado.")
        if excel_status:
            if excel_status == "NO CONOCEN A DEUDOR" and arco_validation["applies"]:
                status_validation["matches"] = detected_status == "NO CONOCEN A DEUDOR"

                if not unknown_debtor:
                    status_validation["valid"] = False
                    status_validation["reasons"].append(
                        "El interlocutor no confirma que desconoce al titular."
                    )
                if family or third_party or work_contact:
                    status_validation["valid"] = False

                    if relationship:
                        status_validation["reasons"].append(
                            f"El interlocutor confirma conocer al titular y se identifica como {relationship.lower()}; "
                            "el estatus NO CONOCEN A DEUDOR no corresponde."
                        )
                    elif family:
                        status_validation["reasons"].append(
                            "El interlocutor confirma conocer al titular y se identifica como familiar; "
                            "el estatus NO CONOCEN A DEUDOR no corresponde."
                        )
                    elif work_contact:
                        status_validation["reasons"].append(
                            "El interlocutor confirma conocer al titular mediante un contacto de trabajo; "
                            "el estatus NO CONOCEN A DEUDOR no corresponde."
                        )
                    else:
                        status_validation["reasons"].append(
                            "El interlocutor confirma conocer al titular; "
                            "el estatus NO CONOCEN A DEUDOR no corresponde."
                        )
                if not arco_process:
                    status_validation["valid"] = False
                    status_validation["reasons"].append(
                        "No se detectó el proceso ARCO."
                    )
                if not line_tenure_confirmed:
                    status_validation["valid"] = False
                    status_validation["reasons"].append(
                        "No se detectó confirmación del tiempo que el interlocutor tiene con la línea."
                    )

                # Evidencia adicional del manual.
                status_validation["arco_process"] = arco_process
                status_validation["line_tenure_confirmed"] = line_tenure_confirmed
                status_validation["privacy_email"] = gives_privacy_email
                status_validation["ine_or_line_proof"] = asks_ine_or_line_proof
                status_validation['ine_requested'] = arco_validation['ine_requested']
                status_validation['line_proof_requested'] = arco_validation['line_proof_requested']
                if not arco_validation['ine_requested']:
                    status_validation["reasons"].append("No se detectó solicitud de INE o identificación oficial.")
                if not arco_validation['line_proof_requested']:
                    status_validation["reasons"].append("No se detectó solicitud del comprobante de la línea.")
                if arco_validation['documents_as_alternatives']:
                    status_validation['reasons'].append('Se requieren INE y comprobante, no uno u otro documento.')
                if not gives_privacy_email:
                    status_validation["reasons"].append("No se detectó el correo de privacidad para derechos ARCO.")
                status_validation["valid"] = bool(no_conocen_valid)

            elif detected_status:
                status_validation["matches"] = canonical_excel_status == detected_status
                # RECADO REF1/REF2 exige familiar identificado Y recado real.
                # La sola relación familiar no prueba que se dejó el mensaje.
                if canonical_excel_status == "MENSAJE CON FAMILIAR" and status_validation["matches"]:
                    if not (recado_family_evidence and recado_estatus_acreditado):
                        status_validation["valid"] = False
                        status_validation["review_required"] = True
                        status_validation["reasons"].append(
                            "Falta evidencia conjunta de familiar y recado efectivamente transmitido."
                        )
                if not status_validation["matches"]:
                    # No declarar MAL_DICTAMINADO con evidencia media/ambigua.
                    # La discrepancia se registra y se remite a revisión.
                    status_validation["valid"] = False
                    status_validation["review_required"] = status_detection_confidence != "ALTA"
                    status_validation["reasons"].append(
                        f"Estatus Excel ({excel_status}) distinto del detectado ({detected_status}); "
                        + ("evidencia alta." if status_detection_confidence == "ALTA" else "confirmar audio antes de declarar mal dictaminado.")
                    )

        # Preserve report evidence for every observed message attempt, even
        # when the recipient's family relationship is NOT established. Its
        # presence is diagnostic and must not select a workflow from Excel.
        if contact_type not in {'TITULAR', 'NO CONOCEN A DEUDOR'} and (recado_applies or recado_transmitted
                or recado_recibido_explicito or message_refusal_validation.get('confirmed')
                or canonical_excel_status == 'MENSAJE CON FAMILIAR'):
            status_validation["recado_evidence"] = {
                "family_phrases": recado_family_evidence[:8],
                "message_transmitted": recado_transmitted,
                "callback_information": recado_callback,
                "recipient_declines": bool(recado_declines or recado_refusal),
                "recipient_acceptance_evidence": recado_recibido_explicito,
                "evidence": recado_assessment,
                "confirmed_recado": bool(recado_family_evidence and recado_estatus_acreditado and not recado_unknown_explicit),
            }
        if recado_applies or (recado_expected and not unknown_debtor and not own_finance_proof):
            if recado_applies and not message_refusal_validation.get('confirmed') and (not recado_family_evidence or not recado_estatus_acreditado):
                status_validation["valid"] = False
                status_validation["review_required"] = True
                if not recado_family_evidence:
                    status_validation["reasons"].append("No se confirmó parentesco con el titular; verificar audio.")
                if not recado_estatus_acreditado:
                    status_validation["reasons"].append("No se confirmó recepción efectiva del recado; verificar audio.")
            if recado_family_evidence and recado_estatus_acreditado and not recado_unknown_explicit:
                matching = not excel_status or canonical_excel_status == "MENSAJE CON FAMILIAR"
                status_validation["matches"] = matching
                status_validation["valid"] = matching
                status_validation["review_required"] = False
                status_validation["reasons"] = [] if matching else [
                    f"Estatus Excel ({excel_status}) distinto del detectado (MENSAJE CON FAMILIAR); evidencia alta."]
                status_validation["detected_status"] = "MENSAJE CON FAMILIAR"
                status_validation["contact_type"] = "TERCERO / FAMILIAR"
                status_validation["relationship"] = relationship
                status_validation["detection_confidence"] = "ALTA"

        # No interpretar falta de evidencia como coincidencia válida.
        # Con Excel y estatus no detectable: revisión, nunca mal dictaminado automático.
        if (contact_type in {"TERCERO", "TERCERO / FAMILIAR", "TERCERO / TRABAJO"}
                and not recado_estatus_acreditado and not message_refusal_validation.get('confirmed')):
            status_validation["valid"] = False
            status_validation["review_required"] = True
            status_validation["evidence_method"] = "TERCERO_SIN_RECADO_CONFIRMADO"
            status_validation["reasons"].append("Tercero identificado sin recado efectivamente confirmado; revisar conversación.")
        if death_followup_validation['valid'] and excel_status:
            status_validation.update(matches=True,valid=True,review_required=False,reasons=[],
                detected_status=canonical_excel_status,conversation_event='SEGUIMIENTO_DE_DEFUNCION_REPORTADA',
                detection_confidence='ALTA',evidence_method='SEGUIMIENTO_DEFUNCION_ESTATUS_ORIGINAL_CONSERVADO',
                evidence=' / '.join(u['text']for u in death_followup_validation['evidence']),
                policy_source=death_followup_validation['policy_source'],status_preserved_by_policy=True)
            status_validation.pop('recado_evidence',None)
            message_delivery_validation={'review_required':False,'reason':'Seguimiento documental por fallecimiento; no es nuevo recado.','evidence':[]}
            message_refusal_validation={'confirmed':False,'evidence':[],'reason':'No aplica rechazo de recado en seguimiento documental.'}
        if excel_status and status_validation["matches"] is None:
            status_validation["valid"] = False
            status_validation["review_required"] = True
            status_validation["reasons"].append(
                "Estatus de Excel sin evidencia suficiente para confirmar coincidencia; revisar conversación."
            )

        # ---------------------------------------------------------
        # VALIDACIÓN DE NEGOCIACIÓN
        # ---------------------------------------------------------
        # Las inconsistencias de estatus no necesariamente son -100 del score,
        # pero obligan a revisión porque la clasificación operativa es incorrecta.
        requires_review = (
            uncertain_disclosure
            or home_recovery_warning['review_required']
            or warning_review.get('review_required',False)
            or abandonment_review
            or callback_proposed
            or (receipt_assessment["review_required"]and receipt_required_for_management)
            or contact_type == "CONTACTO NO DETERMINADO"
            or missing_collection_attempt
            or not status_validation["valid"]
            or not negotiation_validation["valid"]
            or card_validation in {"TARJETA INCORRECTA", "REVISAR - REFERENCIA DISTINTA", "REVISAR - TARJETA SIN DATO DE ORIGEN", "REVISAR - NUMERO NO CONFIABLE"}
        )

        if multi_payment_balance_mismatch or wait_validation['review_required']:
            requires_review = True
        if insult_evidence or ambiguous_tail_insult or mistreatment_report_evidence or dismissive_evidence or transfer_data_review or contextual_confrontation or confrontation_review or hostile_interlocutor_review:
            requires_review = True
        if uncertain_disclosure:
            status_validation["review_required"] = True
            status_validation["reasons"].append("Posible divulgación financiera: interlocutor no confirmado; requiere revisión del audio.")
        from app.services.minor_failure_policy import confirmed_minor_failure
        minor_fact = confirmed_minor_failure({'quality_contact_type': contact_type,
            'negotiation_validation': negotiation_validation})
        if critical_failures:
            final_result = "INCORRECTA"
        elif minor_fact:
            # Resultado provisional de la API básica. La puerta compartida
            # incorpora las alertas y prioridades restantes al analizar.
            final_result = 'FALLA_MINIMA'
        elif requires_review:
            final_result = "REVISAR"
        elif score >= 80:
            final_result = "APROBADA"
        else:
            final_result = "NO_APROBADO_MENOR_80"

        observations: List[str] = []
        if card_validation == "TARJETA INCORRECTA":
            observations.append("La tarjeta/terminación indicada en la llamada no coincide con el Número de Tarjeta del Excel.")
        elif card_validation.startswith("REVISAR -"):
            observations.append(card_validation_reason)

        if payment_confirmation_case:
            observations.append(
                "Se detectó reporte de pago ya realizado; no se exige una nueva fecha, monto ni compromiso de convenio."
            )
            if payment_registration:
                observations.append(
                    "Se detectó que el gestor registra o da seguimiento al pago reportado."
                )

        if not represents_bradescard:
            observations.append(
                "No se detectó con claridad la frase de representación de Bradescard."
            )
        if not advisor_name:
            observations.append(
                "No se detectó con claridad nombre/apellido del gestor."
            )
        if contact_type == "CONTACTO NO DETERMINADO":
            observations.append(
                "No fue posible determinar con claridad el tipo de interlocutor."
            )
        observations.extend(status_validation["reasons"])
        observations.extend(negotiation_validation["reasons"])

        manual_rules = sorted({
            rule
            for penalty in penalties
            for rule in penalty.get("rule_ids", [])
        })

        checks = {
            "identifica_mrs": identifies_mrs,
            "identificacion_mrs_evidencia_asr": company_aliases,
            "identifica_mrs_explicito": identifies_mrs_explicit,
            "identifica_mrs_tolerancia_asr": identifies_mrs_asr,
            "variante_mrs_asr_detectada": mrs_asr_variant,
            "variante_mr_contextual_detectada": mrs_mr_context_variant,
            "contexto_presentacion_mrs": mrs_presentation_context,
            "representacion_bradescard": represents_bradescard,
            "identifica_gestor": advisor_name,
            "valida_interlocutor": relationship_validation or asks_person or titular,
            "deja_recado": leaves_message,
            "recontacto": callback,
            "no_conocen_confirmado": unknown_debtor,
            "proceso_arco": arco_process,
            "tiempo_con_linea": bool(asks_line_tenure or line_tenure_confirmed),
            "correo_privacidad_dado": gives_privacy_email,
            "correo_privacidad_dictado": email_dictation,
            "monto_confirmado": bool(detected_claim_amount is not None),
            "fecha_pago_confirmada": confirms_payment_date,
            "compromiso_confirmado": confirms_commitment,
            "liquidacion_detectada": liquidation_words,
            "conflicto_liquidacion_regularizacion": liquidation_regularization_conflict,
            "variante_asr_efecto_liquidacion": liquidation_effect_asr_variant,
            "reactivacion_credito_detectada": credit_reactivation_wording,
            "rn007_mora_alta_reactivacion": high_mora_credit_reactivation,
            "trato_sin_confrontacion": not gestor_confrontation,
            "interrupciones_reiteradas_revision": repeated_interruption_review,
            "finalizacion_llamada": call_end_result,
            "convenio_solicita_comprobante_whatsapp": requests_receipt_whatsapp if is_convenio else None,
            "convenio_lugares_pago_cantidad": len(set(detected_payment_places)) if is_convenio else None,
            "convenio_minimo_2_lugares": (len(set(detected_payment_places)) >= 2) if is_convenio else None,
            "convenio_posible_fraude": unauthorized_payment_method if is_convenio else None,
            "lugares_pago_detectados": len(set(detected_payment_places)),
            "lugares_pago_detalle": sorted(set(detected_payment_places)),
            "pago_sin_lugar_autorizado": bool(payment_instruction_context and len(set(detected_payment_places)) == 0),
            "queja_maltrato_detectada": mistreatment_report_evidence,
            "espera_prolongada_detectada": wait_validation['review_required'],
            "groseria_bloquea_aprobacion": bool(insult_evidence or ambiguous_tail_insult),
            "posible_groseria_recortada_cierre": ambiguous_tail_insult,
            "multipago_saldo_total_inconsistente": multi_payment_balance_mismatch,
            "insultos_detectados": insult_evidence,
        }

        blocks = {
            "identificacion": {
                "max_points": 20,
                "points": 20
                - (20 if any(p["id"] == "PEN001" for p in penalties) else 0),
            },
            "proteccion_datos": {
                "max_points": 30,
                "points": 0
                if any(p["id"] == "PEN003" for p in penalties)
                else 30,
            },
            "negociacion": {
                "max_points": 40,
                "points": max(
                    0,
                    40
                    - sum(
                        abs(p["points"])
                        for p in penalties
                        if p["category"] == "Negociación"
                    ),
                ),
            },
            "cierre": {
                "max_points": 10,
                "points": 0
                if any(p["id"] == "PEN009" for p in penalties)
                else 10,
            },
            "trato_no_confrontacion": {
                "max_points": 10,
                "points": 0 if any(p["category"] == "Trato" for p in penalties) else 10,
            },
            "finalizacion_llamada": {
                "max_points": 10,
                "points": 0 if any(p["category"] == "Finalización" for p in penalties) else 10,
            },
        }

        result = {
            "score": round(score, 2),
            "checks": checks,
            "blocks": blocks,
            "death_followup_validation": death_followup_validation,
            "contact_type": contact_type,
            "explicit_message_refusal": (message_refusal_validation if contact_type != "TITULAR" else
                {"confirmed":False,"evidence":[],"reason":"No corresponde rechazo de recado: conversación con titular."}),
            "message_delivery_validation": message_delivery_validation,
            "message_workflow_validation": message_workflow_validation,
            "callback_number_validation": callback_number_validation,
            "alternative_to_partial_validation": alternative_to_partial_validation,
            "family_payer_name_validation": family_payer_name_validation,
            "contact_conflict_validation": contact_conflict_validation,
            "contact_validation": contact_confirmation,
            "dialogue_evaluation": {k:v for k,v in dialogue.items() if k!="units"},
            "associate_contact_validation": associate_confirmation,
            "intermediary_contact_validation": {
                "confirmed": bool(intermediary_response),
                "method": ('RECADO_ACEPTADO_PARA_OTRA_PERSONA' if message_for_named_person
                           else 'RESPUESTA_DE_AUSENCIA' if intermediary_response else 'SIN_CONFIRMACION'),
                "evidence": [u['text'] for u in recado_assessment['acceptance']] if message_for_named_person else [],
                "human_verified": False,
            },
            "arco_validation": arco_validation,
            "detected_status": detected_status,
            "relationship": relationship,
            "observations": observations,
            "operational_context": {
                "estatus_grabacion": excel_status,
                "campana": campaign,
                "corte": context.get("corte"),
                "nombre_final": context.get("nombre_final"),
                "corte_aplicado": cut_applied,
                "fecha_pago_calculada": calculated_payment_date.isoformat() if calculated_payment_date else None,
                "fecha_asignacion": assignment_date,
                "fecha_limite": limit_date,
                "vencimiento": due_date,
                "asignacion": mora,
                "fecha": call_date,
                "gestor": context.get("gestor"),
                "supervisor": context.get("supervisor"),
                "numero_de_tarjeta": context.get("numero_de_tarjeta"),
                "pago_minimo": context.get("pago_minimo"),
                "saldo_total": context.get("saldo_total"),
            },
            "treatment_validation": treatment_validation,
            "call_end_validation": call_end_validation,
            "wait_validation": wait_validation,
            "convenio_payment_validation": convenio_payment_validation,
            "card_validation": card_validation_data,
            "payment_reference_validation": payment_reference_validation,
            "privacy_validation": privacy_validation,
            'home_recovery_warning':home_recovery_warning,
            'clarification_validation':clarification_validation,
            "status_validation": status_validation,
            "negotiation_validation": negotiation_validation,
            "penalties": penalties,
            "critical_failures": critical_failures,
            "manual_rules": manual_rules,
            "final_result": final_result,
        }
        # Status describes what happened; it cannot suppress a different
        # validator's already-established uncertainty. Consume every pending
        # validator in this compatibility API, without creating a new rule.
        pending_fields = sorted(key for key, value in result.items()
            if isinstance(value, dict) and value.get('review_required'))
        result['pending_rule_fields'] = pending_fields
        if not critical_failures and not minor_fact and pending_fields:
            result['final_result'] = 'REVISAR'
        return result

    # =========================================================
    # CARPETA DE ANALYTICS
    # =========================================================

    @staticmethod
    def get_analytics_directory(
        project_path: str | Path,
    ) -> Path:
        """
        Devuelve la carpeta donde se guardan los análisis:

        proyecto/
            04_Reportes/
                Analytics/
        """

        project_directory = Path(
            project_path
        ).expanduser().resolve()

        analytics_directory = (
            project_directory
            / "04_Reportes"
            / "Analytics"
        )

        analytics_directory.mkdir(
            parents=True,
            exist_ok=True,
        )

        return analytics_directory

    # =========================================================
    # GUARDAR ANÁLISIS
    # =========================================================

    @classmethod
    def save_analysis(
        cls,
        analysis: AnalyticsModel,
        project_path: str | Path,
    ) -> Path:
        """
        Guarda un AnalyticsModel en JSON.

        Si ya existe un análisis para la misma llamada,
        el archivo se actualiza.
        """

        if analysis is None:
            raise ValueError(
                "No se recibió un análisis para guardar."
            )

        analytics_directory = cls.get_analytics_directory(
            project_path
        )

        base_name = cls._get_analysis_base_name(
            analysis
        )

        output_path = (
            analytics_directory
            / f"{base_name}_analytics.json"
        )

        data = analysis.to_dict()

        data["analytics_file"] = str(
            output_path
        )

        data["saved_at"] = datetime.now().isoformat(
            timespec="seconds"
        )

        with output_path.open(
            "w",
            encoding="utf-8",
        ) as file:

            json.dump(
                data,
                file,
                ensure_ascii=False,
                indent=4,
            )

        return output_path

    # =========================================================
    # CARGAR ANÁLISIS
    # =========================================================

    @staticmethod
    def load_analysis(
        file_path: str | Path,
    ) -> AnalyticsModel:
        """
        Carga un análisis desde JSON.
        """

        path = Path(
            file_path
        ).expanduser().resolve()

        if not path.exists():
            raise FileNotFoundError(
                f"No existe el archivo Analytics:\n{path}"
            )

        if not path.is_file():
            raise ValueError(
                f"La ruta no corresponde a un archivo:\n{path}"
            )

        if path.suffix.lower() != ".json":
            raise ValueError(
                "El archivo Analytics debe ser JSON."
            )

        with path.open(
            "r",
            encoding="utf-8",
        ) as file:

            data = json.load(
                file
            )

        if not isinstance(
            data,
            dict,
        ):
            raise ValueError(
                "El archivo Analytics no contiene información válida."
            )

        return AnalyticsModel.from_dict(
            data
        )

    # =========================================================
    # LISTAR ANÁLISIS DEL PROYECTO
    # =========================================================

    @classmethod
    def load_project_analyses(
        cls,
        project_path: str | Path,
    ) -> List[AnalyticsModel]:
        """
        Carga todos los análisis guardados
        en el proyecto.
        """

        analytics_directory = cls.get_analytics_directory(
            project_path
        )

        analyses: List[AnalyticsModel] = []

        for json_file in sorted(
            analytics_directory.glob(
                "*_analytics.json"
            )
        ):

            try:
                analysis = cls.load_analysis(
                    json_file
                )

                analyses.append(
                    analysis
                )

            except Exception:
                continue

        return analyses

    # =========================================================
    # BUSCAR ANÁLISIS EXISTENTE
    # =========================================================

    @classmethod
    def find_analysis_for_transcription(
        cls,
        transcription: TranscriptionModel,
        project_path: str | Path,
    ) -> Optional[AnalyticsModel]:
        """
        Busca si ya existe un análisis guardado
        para una transcripción.
        """

        if transcription is None:
            return None

        analytics_directory = cls.get_analytics_directory(
            project_path
        )

        file_name = str(
            getattr(
                transcription,
                "file_name",
                "",
            )
            or ""
        )

        base_name = cls._sanitize_file_name(
            Path(
                file_name
            ).stem
        )

        if not base_name:
            return None

        analytics_file = (
            analytics_directory
            / f"{base_name}_analytics.json"
        )

        if not analytics_file.exists():
            return None

        try:
            return cls.load_analysis(
                analytics_file
            )

        except Exception:
            return None

    # =========================================================
    # CONTAR ANÁLISIS
    # =========================================================

    @classmethod
    def count_project_analyses(
        cls,
        project_path: str | Path,
    ) -> int:
        """
        Devuelve el número de análisis guardados.
        """

        analytics_directory = cls.get_analytics_directory(
            project_path
        )

        return len(
            list(
                analytics_directory.glob(
                    "*_analytics.json"
                )
            )
        )

    # =========================================================
    # NOMBRE DEL ARCHIVO
    # =========================================================

    @classmethod
    def _get_analysis_base_name(
        cls,
        analysis: AnalyticsModel,
    ) -> str:
        """
        Obtiene un nombre seguro para el JSON.
        """

        audio_file = str(
            analysis.audio_file
            or ""
        ).strip()

        if audio_file:
            base_name = Path(
                audio_file
            ).stem

        else:
            transcription_file = str(
                analysis.transcription_file
                or ""
            ).strip()

            if transcription_file:
                base_name = Path(
                    transcription_file
                ).stem
            else:
                base_name = "llamada"

        base_name = cls._sanitize_file_name(
            base_name
        )

        return (
            base_name
            or "llamada"
        )

    # =========================================================
    # NORMALIZACIÓN DE NOMBRE
    # =========================================================

    @staticmethod
    def _sanitize_file_name(
        value: str,
    ) -> str:
        """
        Limpia caracteres inválidos para Windows.
        """

        value = str(
            value
            or ""
        ).strip()

        value = re.sub(
            r'[<>:"/\\|?*]',
            "_",
            value,
        )

        value = re.sub(
            r"\s+",
            "_",
            value,
        )

        return value.strip(
            "._ "
        )

    # =========================================================
    # TEXTO
    # =========================================================

    @staticmethod
    def _normalize_spaces(
        text: str,
    ) -> str:
        """
        Elimina espacios repetidos.
        """

        return re.sub(
            r"\s+",
            " ",
            str(
                text
                or ""
            ),
        ).strip()

    @classmethod
    def _normalize_for_analysis(
        cls,
        text: str,
    ) -> str:
        """
        Normaliza texto para búsquedas de Analytics.

        Elimina diacríticos de forma segura para que expresiones como
        "Ya pagué ayer" se comparen como "ya pague ayer".
        """

        import unicodedata

        normalized = cls._normalize_spaces(
            str(text or "")
        ).lower()

        normalized = unicodedata.normalize(
            "NFKD",
            normalized,
        )

        normalized = "".join(
            char
            for char in normalized
            if not unicodedata.combining(char)
        )

        return normalized

    @classmethod
    def _tokenize(
        cls,
        text: str,
    ) -> List[str]:
        """
        Convierte el texto en palabras normalizadas.
        """

        normalized = cls._normalize_for_analysis(
            text
        )

        return re.findall(
            r"[a-z0-9]+",
            normalized,
        )
