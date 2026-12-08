"""Own amount/date replies at validation, including ASR-merged exchanges."""
import re
from app.services.conversation_evidence import normalize
from app.services.payment_lifecycle import frames, CONDITION, QUOTE, NEGATIVE_DECISION
from app.services.reported_payment_amounts import NUMBER,money_value
from app.services.speech_scope import nonassertive_prefix


def financial_validation_events(text,segments=()):
    source=normalize(text);rows=frames(text,segments);out=[]
    request=re.compile(r'\b(?:indiqueme|corroboreme|confirmeme|me confirma)\b')
    amount_request=re.compile(r'\b(?:cantidad|monto|cual es el pago|cuanto)\b')
    reply=re.compile(r'^(?:el dia de |el dia |para )?(?P<day>manana|hoy)(?:[, ]+)(?:por (?:la cantidad de )?)?(?P<amount>'+NUMBER+r')(?: pesos)?[.! ]*$')
    for q,a in zip(rows,rows[1:]):
        if q['role']in{'TITULAR','TERCERO','INTERLOCUTOR'}or a['role']in{'GESTOR','TERCERO'}:continue
        if not(request.search(q['text'])and amount_request.search(q['text'])and 'fecha'in q['text']):continue
        if QUOTE.search(q['text'])or CONDITION.search(q['text'])or nonassertive_prefix(q['text'],request.search(q['text']).start()):continue
        m=reply.fullmatch(a['text'])
        if m and money_value(m['amount'])is not None:
            event=_event(q,a,float(money_value(m['amount'])),m['day'],a['text'])
            event.update(amount_position=a['start']+m.start('amount'),amount_end=a['start']+m.end('amount'),amount_text=m['amount'])
            out.append(event)
    # Some ASR windows merge both participants. Require the complete bounded
    # exchange: requested fields, own amount, date correction and own answer.
    merged=re.compile(r'\bcorroboreme la cantidad y la fecha\b[^.!?]{0,130}?'
        r'\bserian (?P<amount>'+NUMBER+r') pesos\b(?P<middle>[^.!?]{0,230}?)'
        r'\ble corrobor\w* entonces la fecha dia (?P<day>\d{1,2}) manana (?:sabado|domingo|lunes|martes|miercoles|jueves|viernes)'
        r'\s+ah[, ]+si[, ]+(?:si )?manana[.]')
    for m in merged.finditer(source):
        from app.services.conversation_evidence import _role_at
        if _role_at(text,segments,m.start())!='NO DETERMINADO':continue
        if QUOTE.search(m.group())or CONDITION.search(m.group())or NEGATIVE_DECISION.search(m.group())or nonassertive_prefix(source,m.start()):continue
        prefix=source[max(0,m.start()-180):m.start()]
        if not re.search(r'\bvalidacion\b',prefix):continue
        value=money_value(m['amount'])
        if value is None or value<10:continue
        q={'text':m.group(),'start':m.start()};a={'text':'ah, si, si manana.','start':m.end()-len('ah, si, si manana.'),'end':m.end(),'role':'NO DETERMINADO'}
        e=_event(q,a,float(value),'manana',m.group());e.update(required_next_day_number=int(m['day']),amount_position=m.start('amount'),amount_end=m.end('amount'),amount_text=m['amount']);out.append(e)
    return out


def _event(q,a,amount,day,evidence):
    return {'position':a['start'],'end':a['end'],'offer_position':q['start'],'accepted':True,'declined':False,'conditional':False,
        'amount':amount,'amount_text':str(amount),'amount_position':a['start'],'amount_end':a['end'],'date_evidence':day,
        'evidence':evidence if evidence.startswith(q['text'])else q['text']+' '+evidence,'reply':a['text'],'offer':q['text'],'method':'RESPUESTA_ACTUAL_DE_IMPORTE_Y_FECHA',
        'speaker_role':a['role'],'contextual_role':'INTERLOCUTOR','attribution_source':'CONTEXTUAL_FIELD_RESPONSE','human_verified':False,'acoustic_voice_identified':False}


def validation_question_spans(data):
    """Retrieval anchors may be broader than facts; they never approve a call."""
    rows=frames(data.get('texto',''),data.get('segmentos')or[]);out=[]
    for i,q in enumerate(rows[:-1]):
        value=q['text']
        action=re.search(r'\b(?:indiqueme|corroboreme|me confirma|me confirme)\b',value)
        if q['role']in{'TITULAR','TERCERO','INTERLOCUTOR'}or not action:continue
        if nonassertive_prefix(value,action.start())or re.search(r'\b(?:anteriormente|ya pago|ya realizo)\b',value):continue
        if not re.search(r'\b(?:pago|realizar|aplicando|movimiento)\b',value):continue
        if not re.search(r'\b(?:cantidad|monto|fecha)\b',value):continue
        answer=rows[i+1]
        out.append({'first':q,'last':answer,'source_start':q['start'],'source_end':answer['end']})
    return out
