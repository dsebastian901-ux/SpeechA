"""Bind a named payment option to its source amount and a later firm date.

A choice, matching numeric recap, date question and recipient's answer form
one scalar payment object. No spreadsheet, label, voice identity or guessed
amount participates. An incomplete installment plan is not replaced here.
"""
import re
from app.services.conversation_facts import shared_evidence

LABELS = {
    'MINIMUM': r'(?:pago )?minimo',
    'MONTHLY': r'(?:mensualidad|pago mensual)',
    'TOTAL': r'(?:saldo total|pago total|total a pagar)',
    'REMAINDER': r'(?:restante|remanente|diferencia)',
}
METHOD = 'SELECCION_REFERENCIAL_DE_OPCION_Y_FECHA'


@shared_evidence
def selected_option_events(text, segments=()):
    from app.services.conversation_evidence import normalize, _payment_review_condition, _payment_review_deferral
    from app.services.payment_lifecycle import frames
    from app.services.payment_intent_frames import PAST, QUOTE, CONDITION, DATE, OTHER
    from app.services.reported_payment_amounts import NUMBER, money_value
    from app.services.speech_scope import nonassertive_prefix, instructional_rehearsal
    from app.services.negotiation_chronology import HANDOFF
    rows = frames(text, segments); source = normalize(text); events = []
    query = re.compile(r'\b(?:lo |este pago lo |el pago lo |su pago lo )?'
        r'(?:aplicaria|realizaria|depositaria|pagaria|estaria (?:aplicando|realizando|depositando))\b')
    component = re.compile(r'\b(?:(?:primer[oa]?|segund[oa]|tercer[oa]?) (?:pago|abono|parcialidad)|'
        r'parcialidades|exhibiciones|(?:dos|tres|cuatro|\d+) (?:pagos|abonos))\b')
    first_component = component.search(source)
    def safe(row, recipient=False):
        value = row['text']
        bad_role = row['role'] in ({'GESTOR','TERCERO'} if recipient else {'TITULAR','INTERLOCUTOR','TERCERO'})
        return not (bad_role or HANDOFF.search(value) or PAST.search(value) or QUOTE.search(value) or CONDITION.search(value)
            or re.search(r'\b(?:no|nunca|jamas|creo|tal vez)\b',value)
            or _payment_review_condition(value) or _payment_review_deferral(value))
    for i, offer in enumerate(rows[:-3]):
        if not safe(offer) or (first_component and first_component.start()<offer['end']):continue
        options = {}
        for kind, label in LABELS.items():
            for match in re.finditer(r'\b'+label+r'\b',offer['text']):
                if nonassertive_prefix(offer['text'],match.start()) or instructional_rehearsal(offer['text'],match.start()):continue
                tail = offer['text'][match.end():]
                number = re.match(r'\s*(?:(?:es|seria|son|por|de|la cantidad|cantidad|monto|del)\s+)*'
                    r'(?:\$\s*)?(?P<amount>'+NUMBER+r')(?!\w)',tail)
                if not number:continue
                value = money_value(number['amount'])
                if value is not None and value>=10:
                    options.setdefault(kind,set()).add(float(value))
        choice = rows[i+1]
        if not options or not safe(choice,True) or '?' in choice['text']:continue
        selected = None
        for kind in ('MINIMUM','MONTHLY'):
            pattern = (r'(?:(?:si|bueno|pues|entonces)[, ]+)*(?:seria |prefiero |quiero |elijo |'
                       r'me quedo con |voy con |voy a realizar |pagare )?(?:solo |solamente )?(?:el |la )?'
                       + LABELS[kind] + r'[.! ]*')
            if re.fullmatch(pattern,choice['text']):selected=kind
        if selected is None or len(options.get(selected,set()))!=1:continue
        amount = next(iter(options[selected])); recap = rows[i+2]
        if not safe(recap):continue
        q = query.search(recap['text']); qrow = recap
        if q:
            recap_text = recap['text'][:q.start()]
            answer_index = i+3
        else:
            recap_text = recap['text']; qrow = rows[i+3]
            q = query.search(qrow['text']); answer_index=i+4
            if not q or answer_index>=len(rows) or not safe(qrow):continue
        if not DATE.search(qrow['text'][q.start():]) or OTHER.search(qrow['text']):continue
        candidates=[]
        for number in re.finditer(NUMBER,recap_text):
            if re.search(r'\b(?:a las|el dia|dia|telefono|numero)\s*$',recap_text[:number.start()]):continue
            value = money_value(number.group())
            if value is not None and value>=10:candidates.append((number,float(value)))
        if len({value for _,value in candidates})!=1 or not candidates or abs(candidates[0][1]-amount)>.009:continue
        number=candidates[0][0]; reply=rows[answer_index]
        if not safe(reply,True) or '?'in reply['text']or re.search(r'\bo\b',reply['text']):continue
        dates=[]
        for date_match in DATE.finditer(reply['text']):
            before=reply['text'][:date_match.start()]
            after=reply['text'][date_match.end():]
            if re.search(r'\b(?:a las|alas|las|a la)\s*$',before):continue
            if re.match(r'\s*(?:pesos|pagos|meses|horas|digitos)\b',after):continue
            dates.append(date_match.group())
        if len(dates)!=1:continue
        # Keep selected terms separate from proof containing rejected alternatives.
        proof = rows[i:answer_index+1]
        selected_text = recap_text.strip()+' '+reply['text']
        events.append({'position':reply['start'],'end':reply['end'],'accepted':True,
            'declined':False,'conditional':False,'method':METHOD,'selected_option':selected,
            'amount':amount,'amount_position':recap['start']+number.start(),
            'amount_end':recap['start']+number.end(),'amount_text':number.group(),
            'amount_source':'SOURCE_OPTION_AND_MATCHING_NUMERIC_RECAP',
            'offer':offer['text'],'offer_position':offer['start'],'reply':reply['text'],
            'date_evidence':reply['text'],'evidence':selected_text,'plan_text':selected_text,
            'binding_evidence':[{'position':r['start'],'end':r['end'],'text':r['text'],'speaker_role':r['role']}for r in proof],
            'speaker_role':reply['role'],'human_verified':False,'acoustic_voice_identified':False})
    return events
