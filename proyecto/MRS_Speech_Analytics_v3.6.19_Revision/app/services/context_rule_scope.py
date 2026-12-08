"""Applicability and consumption belong to a rule and its listening window."""
import re
from app.services.conversation_evidence import normalize


def relevant(rule, texts):
    source = normalize(' '.join(texts))
    cues = {
        'IDENTITY': r'\b(?:soy|habla|titular|comunicar|exactamente|familiar)\b',
        'CALLBACK': r'\b(?:numero|telefono|contacto|comunique|anotar)\b',
        'MESSAGE_RECEIPT': r'\b(?:recado|mensaje|avisar|avisare|comunique)\b',
        'AMOUNT': r'\b(?:pesos|cantidad|monto|pago|pagar|deposito|abono|mil)\b',
        'PAYMENT_DATE': r'\b(?:pago|pagar|deposit|fecha|manana|hoy|lunes|martes|miercoles|jueves|viernes|sabado|domingo)\w*',
        'PAYMENT_PLAN': r'\b(?:pago|pagar|deposit|abono|convenio|compromet)\w*',
        'COMMITMENT_WITHOUT_DATE': r'\b(?:pago|pagar|deposit|compromet)\w*',
        'RECEIPT_REQUEST': r'\b(?:comprobante|ticket|recibo|captura|fotografia)\b',
        'PAYMENT_PLACES': r'\b(?:pagar|pago|tienda|farmacia|establecimiento|banco|chedraui|oxxo|seven|eleven)\b',
        'REFERENCE': r'\b(?:referencia|digitos|tarjeta|clave|cuenta)\b',
        'ARCO': r'\b(?:arco|privacidad|ine|baja|cancelar.*numero)\b',
        'DISCLOSURE': r'\b(?:saldo|deuda|vencid|mensualidad|pesos|debe|tarjeta)\w*',
        'HOME_WARNING': r'\b(?:visita|domicilio|diligencia|embargo|casa)\b',
        'OFFENSE': r'\b(?:ching|pendej|cabron|mierda|pinche|puta|puto|madre)\w*',
        'CONFRONTATION': r'\b(?:callese|mentiroso|no me importa|confront)\w*',
        'INTERLOCUTOR_HOSTILITY': r'\b(?:ching|pendej|cabron|mierda|pinche|puta|puto|madre)\w*',
    }
    return bool(re.search(cues.get(rule, r'(?!)'), source))


def usable_group(group, rule):
    """No favourable evidence from this rule's unfinished/contradictory read."""
    if group.get('third_listening_state') in {'PENDIENTE', 'FALLIDA', 'INSUFICIENTE'}:
        return False
    if rule in group.get('primary_conflicting_rules', []):
        return False
    return not any(r['rule'] == rule and r['state'] in
                   {'CONTRADICTORIO', 'DESCARTADO_CON_EVIDENCIA'} for r in group.get('rules', []))


def receipt_role_from_source(data, reading):
    """A bounded collector phone instruction can anchor a clipped request.

    It supplies only the operational direction, never the missing request
    words. The caller's full conversation is not assigned a single voice.
    """
    if not data or reading.get('start') is None or reading.get('end') is None:
        return False
    from app.services.medium_review_plan import _timeline
    from app.services.negotiation_chronology import HANDOFF
    source, rows = _timeline(data)
    overlapping = [r for r in rows if r['start'] < reading['end'] and reading['start'] < r['end']]
    if not overlapping:
        return False
    lo, hi = overlapping[0]['lo'], overlapping[-1]['hi']
    from app.services.conversation_evidence import _role_at
    document = re.search(r'\b(?:comprobante|ticket|captura)\b', normalize(source[lo:hi]))
    if document and _role_at(data.get('texto', ''), data.get('segmentos') or [], lo+document.start()) in {'TITULAR','TERCERO','INTERLOCUTOR'}:
        return False
    local = normalize(source[max(0,lo-300):hi])
    if HANDOFF.search(local):
        return False
    instruction = re.search(r'\b(?:le voy a (?:dictar|dar)|le dicto|anote (?:el|este))\b'
        r'[^.!?]{0,75}\bnumero\b', local)
    return bool(instruction and re.search(r'\b(?:whatsapp|whats app)\b', local)
        and re.search(r'\b(?:comprobante|ticket|captura)\b', normalize(source[lo:hi]))
        and not re.search(r'\b(?:dijo que|diga que|repita que|por ejemplo)\b', local))
