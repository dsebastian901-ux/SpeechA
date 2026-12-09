"""Separate the unknown-debtor script from exercising the caller's own rights."""
from app.services.conversation_evidence import recipient_statement, agent_statement


def apply_arco_scope(assessment, text, segments, contact_type, unknown_debtor):
    request = recipient_statement(text, segments,
        r'\b(?:quiero|deseo|solicito) (?:ejercer |mis |los |la |que )*'
        r'(?:derechos? arco|(?:acceso|rectificacion|oposicion|cancelacion|baja) de mis datos|'
        r'(?:borren|eliminen|rectifiquen) mis datos)\b')
    representative = recipient_statement(text, segments, r'\bsoy (?:su |el |la )?representante legal\b')
    holder_request = bool(request and (contact_type == 'TITULAR' or representative))
    channel = agent_statement(text, segments,
        r'\b(?:para (?:ejercer|atender|tramitar|procesar) (?:sus derechos|su solicitud)|'
        r'(?:puede|debe) (?:solicitarlo|tramitarlo|enviar su solicitud)|'
        r'(?:envie|mande|enviar|mandar) (?:su |la )?solicitud)\b')
    valid = bool(holder_request and assessment.get('email_given') and not assessment.get('process_denied')
                 and (assessment.get('process_explained') or channel))
    original_reasons = list(assessment.get('reasons') or [])
    assessment.update(applies=bool(unknown_debtor), holder_rights_request=holder_request,
        representative_rights_claimed=bool(representative and request), holder_rights_valid=valid,
        workflow='DESCONOCIMIENTO_DEL_DEUDOR' if unknown_debtor else 'DERECHOS_DEL_TITULAR' if holder_request else 'NO_APLICA',
        unknown_procedure_assessment_reasons=original_reasons)
    if not unknown_debtor:
        assessment['reasons'] = ([] if not holder_request or valid else
            ['Solicitud de derechos del titular pendiente de orientación y canal oficial; no exige el guion de desconocimiento ni antigüedad de línea.'])
    return assessment
