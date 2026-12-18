"""Evidence-linked event ledger for the existing ONNX readout. No quality decisions."""
from copy import deepcopy
import re
from .contract import require,FIELDS

# Literal slots only. Leave unspecified dates unresolved and never compute a due date.
_AMOUNT=re.compile(r'\$\s*\d[\d,]*(?:\.\d+)?|\b(?:\d[\d,]*(?:\.\d+)?|(?:uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve)?\s*(?:mil|cien|doscientos|trescientos|cuatrocientos|quinientos|seiscientos|setecientos|ochocientos|novecientos))\s+(?:pesos|dólares)\b',re.I)
_DATE=re.compile(r'\b(?:pasado mañana|hoy|mañana|lunes|martes|miércoles|jueves|viernes|sábado|domingo|día \d{1,2}(?: de [a-záéíóú]+)?|\d{1,2}/\d{1,2}(?:/\d{2,4})?)\b',re.I)
_CLIENT={'TITULAR','FAMILIAR'}
_END={'REVOCADO','RECHAZADO'}


def slots(e,pattern):
    q=e['evidence']
    return [dict(event=e['index'],start=q['start']+m.start(),end=q['start']+m.end(),quote=m.group())
            for m in pattern.finditer(q['quote'])]


def attach_terms(events):
    """Complete the memory inputs from grounded financial frames, not status labels."""
    from app.services.payment_lifecycle import PAYMENT, OTHER, PAST, QUOTE, CONDITION, FIRM, DATE
    from app.services.reported_payment_amounts import MONEY, money_value
    from app.services.conversation_evidence import normalize
    open_offer=None
    pending=None
    held={}
    speaker=None
    for e in events:
        fields=e['fields']
        actor=fields['actor']
        act=fields['accion']
        i=e['index']
        quoted=e['evidence']['quote']
        value=normalize(quoted)
        e.pop('response_to',None)
        if e.get('disputed') or QUOTE.search(value):
            pending=None
            continue
        if act=='TRANSFERENCIA' or (act=='IDENTIDAD' and actor in _CLIENT|{'TERCERO'}
                                   and not e['question'] and e['margin']['actor']>.12):
            if speaker!=actor or act=='TRANSFERENCIA':
                if speaker=='TITULAR' and open_offer is not None:
                    held[speaker]=open_offer
                speaker=actor if act=='IDENTIDAD' else None
                open_offer=held.pop(speaker,None)
                pending=None
            continue
        if e['channel'] or OTHER.search(value) or e['prior_match'] or PAST.search(value):
            pending=None
            e['secondary']=True
            continue
        terms=slots(e,_AMOUNT)
        financial=bool(PAYMENT.search(value))
        if financial and not terms and (act=='OFERTA' or e['question'] or e.get('payment_response')):
            for match in MONEY.finditer(quoted):
                raw=match['number']
                if (money_value(raw) or 0)<100:
                    continue
                prefix=normalize(quoted[:match.start()]).split()[-4:]
                if not set(prefix).intersection({'pago','deposito','monto','cantidad','abono','pagar'}):
                    continue
                offset=e['evidence']['start']
                terms.append(dict(event=i,start=offset+match.start('number'),
                                  end=offset+match.end('number'),quote=raw))
            if len(terms)==1:
                e['amount_evidence']=terms
        temporal=bool(DATE.search(value))
        question=e['question']
        conditional=bool(CONDITION.search(value) or e.get('conditional'))
        if conditional and not question and actor=='TITULAR' and (open_offer is not None or financial):
            e['conditional']=True
            if e.get('payment_response')=='ACCEPTANCE':
                e['payment_response']='CONDITIONAL'
        if (actor=='GESTOR' and financial and not e.get('payment_response')
                and (act=='OFERTA' and (temporal or terms or e['margin']['accion']>.075)
                     or question and (terms or temporal))):
            if not conditional:
                pending=i
                open_offer=i
                if act!='OFERTA':
                    fields.update(accion='OFERTA',intencion='NEGOCIAR',aceptacion='NO_APLICA',
                                  condicion='PREGUNTA')
            continue
        if question:
            if (open_offer is not None and actor=='GESTOR' and value.strip('¿?. ' )=='cuando'
                    and any(x.get('response_to')==open_offer and x.get('payment_response')=='ACCEPTANCE'
                            for x in events[open_offer+1:i])):
                pending=open_offer
                continue
            pending=None
            continue
        if pending is not None and actor not in ('GESTOR','FAMILIAR','TERCERO') and not conditional:
            date_answer=DATE.fullmatch(value.strip(' .!'))
            if date_answer and events[pending]['question'] and not e.get('payment_response'):
                e['date_answer_to']=pending
                e['response_to']=pending
                e['binding']='FECHA_PROPUESTA_POR_CLIENTE'
                # Giving a date is not sufficient evidence of consent.
                if actor=='TITULAR' and act not in ('RECHAZO','RETRACTACION'):
                    fields.update(accion='OTRO',intencion='NEGOCIAR',tiempo='FUTURO',
                                  condicion='NINGUNA',aceptacion='NO_APLICA',negacion='NO')
            # Short replies have authority only for a pending financial question.
            if (FIRM.fullmatch(value.strip(' .!')) and events[pending]['question']
                    and not e.get('payment_response') and not fields['negacion']=='SI'
                    and (slots(events[pending],_DATE) or slots(events[pending],_AMOUNT))):
                e['payment_response']='ACCEPTANCE'
                e['elliptical']=True
        if open_offer is not None and e.get('payment_response') and (not conditional or e['payment_response']=='CONDITIONAL'):
            e['response_to']=open_offer
            e['binding']='PROPUESTA_PENDIENTE' if pending is not None else 'RETOMA_POR_OBJETO'
            if e['payment_response']=='REJECTION':
                open_offer=None
            elif (e['payment_response']=='ACCEPTANCE' and actor=='TITULAR' and not conditional and
                  act not in ('RECHAZO','RETRACTACION','PAGO_PREVIO','TENTATIVA','PAGO_NEGADO')):
                fields.update(accion='COMPROMISO',intencion='NEGOCIAR',tiempo='FUTURO',
                              condicion='NINGUNA',aceptacion='SI',negacion='NO')
        if actor!='GESTOR' or not financial:
            pending=None


def reconstruct(events,speakers=None,*,include_financial=True):
    """Optional aligned role and stable speaker ID per segment, from an external source."""
    if speakers is not None:
        require(len(speakers)==len(events),'Desalineación de interlocutores')
    log=[]
    plans=[]
    payments=[]
    conflicts=[]
    owner=None
    current=None
    pending=None
    last_payment={}
    suspended={}
    decisive=None
    for i,e in enumerate(events):
        require(i==e['index'],'Secuencia incompleta')
        f=e['fields']
        role,voice=speakers[i] if speakers is not None else (f['actor'],f['actor'])
        require(role in FIELDS['actor'] and isinstance(voice,str) and voice,'Actor no válido')
        act=f['accion']
        text=e['evidence']['quote']
        question='?' in text or '¿' in text
        client=role in _CLIENT
        amounts=e.get('amount_evidence') or slots(e,_AMOUNT)
        dates=slots(e,_DATE)
        r=dict(index=i,actor=role,speaker=voice,action=act,evidence=e['evidence'],
               amounts=amounts,dates=dates,state='OBSERVADO',links=[],coherent=e['coherent'])
        log.append(r)
        # Distinguish an identity transfer from a discussion about bank transfers.
        if question and act=='TRANSFERENCIA':
            r['state']='PREGUNTA'
            continue
        # Role guesses on a courtesy or incidental message do not establish a handover.
        identified=act=='IDENTIDAD' and e['coherent'] and not question
        switch=role not in ('GESTOR','DESCONOCIDO') and (speakers is not None or identified)
        if act=='TRANSFERENCIA' or (switch and owner is not None and voice!=owner):
            if current is not None:
                if current['state']=='ACEPTADO':
                    decisive=current
                current['suspended_at']=i
                if owner is not None:
                    suspended[owner]=(current,pending)
                r['links'].append(current['last'])
            current=None
            pending=None
            owner=None
            r['state']='CAMBIO_INTERLOCUTOR'
        if act=='TRANSFERENCIA':
            continue
        if switch:
            owner=voice
            if current is None and voice in suspended and (speakers is not None or role=='TITULAR'):
                current,pending=suspended.pop(voice)
                current.pop('suspended_at',None)
                r['links'].append(current['last'])
                r['state']='RETOMADO'
        if client and owner is None:
            owner=voice
        if client and voice!=owner:
            r['state']='OTRA_VOZ'
            continue
        if not e['coherent'] or e.get('disputed'):
            r['state']='NO_CORROBORADO'
            continue
        if e.get('secondary') and act not in ('PAGO_PREVIO','PAGO_NEGADO'):
            pending='OTRO_ASUNTO'
            r['state']='OTRO_ASUNTO'
            continue
        if act=='COMPROBANTE' or (question and act in ('MEDIO','RECADO_PROPUESTO','IDENTIDAD','OTRO')):
            pending=act
            r['state']='OTRO_ASUNTO'
            continue
        if not question and client and act in ('PAGO_PREVIO','PAGO_NEGADO'):
            previous=last_payment.get(voice)
            if previous is not None:
                r['links'].append(previous)
                if log[previous]['action']!=act:
                    conflicts.append([previous,i])
            last_payment[voice]=i
            payments.append(i)
            r['state']=act
            pending='PAGO'
            continue
        proposal=role=='GESTOR' and (act=='OFERTA' or (question and amounts and act not in ('IMPORTE','MORA_DETALLADA')))
        if question and not proposal:
            continue
        if not proposal and not client:
            continue
        conditional=client and act=='TENTATIVA' and (e.get('conditional') or e.get('payment_response')=='CONDITIONAL' or e.get('margin',{}).get('accion',1)>.12)
        if client and e.get('conditional') and e.get('payment_response')=='CONDITIONAL':
            conditional=True
        accept=client and act=='COMPROMISO' and e['coherent'] and not conditional
        terminate=client and act in ('RECHAZO','RETRACTACION')
        if not (proposal or conditional or accept or terminate or (dates and current and (not current['dates'] or e.get('date_answer_to') is not None))):
            continue
        if pending and not (proposal or amounts or dates or terminate or conditional or e.get('payment_response')):
            r['state']='REFERENCIA_DUDOSA'
            continue
        if (terminate or accept) and not current and not amounts:
            r['state']='SIN_ANTECEDENTE'
            continue
        if conditional and not current and not amounts:
            r['state']='CONDICION_SIN_PLAN'
        if current and current['state'] in _END and not (proposal or amounts):
            r['state']='SIN_ANTECEDENTE'
            continue
        if (current and current['state'] not in _END and not pending
                and (proposal or e.get('date_answer_to') in current['history'])
                and (amounts or dates) and current['state']!='ACEPTADO'):
            # Merge only complementary terms inside the same open exchange.
            add_date=bool(current['amounts'] and len(dates)==1 and not amounts and
                          (not current['dates'] or e.get('date_answer_to') in current['history']))
            add_amount=bool(not current['amounts'] and len(current['dates'])==1
                            and len(amounts)==1 and not dates and proposal)
            if add_date or add_amount:
                if add_date:
                    current['dates']=dates
                else:
                    current['amounts']=amounts
                r['links'].append(current['last'])
                if (add_date and client and current['state']=='INCOMPLETO'
                        and not current['conditions'] and len(current['amounts'])==1
                        and any(log[j]['action']=='COMPROMISO' and log[j]['speaker']==voice
                                for j in current['history'])):
                    current['state']='ACEPTADO'
                r.update(state='TERMINOS_COMPLETADOS',plan=current['id'])
                current['history'].append(i)
                current['last']=i
                continue
        if proposal and current and not amounts and not dates and current['state'] not in _END:
            # An unanswered request for confirmation is still about the open terms.
            r['links'].append(current['last'])
            r.update(state='REITERACION',plan=current['id'])
            current['history'].append(i)
            current['last']=i
            continue
        if proposal or amounts or not current:
            old=current
            # A later offer cannot silently replace a prior accepted plan.
            if old and old['state']=='ACEPTADO':
                decisive=old
            current=dict(id=len(plans),amounts=amounts,dates=dates,conditions=[],actor=owner,
                         last=i,state='PROPUESTO',history=[],previous=None)
            if old:
                current['previous']=old['id']
                r['links'].append(old['last'])
                if old['state'] not in _END:
                    if not amounts:
                        current['amounts']=deepcopy(old['amounts'])
                    # Only inherit dates on an explicit continuation.
                    if not dates and 'mismo día' in text.casefold():
                        current['dates']=deepcopy(old['dates'])
                    if not (proposal and amounts and dates and old['amounts'] and
                            [a['quote'] for a in amounts]!=[a['quote'] for a in old['amounts']]):
                        current['conditions']=list(old['conditions'])
            plans.append(current)
        elif current['last']!=i:
            r['links'].append(current['last'])
        pending=None
        if client:
            current['actor']=voice
        if dates and not current['dates']:
            current['dates']=dates
        if conditional:
            current['conditions'].append(i)
        if terminate:
            current['state']='REVOCADO' if act=='RETRACTACION' else 'RECHAZADO'
        elif current['conditions']:
            current['state']='CONDICIONADO'
        elif accept:
            complete=len(current['amounts'])==len(current['dates'])==1
            current['state']='ACEPTADO' if complete else 'INCOMPLETO'
        elif not proposal:
            current['state']='INCOMPLETO'
        current['last']=i
        current['history'].append(i)
        r.update(state=current['state'],plan=current['id'])
    if current and current['state'] in _END and decisive and current['actor']==decisive['actor']:
        decisive=None
    focus=current
    if decisive and (current is None or current['state']=='PROPUESTO'):
        focus=decisive
    state=focus['state'] if focus else (log[payments[-1]]['state'] if payments else 'SIN_ACUERDO')
    if conflicts:
        state='CONTRADICCION'
    from .financial_memory import financial_memory
    return dict(events=log,plans=plans,payments=payments,contradictions=conflicts,
                financial=financial_memory(events,speakers) if include_financial else None,
                closing=state,active=focus['id'] if focus else None,
                negotiating=current['id'] if current else None,
                attribution='provided' if speakers is not None else 'estimated_role',
                origin='MODEL_HYPOTHESIS',training_allowed=False,classification_authority=False)
