"""Importes ligados a un pago reportado, separados de fechas y propuestas."""
import re

from app.services.conversation_evidence import normalize


UNITS = dict(zip(('cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince '
                 'dieciseis diecisiete dieciocho diecinueve veinte veintiuno veintidos veintitres veinticuatro '
                 'veinticinco veintiseis veintisiete veintiocho veintinueve').split(), range(30)))
UNITS['un'] = UNITS['una'] = 1
UNITS['trecientos'] = 300  # Variante oral/ASR de trescientos; sin inferir desde Excel.
UNITS.update(dict(zip('treinta cuarenta cincuenta sesenta setenta ochenta noventa'.split(), range(30,100,10))))
UNITS.update(dict(zip('cien ciento doscientos trescientos cuatrocientos quinientos seiscientos setecientos ochocientos novecientos'.split(),
                     (100,100,200,300,400,500,600,700,800,900))))
WORDS = '|'.join(sorted([*UNITS,'mil'],key=len,reverse=True))
SMALL_WORDS = '|'.join(sorted(UNITS,key=len,reverse=True))
DIGIT_THOUSANDS = rf'\d{{1,3}}\s+mil(?:\s+(?:\d{{1,3}}(?!\d)|(?:{SMALL_WORDS})(?:\s+(?:y\s+)?(?:{SMALL_WORDS})){{0,4}}))?(?!\s+\d{{4,}})'
NUMBER = rf'(?:{DIGIT_THOUSANDS}|(?:(?:un|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve)\s+)?mil\s+\d{{1,3}}|\d{{1,3}}(?:[.,]\d{{3}})+(?:[.,]\d{{1,2}})?|\d{{1,7}}(?:[.,]\d{{1,2}})?|(?:{WORDS})(?:\s+(?:y\s+)?(?:{WORDS})){{0,7}})'
MONEY = re.compile(rf'(?<!\w)(?:\$\s*)?(?P<number>{NUMBER})(?:\s*pesos?)?(?!\w)')


def money_value(token):
    value=normalize(token).strip()
    digit_thousands=re.fullmatch(r'(\d{1,3})\s+mil(?:\s+(.+))?',value)
    if digit_thousands:
        remainder=money_value(digit_thousands[2]) if digit_thousands[2] else 0
        if remainder is None or not 0<=remainder<1000:return None
        return float(int(digit_thousands[1])*1000+remainder)
    hybrid=re.fullmatch(r'(?:(un|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve)\s+)?mil\s+(\d{1,3})',value)
    if hybrid:
        return float(UNITS.get(hybrid[1],1)*1000+int(hybrid[2]))
    if re.fullmatch(r'[\d.,]+',value):
        # Accept complete numeric forms, never repair an ambiguous ASR token.
        # In particular «1.613.92» is not a safe decimal or grouped integer.
        if re.fullmatch(r'\d+',value):
            return float(value)
        if re.fullmatch(r'\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?',value):
            return float(value.replace(',',''))
        if re.fullmatch(r'\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?',value):
            return float(value.replace('.','').replace(',','.'))
        if re.fullmatch(r'\d+[.,]\d{1,2}',value):
            return float(value.replace(',','.'))
        return None
    if not value:
        return None
    total=current=0
    for word in value.split():
        if word=='y': continue
        if word=='mil': total+=(current or 1)*1000; current=0
        elif word in UNITS: current+=UNITS[word]
        else: return None
    return float(total+current)


def mixed_digit_thousands(text):
    """Conservar el «mil» explícito del ASR; no usar el mínimo de Excel."""
    source=normalize(text)
    pattern=re.compile(rf'\b(?P<number>{DIGIT_THOUSANDS})(?:\s+pesos?)?\b')
    result=[]
    for match in pattern.finditer(source):
        amount=money_value(match['number'])
        if amount is not None and amount>0:
            result.append((match.start(),match.end(),amount,match.group()))
    return result


def reported_amounts(text, completion):
    """No atribuir al pago el saldo que anuncia el gestor ni horas/fechas.

    Acepta importe inmediato de «pagué» o respuesta a una pregunta de monto
    realizado. Mantiene evidencia y conflictos; no escoge el número más cómodo.
    """
    source=normalize(text)
    anchors=completion.get('evidence') or []
    candidates=[]
    def add(start,end,method,anchor):
        fragment=source[start:end]
        for match in MONEY.finditer(fragment):
            before=fragment[max(0,match.start()-75):match.start()]
            after=source[start+match.end():start+match.end()+32]
            if method!='RESPUESTA_IMPORTE_PAGADO' and before.strip():
                if not re.fullmatch(r'\s*(?:(?:de|por|fueron|fue|disculpe|el|mi|un|pago|minimo|pesos)\s*[, ]*)*',before):
                    continue
            if re.search(r'[.!?]\s+',before):
                continue
            if (re.search(r'\b(?:dia|fecha|corte|telefono|whatsapp|referencia|terminacion|digitos|folio|clabe)\s*(?:es|de|el|:)?\s*$',before)
                    or re.match(r'\s*(?:(?:por|al|cada) (?:el )?mes|horas?|dias?|meses?|anos?|semana|ocasion|de octubre|de noviembre|de diciembre|de enero)\b',after)):
                continue
            value=money_value(match['number'])
            if value is None or value<1: continue
            # No tomar un monto futuro/cancelación como pago anterior.
            if re.search(r'\b(?:tiene que|tendria que|debe|voy a|va a|tengo que|debo|solicita|solicitando|restante|saldo (?:total|vencido))\b[^.!?]{0,65}$',before):
                continue
            absolute_start=start+match.start()
            if any(c['start']==absolute_start for c in candidates): continue
            candidates.append({'amount':value,'start':absolute_start,'end':start+match.end(),
                'text':fragment,'method':method,'anchor':anchor})
            return

    for unit in anchors:
        a,b=unit['text_start'],unit['text_end']
        tail=source[b:min(len(source),b+180)]
        # Importe ligado al verbo, antes de cambiar de oración/pregunta.
        # Se permiten introducciones naturales y el día antes de «por la cantidad».
        direct=re.match(r'\s*[, ]*(?:(?:ya|senorita|senor|joven)\s*[, ]+){0,3}(?:(?:mi|el|un)\s+pago\s*)?(?:minimo(?: que me pidieron)? de |de |por |por la cantidad (?:que era el pago total )?de )?(?P<amount>'+NUMBER+r')(?:\s*pesos?)?\b',tail)
        if direct:
            add(b+direct.start('amount'),b+direct.end(),'IMPORTE_TRAS_PAGO_REPORTADO',a)
        for match in re.finditer(r'\b(?:por la cantidad (?:que era el pago total )?de|el total (?:es|fue) de|pague|lo pague|pago (?:de|por))\s+',tail):
            bridge=tail[:match.start()]
            if re.search(r'\b(?:manana|tendria|debe|voy a|tengo que|tiene que|'
                         r'(?:puede|podria|necesita) (?:usted )?(?:realizar|aplicar|hacer|cubrir|depositar|abonar))\b',bridge): continue
            add(b+match.end(),min(len(source),b+match.end()+95),'IMPORTE_DE_PAGO_REPORTADO',a)

    # Una pregunta puede quedar lejos de «ya pagué» cuando se comprueba antes
    # la fecha o el comprobante. La pregunta debe referirse al pago realizado.
    question=re.compile(
        r'\b(?:que cantidad (?:fue lo que pago|pago|pagaron|cubrio|deposito|aplico(?: pago)?|realizo(?: (?:su|el) pago)?)|'
        r'(?:la )?cantidad (?:de )?que pago|'
        r'de cuanto dice que lo hizo|'
        r'(?:de|por) que cantidad(?: (?:fue|lo (?:hizo|realizo)|realizo(?: (?:su|el) pago)?))?|'
        r'cual fue la cantidad|sobre que cantidad se realizo)\b[^?!]{0,45}[?!.]\s*')
    for match in question.finditer(source):
        # «La reestructuración, ¿a cuántos meses y por qué cantidad?»
        # pregunta por el calendario, no por el importe ya depositado. No
        # avanzar al siguiente número de esa respuesta si la cuota se excluyó.
        local=source[max(0,match.start()-110):match.end()]
        if (re.search(r'\b(?:reestructura(?:cion)?|estructuracion|mensualidades|meses)\b',local)
                and not re.search(r'\b(?:pago|pague|deposito|abono|cubrio|pagaron)\b',match.group())):
            continue
        previous=[u for u in anchors if 0<=match.start()-u['text_start']<=650]
        if not previous: continue
        anchor=previous[-1]['text_start']
        answer_end=min(len(source),match.end()+110)
        answer_start=match.end()
        intro=re.match(r'(?:(?:ah|bueno|pues)[, ]+)?(?:de )?',source[answer_start:answer_end])
        add(answer_start+intro.end(),answer_end,'RESPUESTA_IMPORTE_PAGADO',anchor)
    # ASR sin signos: «el día de ayer de qué cantidad fue disculpe de dos mil...».
    for match in re.finditer(r'\b(?:de que cantidad fue|que cantidad (?:pago|deposito))\s+(?:disculpe\s+)?(?:de\s+)?',source):
        previous=[u for u in anchors if 0<=match.start()-u['text_start']<=350]
        if previous:
            add(match.end(),min(len(source),match.end()+100),'RESPUESTA_IMPORTE_PAGADO',previous[-1]['text_start'])
    for match in re.finditer(r'\b(?:el dia de hoy |hoy |ayer )?(?:realizo|hizo) el pago por\s+',source):
        previous=[u for u in anchors if 0<=match.start()-u['text_start']<=650]
        if previous:
            add(match.end(),min(len(source),match.end()+85),'RECAPITULACION_PAGO_REPORTADO',previous[-1]['text_start'])

    candidates.sort(key=lambda x:x['start'])
    days=r'lunes|martes|miercoles|jueves|viernes|sabado|domingo|ayer|hoy'
    pairs=re.compile(rf'\b(?:el )?(?P<day1>{days}) (?:fue |de |pague )?(?P<a>{NUMBER})'
        rf'\s+y (?:el )?(?:dia )?(?P<day2>{days}) (?:fue |de |pague )?(?P<b>{NUMBER})\b')
    for pair in pairs.finditer(source):
        if pair['day1']==pair['day2']: continue
        if not any(0<=pair.start()-u['text_start']<=650 for u in anchors): continue
        amounts=[money_value(pair['a']),money_value(pair['b'])]
        if any(v is None or v<=0 for v in amounts): continue
        if candidates and not {c['amount'] for c in candidates}.issubset(set(amounts)): continue
        return {'amounts':amounts,'total':sum(amounts),
                'evidence':candidates+[{'text':pair.group(),'amounts':amounts,
                    'dates':[pair['day1'],pair['day2']],'method':'PAGOS_POR_DIAS_DISTINTOS'}],
                'review_required':False,'reason':''}
    # Las menciones de una misma cantidad son reiteraciones, no pagos nuevos.
    amounts=[]
    for item in candidates:
        if item['amount'] not in amounts: amounts.append(item['amount'])
    uncertain=any(re.search(r'\b(?:no recuerdo|no me acuerdo|creo que fueron|creo que eran)\b',c['text'])
                  for c in candidates)
    conflicting=len(amounts)>1
    return {'amounts':amounts if not conflicting else [],
            'total':amounts[0] if len(amounts)==1 and not uncertain else None,
            'evidence':candidates,'review_required':conflicting or uncertain,
            'reason':('Importe de pago reportado expresamente incierto; verificar el comprobante.' if uncertain else
                      'Importes de pagos reportados distintos; verificar eventos antes de sumarlos.' if conflicting else '')}
