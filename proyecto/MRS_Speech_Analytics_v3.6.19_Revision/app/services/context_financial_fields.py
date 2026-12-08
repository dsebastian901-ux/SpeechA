"""Corroborate answers to bounded source questions, not whole-call guesses."""
import re
from app.services.conversation_evidence import normalize


def confirmation_clusters(data):
    from app.services.payment_lifecycle import frames, PAYMENT, OTHER, QUOTE, PAST, CONDITION, NEGATIVE_DECISION
    from app.services.payment_reply_scope import communication_repair
    from app.services.negotiation_chronology import HANDOFF
    source = normalize(data.get('texto', ''))
    rows = frames(data.get('texto', ''), data.get('segmentos') or [])

    def kind(row):
        value = row['text']
        if row['role'] in {'TITULAR','TERCERO','INTERLOCUTOR'} or OTHER.search(value) or QUOTE.search(value) or PAST.search(value):
            return None
        if re.search(r'\b(?:primer|segundo|tercer|restante|remanente)\b', value):
            return None  # one component is not a whole plan
        if not PAYMENT.search(source[max(0,row['start']-250):row['end']]):
            return None
        if not re.search(r'\b(?:confirm\w*|indica|indique|va a|aplicara|realizara)\b', value):
            return None
        if re.search(r'\b(?:monto|cantidad)\b', value):
            return 'AMOUNT'
        if re.search(r'\b(?:fecha|para que dia|cuando)\b', value) and not re.search(r'\b(?:corte|vencimiento|limite)\b',value):
            return 'PAYMENT_DATE'
        return None

    pairs=[]
    for i in range(len(rows)-3):
        first, answer1, second, answer2 = rows[i:i+4]
        k1,k2=kind(first),kind(second)
        if not k1 or not k2 or k1==k2 or HANDOFF.search(source[first['start']:answer2['end']]):
            continue
        if any(a['role'] in {'GESTOR','TERCERO'} or re.fullmatch(r'no(?:[, ]+(?:senor|senora|gracias))?[.! ]*', a['text']) or ((CONDITION.search(a['text']) or NEGATIVE_DECISION.search(a['text']))
               and not communication_repair(a['text'])) for a in (answer1,answer2)):
            continue
        pairs.append({'first':first,'last':answer2,'answers':[(k1,answer1),(k2,answer2)],'questions':[first,second]})
    return pairs


def fields_from_reading(data, reading, relation):
    if not data or reading.get('start') is None or reading.get('end') is None:
        return []
    from app.services.payment_lifecycle import QUOTE, CONDITION, NEGATIVE_DECISION
    from app.services.reported_payment_amounts import NUMBER, money_value
    from app.services.medium_review_plan import _timeline
    from app.services.analytics_service import AnalyticsService as A
    pairs = confirmation_clusters(data)
    if not pairs:
        return []
    cluster=max(pairs,key=lambda p:p['last']['end'])
    first,last,answers=cluster['first'],cluster['last'],cluster['answers']
    _,timeline=_timeline(data)
    value=normalize(reading.get('text','')).strip()
    value=re.sub(r'^(?:titular|cliente|interlocutor)\s*:\s*','',value)
    if QUOTE.search(value) or CONDITION.search(value) or NEGATIVE_DECISION.search(value) or '?' in value:
        return []
    call=A._parse_context_date((relation or {}).get('fecha'))

    def parse(rule, text):
        text=re.sub(r'^(?:si[, ]+|seria |son |de |por |el monto es )','',normalize(text)).strip(' .!')
        if rule=='AMOUNT':
            match=re.fullmatch('(?P<n>'+NUMBER+r')(?: pesos)?',text)
            number=money_value(match['n']) if match else None
            return float(number) if number is not None and number>=10 else None
        if call is None or not re.fullmatch(r'(?:hoy|manana|(?:el )?(?:dia )?\d{1,2}(?: de [a-z]+)?|(?:el )?(?:lunes|martes|miercoles|jueves|viernes|sabado|domingo))',text):
            return None
        parsed=A._extract_payment_promise_date_details('Pago '+text,call.isoformat())['date']
        return parsed.isoformat() if parsed is not None and call<=parsed and (parsed-call).days<=90 else None

    result=[]
    for rule,answer in answers:
        covered=[r for r in timeline if r['lo']<answer['end'] and answer['start']<r['hi']]
        if not covered or not any(r['start']<reading['end'] and reading['start']<r['end'] for r in covered):
            continue
        recovered=parse(rule,value)
        if recovered is None:
            continue
        primary=parse(rule,answer['text'])
        result.append({'rule':rule,'value':recovered,'text':reading['text'],
            'source_object':f"{first['start']}:{last['end']}",'source_object_end':last['end'],
            'source_query':first['text'],'source_conflict':primary is not None and primary!=recovered,
            'polarity':True,'attributed':True,'speaker_role':'CONTEXTO_RESPUESTA_FINANCIERA',
            'method':'RESPUESTA_CORROBORADA_A_CAMPO_SOLICITADO','human_verified':False})
    return result
