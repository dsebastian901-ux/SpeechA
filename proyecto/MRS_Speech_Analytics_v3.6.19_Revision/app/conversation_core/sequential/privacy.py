"""Directional privacy observations over the existing specialist's local events.

This ledger is not PEN003 adjudication. Estimated speakers, uncertain recipients
and quoted speech remain explicit; a model label never confirms a violation.
"""
import re
from .contract import require
from app.services.conversation_evidence import sensitive_financial_matches, normalize
from app.services.reported_payment_amounts import NUMBER

THIRD = {'FAMILIAR', 'TERCERO'}
ROLES = THIRD | {'GESTOR', 'TITULAR', 'DESCONOCIDO'}
_EXPLICIT_AMOUNT = re.compile(rf'\b(?:debe|adeuda|saldo|deuda|adeudo|pago minimo)\s+'
                             rf'(?:(?:es|de|por|son)\s+)*(?P<currency>\$?)\s*'
                             rf'(?P<amount>{NUMBER})(?P<denomination>\s+pesos?)?\b')


def disclosures(events, initial_role='DESCONOCIDO'):
    require(initial_role in ROLES, 'Interlocutor inicial inválido')
    recipient = initial_role if initial_role != 'GESTOR' else 'DESCONOCIDO'
    anchor = None
    ledger = []
    flags = []
    for i, e in enumerate(events):
        require(e['index'] == i, 'Secuencia de privacidad incompleta')
        f = e['fields']
        actor, action = f['actor'], f['accion']
        require(actor in ROLES, 'Emisor inválido')
        question = e.get('question', '?' in e['evidence']['quote'])
        trusted = e.get('coherent', False) and not e.get('disputed', False)
        if action == 'TRANSFERENCIA' and trusted and not question:
            recipient, anchor = 'DESCONOCIDO', i
        elif trusted and not question and actor in THIRD | {'TITULAR'} and action in {
                'IDENTIDAD', 'AUSENCIA', 'DESCONOCIMIENTO', 'RECADO_ACEPTADO', 'RECADO_RECHAZADO',
                # Quien negocia, acepta, rechaza o reporta un pago es el
                # interlocutor vigente: sin esto, importes dichos después
                # al titular quedaban como receptor pendiente.
                'COMPROMISO', 'RECHAZO', 'TENTATIVA', 'PAGO_PREVIO',
                'PAGO_NEGADO', 'RETRACTACION'}:
            recipient, anchor = actor, i
        # A directed per-event observation takes precedence over call-wide role.
        target = e.get('recipient_role', recipient if actor == 'GESTOR' else 'GESTOR')
        require(target in ROLES, 'Receptor inválido')
        quote = e['evidence']['quote']
        normalized = normalize(quote)
        matches = list(sensitive_financial_matches(quote))
        for m in _EXPLICIT_AMOUNT.finditer(normalized):
            tail=normalized[m.end():]
            if re.match(r'\s+(?:tarjetas?|cuentas?|meses?|dias?|anos?|digitos|telefono)\b',tail):
                continue
            if m['amount'] in {'un','uno','una'} and not (m['currency'] or m['denomination']):
                continue
            if not any(a.start()<=m.start() and a.end()>=m.end() for a in matches):
                matches.append(m)
        if not matches:
            continue
        # The existing matcher works in normalized offsets. Retain those as such,
        # plus the exact original utterance; never mislabel them as ASR offsets.
        protected = [dict(start=m.start(), end=m.end(), quote=m.group(),
                          offset_space='NORMALIZED_UTTERANCE') for m in matches]
        require(all(normalized[p['start']:p['end']] == p['quote'] for p in protected),
                'Evidencia financiera desalineada')
        quoted = e.get('quoted', False) or e.get('prior_match', False)
        if quoted or not trusted or actor == 'DESCONOCIDO':
            state = 'ATRIBUCION_PENDIENTE'
        elif actor in THIRD:
            state = 'INFORMACION_DEL_TERCERO'
        elif actor == 'TITULAR':
            state = 'INFORMACION_DEL_TITULAR'
        elif target in THIRD:
            state = 'POSIBLE_DIVULGACION_DEL_GESTOR'
        elif target == 'TITULAR':
            state = 'GESTOR_A_TITULAR'
        else:
            state = 'RECEPTOR_PENDIENTE'
        row = dict(event=i, contact=anchor, provider=actor, recipient=target,
                   state=state, evidence=dict(e['evidence']), information=protected,
                   attribution='ESTIMATED_ROLE', confirmed=False, authority=False)
        ledger.append(row)
        if state in {'POSIBLE_DIVULGACION_DEL_GESTOR', 'ATRIBUCION_PENDIENTE', 'RECEPTOR_PENDIENTE'}:
            flags.append(dict(event=i, contact=anchor, provider=actor, recipient=target,
                              state=state, information=protected,
                              role_from_mrs=initial_role in THIRD))
    return dict(events=ledger, possible_disclosures=flags, authority=False)
