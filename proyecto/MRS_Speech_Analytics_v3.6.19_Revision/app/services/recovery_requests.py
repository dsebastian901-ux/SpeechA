"""Recovery routing is distinct from classification and never removes a finding.

ASR can recover words; it cannot repair spreadsheet data, sign a human
confirmation, prove historical service quality or identify an acoustic voice.
"""

EXTERNAL = {'ACCOUNT_SOURCE', 'FAMILY_CONFIRMATION', 'RECADO_CONFIRMATION',
            'DISCLOSURE_CONFIRMATION', 'WARNING_CONFIRMATION', 'FINANCIAL_CONFIRMATION',
            # Criterio 2026-12-28: lo no-audio no consume tercera escucha.
            'STATUS_NOT_CONFIRMED', 'OUTPUT_NAME_MISSING', 'SIN_RELACION_EXCEL',
            'INVALID_DURATION', 'QUALITY_EVIDENCE_MISSING'}
HUMAN = {'MISTREATMENT_REPORT', 'WAIT_WITHOUT_RESUMPTION', 'CALL_END'}
TERMINAL = {'CONTEXT_AUDIO_THIRD_INSUFFICIENT', 'CONTEXT_AUDIO_THIRD_FAILED',
            'CONTEXT_AUDIO_CONTRADICTION', 'CONTEXT_AUDIO_PRIMARY_CONTRADICTION'}
ATTRIBUTION_RULES = {'UNCERTAIN_DISCLOSURE': 'DISCLOSURE', 'CONTEXT_AUDIO_PRIVACY_RISK': 'DISCLOSURE',
    'OFFENSIVE_LANGUAGE': 'OFFENSE', 'CONTEXT_AUDIO_RISK': 'OFFENSE',
    'HOME_WARNING_UNATTRIBUTED': 'HOME_WARNING', 'CONTEXT_AUDIO_HOME_WARNING': 'HOME_WARNING',
    'UNCERTAIN_CONFRONTATION': 'CONFRONTATION', 'CONTEXT_AUDIO_CONFRONTATION': 'CONFRONTATION'}
LIFECYCLE = {'CONTEXT_AUDIO_REQUIRED_INVALID', 'CONTEXT_AUDIO_UNVERIFIED',
             'CONTEXT_AUDIO_THIRD_REQUIRED'}


def requests(metadata):
    decision = metadata.get('shared_classification') or {}
    findings = decision.get('decision_findings') or decision.get('pending_alerts') or []
    context = metadata.get('context_audio_validation') or {}
    role_only = {r.get('rule') for g in context.get('fact_validations') or [] if isinstance(g, dict)
        for r in g.get('rules') or [] if isinstance(r, dict)
        and r.get('state') == 'SIN_ATRIBUCION' and len(r.get('matching_evidence') or []) >= 2}
    status = metadata.get('status_validation') or {}
    def route(code):
        if code in EXTERNAL:
            action, reason = 'EXTERNAL_VALIDATION', 'Falta cotejar datos o una confirmación externa; ASR no la sustituye.'
        elif code in HUMAN:
            action, reason = 'HUMAN_VALIDATION', 'La regla exige validación de trato, silencio o responsable; repetir palabras no la acredita.'
        elif code in TERMINAL:
            action, reason = 'REVIEW_EXISTING_EVIDENCE', 'La escucha terminó; conservar el resultado y revisar su insuficiencia o contradicción, sin un cuarto intento automático.'
        elif (context.get('valid') and not context.get('third_listening_pending')
                and ATTRIBUTION_RULES.get(code) in role_only):
            action, reason = 'HUMAN_ATTRIBUTION', 'Las lecturas ya coinciden en el hecho; falta atribuir el emisor. Otra transcripción no identifica acústicamente una voz.'
        elif (code in {'STATUS_INVALID', 'STATUS_NOT_CONFIRMED'} and status.get('detection_confidence') == 'ALTA'
                and status.get('evidence') and not status.get('review_required')):
            action, reason = 'OUTPUT_LABEL_VALIDATION', 'El resultado conversacional está acreditado; cotejar etiqueta y datos de salida, sin repetir ASR.'
        else:
            action, reason = 'ASR_CANDIDATE', 'Localizar evidencia textual relevante; conservar atribución y controles independientes.'
        return action, reason

    result = []
    for finding in findings:
        if finding.get('severity') not in {None, 'REVIEW', 'PENDING_ALERT'}:
            continue
        code = str(finding.get('code') or '')
        action, reason = route(code)
        if code in LIFECYCLE:
            # A bookkeeping wrapper cannot revive an external/actor-only
            # dependency already routed away from transcription. Keep the
            # original classification and every specific finding unchanged.
            required = set(context.get('required_findings') or []) - LIFECYCLE - TERMINAL
            if required and all(route(dependency)[0] != 'ASR_CANDIDATE' for dependency in required):
                action, reason = 'REVIEW_EXISTING_EVIDENCE', 'Las dependencias de esta escucha no se resuelven con otra transcripción; conservar sus controles y la evidencia existente.'
        result.append({'finding_code': code, 'action': action, 'reason': reason,
                       'classification_preserved': decision.get('clasificacion')})
    return result


def asr_metadata(metadata):
    """Filter requests only, leaving source decision and blocking rules intact."""
    result = dict(metadata)
    routed = requests(metadata)
    blocked = {r['finding_code'] for r in routed if r['action'] != 'ASR_CANDIDATE'}
    decision = dict(result.get('shared_classification') or {})
    result['shared_classification'] = decision
    for key in ('decision_findings', 'pending_alerts'):
        if key in decision:
            decision[key] = [f for f in decision[key] if f.get('code') not in blocked]
    return result, routed
