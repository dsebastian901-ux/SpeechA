"""Criterio REVISAR confirmado por Danny el 2026-12-28.

REVISAR solo por dudas del audio que necesiten una tercera escucha:
la tercera escucha focalizada automática del fragmento en duda se
ejecuta en el pipeline de recuperación (context_audio_recovery) antes
de la decisión final; si resuelve, la duda desaparece y se dictamina
normal; si la duda sigue tras la tercera escucha (insuficiente,
fallida, contradictoria o sin atribución), queda REVISAR con la
evidencia de cada pasada y la decisión que debe tomar la persona.

Lo que no es duda de audio (falta un dato del Excel o de corte, falta
la relación con el Excel, falta el nombre de salida, duración
inválida del archivo) no bloquea como REVISAR ni penaliza al gestor:
queda NO_VERIFICABLE en la cobertura parcial.

Este módulo solo clasifica hallazgos ya producidos por los
validadores existentes; no cambia reglas MRS, ponderaciones ni
criterios de aprobación, no desactiva PEN003 ni ningún control, y
nunca convierte una duda de audio sin resolver en aprobación.
"""
import re
import unicodedata

# Dudas que ninguna escucha puede resolver: dependen de datos
# externos o del archivo, no de lo que se oye en la llamada.
NON_AUDIO_CODES = {
    'ACCOUNT_SOURCE',        # datos de cuenta/nombre de salida inconsistentes
    'STATUS_NOT_CONFIRMED',  # estatus del Excel sin coincidencia externa
    'OUTPUT_NAME_MISSING',   # falta nombre final para reetiquetar
    'SIN_RELACION_EXCEL',    # el audio no está en el Excel de cuentas
    'INVALID_DURATION',      # duración del archivo fuera de rango/ilegible
    'QUALITY_EVIDENCE_MISSING',  # no hay evaluación que revisar en audio
}

# Códigos mixtos: se separan por evidencia. La negociación solo es
# no-audio cuando importe, fecha y aceptación ya están confirmados en
# el audio y el único motivo pendiente es un dato externo (corte,
# vencimiento, saldo o contexto financiero del Excel).
_EXTERNAL_DATUM = re.compile(
    r'\b(corte|vencimiento|saldo|contexto financiero|dato(?:s)? (?:del|de) excel|'
    r'fecha limite|asignacion|mora)\b')

HUMAN_DECISIONS = {
    'UNCERTAIN_DISCLOSURE': 'Confirmar quién dijo la frase financiera y quién la recibió; si el gestor reveló información protegida a un tercero es PEN003.',
    'HOME_WARNING_UNATTRIBUTED': 'Confirmar emisor y frase de la posible advertencia a domicilio/bienes.',
    'CONVENIO_OUTCOME_CONFLICT': 'Confirmar la aceptación final del titular y si corresponde CONVENIO.',
    'STATUS_INVALID': 'Confirmar el hecho de conversación que sostiene el estatus.',
    'NEGOTIATION_INVALID_OR_UNCERTAIN': 'Verificar importes, fechas y aceptación en el fragmento.',
    'CONTEXT_AUDIO_THIRD_INSUFFICIENT': 'Escuchar el fragmento: la tercera escucha no dejó evidencia utilizable o atribuible.',
    'CONTEXT_AUDIO_THIRD_FAILED': 'Escuchar el fragmento: la tercera escucha falló técnicamente.',
    'CONTEXT_AUDIO_THIRD_REQUIRED': 'Ejecutar/escuchar la tercera escucha focalizada del fragmento en duda.',
    'CONTEXT_AUDIO_UNVERIFIED': 'Validar la relectura focal; por sí sola no confirma cumplimiento.',
    'CONTEXT_AUDIO_CONTRADICTION': 'Resolver los hechos contradictorios entre escuchas sin decidir por mayoría.',
    'CONTEXT_AUDIO_PRIMARY_CONTRADICTION': 'Resolver los hechos incompatibles entre el ASR original y las relecturas.',
}


def _fold(text):
    text = unicodedata.normalize('NFKD', str(text or ''))
    text = ''.join(c for c in text if not unicodedata.combining(c))
    return text.lower()


def finding_kind(finding, metadata):
    """DUDA_AUDIO o NO_AUDIO para un hallazgo REVIEW ya producido."""
    code = str(finding.get('code') or '')
    if code in NON_AUDIO_CODES:
        return 'NO_AUDIO'
    if code == 'NEGOTIATION_INVALID_OR_UNCERTAIN':
        negotiation = (metadata or {}).get('negotiation_validation') or {}
        reasons = [str(r) for r in finding.get('reasons') or []]
        audio_confirmed = bool(
            negotiation.get('amount_confirmed')
            and negotiation.get('payment_date_confirmed')
            and (negotiation.get('commitment_confirmed')
                 or negotiation.get('promise_date')))
        # Solo si TODOS los motivos son el dato externo faltante; un
        # solo motivo de audio (importe que difiere, confirmar en
        # audio) conserva la duda de audio completa.
        if audio_confirmed and reasons and all(
                _EXTERNAL_DATUM.search(_fold(r))
                and _fold(r).strip().startswith(
                    ('falta', 'sin ', 'no se cuenta', 'no hay'))
                for r in reasons):
            return 'NO_AUDIO'
    return 'DUDA_AUDIO'


def third_listening_state(finding, metadata):
    """Estado de la tercera escucha para la evidencia del REVISAR."""
    code = str(finding.get('code') or '')
    if finding_kind(finding, metadata) == 'NO_AUDIO':
        return 'NO_APLICA'
    if code == 'CONTEXT_AUDIO_THIRD_REQUIRED':
        return 'PENDIENTE_DE_EJECUTAR'
    if code == 'CONTEXT_AUDIO_THIRD_FAILED':
        return 'EJECUTADA_FALLIDA_TECNICA'
    if code == 'CONTEXT_AUDIO_THIRD_INSUFFICIENT':
        return 'EJECUTADA_INSUFICIENTE'
    if code in {'CONTEXT_AUDIO_CONTRADICTION',
                'CONTEXT_AUDIO_PRIMARY_CONTRADICTION'}:
        return 'EJECUTADA_CONTRADICTORIA'
    context = (metadata or {}).get('context_audio_validation') or {}
    if context.get('third_listening_pending'):
        return 'PENDIENTE_DE_EJECUTAR'
    if context.get('third_listening_failed'):
        return 'EJECUTADA_FALLIDA_TECNICA'
    if context.get('third_listening_insufficient'):
        return 'EJECUTADA_INSUFICIENTE'
    if context.get('contradictory_fact_rules') or context.get(
            'primary_conflicting_fact_rules'):
        return 'EJECUTADA_CONTRADICTORIA'
    states = {str(s.get('state') or '')
              for s in context.get('third_listening_states') or []
              if isinstance(s, dict)}
    if 'PENDIENTE' in states:
        return 'PENDIENTE_DE_EJECUTAR'
    if states & {'FALLIDA', 'INSUFICIENTE'}:
        return 'EJECUTADA_INSUFICIENTE'
    if context.get('present') or context.get('readings'):
        # Hubo relecturas focalizadas y la duda de audio persiste:
        # es exactamente el REVISAR que Danny confirmó.
        return 'EJECUTADA_SIN_RESOLVER'
    return 'PENDIENTE_DE_EJECUTAR'


def apply_review_criterion(findings, metadata):
    """Anota cada hallazgo y degrada los no-audio a NO_VERIFICABLE.

    Devuelve el resumen del criterio para la decisión. Los hallazgos
    CRITICAL (hechos confirmados) no se tocan: no son dudas.
    """
    audio, non_audio = [], []
    for finding in findings:
        if finding.get('severity') not in {'REVIEW', 'PENDING_ALERT'}:
            continue
        kind = finding_kind(finding, metadata)
        finding['review_kind'] = kind
        finding['third_listening_state'] = third_listening_state(
            finding, metadata)
        finding['human_decision'] = HUMAN_DECISIONS.get(
            str(finding.get('code') or ''),
            'Escuchar el fragmento en duda y confirmar el hecho señalado '
            'en el motivo.' if kind == 'DUDA_AUDIO' else
            'Completar o corregir el dato externo; no requiere escucha.')
        if kind == 'NO_AUDIO':
            finding['severity'] = 'NO_VERIFICABLE'
            non_audio.append(finding['code'])
        else:
            audio.append(finding['code'])
    return {
        'criterion': 'REVISAR_SOLO_DUDA_AUDIO_TRAS_TERCERA_ESCUCHA',
        'confirmed_by_user': '2026-12-28',
        'audio_doubt_codes': sorted(set(audio)),
        'non_audio_not_verifiable_codes': sorted(set(non_audio)),
        'non_audio_penalized': False,
    }
