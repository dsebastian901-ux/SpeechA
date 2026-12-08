"""Accepted recaps with a source span for each amount/date and final answer."""
import re
from datetime import date,timedelta
from decimal import Decimal
from app.services.conversation_evidence import normalize, _role_at
from app.services.payment_lifecycle import frames, FIRM, CONDITION, QUOTE, NEGATIVE_DECISION
from app.services.reported_payment_amounts import NUMBER,money_value
from app.services.negotiation_chronology import HANDOFF


def _day(value, call_date):
    if value in {'hoy','manana'}:return call_date+timedelta(days=value=='manana')
    try:result=date(call_date.year,call_date.month,int(value))
    except ValueError:return None
    return result if result>=call_date else None


def _answer(row):
    return (row['role']not in{'GESTOR','TERCERO'}and FIRM.match(row['text'])and
        '?'not in row['text']and not(CONDITION.search(row['text'])or QUOTE.search(row['text'])or NEGATIVE_DECISION.search(row['text'])))


def recapped_calendars(text,segments,call_date):
    if not isinstance(call_date,date):return []
    source=normalize(text);rows=frames(text,segments);results=[]
    day=r'(?:hoy|manana|\d{1,2})'
    forward=re.compile(r'\b(?:el )?dia (?:de )?(?P<day>'+day+r')\s*(?:de igual forma[, ]*|por (?:la cantidad de )?|de )?(?P<amount>'+NUMBER+r')(?: pesos)?(?=[,. ]|$)')
    first=re.compile(r'^(?:son )?(?P<amount>'+NUMBER+r')(?: pesos)? (?:el )?dia (?:de )?(?P<day>'+day+r')\b')
    for idx,row in enumerate(rows):
        if row['role']in{'TITULAR','TERCERO','INTERLOCUTOR'}or QUOTE.search(row['text'])or CONDITION.search(row['text']):continue
        pieces=[]
        for pattern in (first,forward):
            for m in pattern.finditer(row['text']):
                amount=money_value(m['amount']);when=_day(m['day'],call_date)
                if amount is None or amount<10 or when is None:continue
                if pieces and any(abs(m.start()-v[0])<3 for v in pieces):continue
                pieces.append((m.start(),float(amount),when,m.group()))
        pieces.sort()
        if len(pieces)not in{2,3}or len({x[2]for x in pieces})!=len(pieces):continue
        # A complete calendar needs a request to confirm this very plan and
        # the recipient's immediate acceptance. A bare yes elsewhere is not it.
        tail=rows[idx+1:idx+5];answer=None
        for j,q in enumerate(tail[:-1]):
            if HANDOFF.search(q['text'])or re.search(r'\b(?:otra propuesta|otro convenio|whatsapp|telefono|comprobante)\b',q['text']):break
            if re.search(r'\bconfirm(?:a|e|o|aria)\b[^.!?]{0,45}\b(?:sus pagos|los pagos|el convenio|este plan)\b',q['text']) and q['role']not in{'TITULAR','TERCERO','INTERLOCUTOR'}and _answer(tail[j+1]):answer=tail[j+1];break
        if answer is None:continue
        results.append(_plan(pieces,source[row['start']:answer['end']],row['start'],answer['start'],answer['end'],'CALENDARIO_RECAPITULADO_Y_ACEPTADO'))
    # A second amount can be supplied in the recipient's direct answer to
    # the second dated component. Nothing is obtained from the spreadsheet.
    from app.services.analytics_service import AnalyticsService as A
    for idx,row in enumerate(rows[:-3]):
        value=row['text']
        if row['role']in{'TITULAR','TERCERO','INTERLOCUTOR'}or QUOTE.search(value):continue
        m=re.search(r'\b(?:es )?el dia de manana\b[^.!?]{0,65}\bde (?P<amount>'+NUMBER+r') pesos',value)
        if not m:continue
        q,answer,ack=rows[idx+1:idx+4]
        if not re.search(r'\bsiguiente pago\b',q['text'])or q['role']in{'TITULAR','TERCERO','INTERLOCUTOR'}or not _answer(ack):continue
        own=re.fullmatch(r'si[, ]+de (?P<amount>'+NUMBER+r')[.! ]*',answer['text'])
        if not own or answer['role']in{'GESTOR','TERCERO'}:continue
        parsed=A._extract_payment_promise_date_details(q['text'],call_date.isoformat()).get('date')
        if parsed is None:
            spoken=re.search(r'\bdia (?P<n>'+NUMBER+r') (?:en|de) (?P<month>enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)\b',q['text'])
            if spoken:
                months='enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split()
                try:parsed=date(call_date.year,months.index(spoken['month'])+1,int(money_value(spoken['n'])))
                except (ValueError,TypeError):pass
        amounts=[money_value(m['amount']),money_value(own['amount'])]
        if parsed is None or parsed<=call_date or any(v is None or v<10 for v in amounts):continue
        results.append(_plan([(0,float(amounts[0]),call_date+timedelta(days=1),m.group()),(1,float(amounts[1]),parsed,q['text']+' '+answer['text'])],source[row['start']:ack['end']],row['start'],ack['start'],ack['end'],'SEGUNDA_PARCIALIDAD_COMPLETADA_POR_RESPUESTA'))
    return results


def _plan(pieces,evidence,start,position,end,method):
    return {'confirmed':True,'amounts':[p[1]for p in pieces],'total':float(sum(Decimal(str(p[1]))for p in pieces)),
        'dates':[{'installment':i+1,'date':p[2].isoformat(),'text':str(p[2].day),'evidence':p[3]}for i,p in enumerate(pieces)],
        'evidence':evidence,'source_start':start,'position':position,'end':end,'method':method,'human_verified':False,'acoustic_voice_confirmed':False}
