"""Evidence-linked event ledger for the existing ONNX readout. No quality decisions."""
from copy import deepcopy
import re
from hechos import require,FIELDS

# Literal slots only. Leave unspecified dates unresolved and never compute a due date.
_AMOUNT=re.compile(r'\$\s*\d[\d,]*(?:\.\d+)?|\b(?:\d[\d,]*(?:\.\d+)?|(?:uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve)?\s*(?:mil|cien|doscientos|trescientos|cuatrocientos|quinientos|seiscientos|setecientos|ochocientos|novecientos))\s+(?:pesos|dólares)\b',re.I)
_DATE=re.compile(r'\b(?:pasado mañana|hoy|mañana|lunes|martes|miércoles|jueves|viernes|sábado|domingo|día \d{1,2}(?: de [a-záéíóú]+)?|\d{1,2}/\d{1,2}(?:/\d{2,4})?)\b',re.I)
_CLIENT={'TITULAR','FAMILIAR'}
_END={'REVOCADO','RECHAZADO'}


def slots(e,pattern):
    q=e['evidence']
    return [dict(event=e['index'],start=q['start']+m.start(),end=q['start']+m.end(),quote=m.group())
            for m in pattern.finditer(q['quote'])]


def reconstruct(events,speakers=None):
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
    for i,e in enumerate(events):
        require(i==e['index'],'Secuencia incompleta')
        f=e['fields']
        role,voice=speakers[i] if speakers is not None else (f['actor'],f['actor'])
        require(role in FIELDS['actor'] and isinstance(voice,str) and voice,'Actor no válido')
        act=f['accion']
        text=e['evidence']['quote']
        question='?' in text or '¿' in text
        client=role in _CLIENT
        amounts=slots(e,_AMOUNT)
        dates=slots(e,_DATE)
        r=dict(index=i,actor=role,speaker=voice,action=act,evidence=e['evidence'],
               amounts=amounts,dates=dates,state='OBSERVADO',links=[],coherent=e['coherent'])
        log.append(r)
        # Distinguish an identity transfer from a discussion about bank transfers.
        if question and act=='TRANSFERENCIA':
            r['state']='PREGUNTA'
            continue
        change=role not in ('GESTOR','DESCONOCIDO') and owner is not None and voice!=owner
        if act=='TRANSFERENCIA' or change:
            if current is not None:
                current['suspended_at']=i
                r['links'].append(current['last'])
            current=None
            pending=None
            owner=None
            r['state']='CAMBIO_INTERLOCUTOR'
        if role not in ('GESTOR','DESCONOCIDO'):
            owner=voice
        if act=='TRANSFERENCIA':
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
        conditional=client and (f['condicion']=='CONDICIONAL' or act=='TENTATIVA' and f['condicion']!='NINGUNA')
        accept=client and act=='COMPROMISO' and e['coherent']
        terminate=client and act in ('RECHAZO','RETRACTACION')
        if not (proposal or conditional or accept or terminate or (dates and current and not current['dates'])):
            continue
        if pending and not (proposal or amounts or dates or terminate or conditional):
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
        if proposal or amounts or not current:
            old=current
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
    state=current['state'] if current else (log[payments[-1]]['state'] if payments else 'SIN_ACUERDO')
    if conflicts:
        state='CONTRADICCION'
    return dict(events=log,plans=plans,payments=payments,contradictions=conflicts,
                closing=state,active=current['id'] if current else None,
                attribution='provided' if speakers is not None else 'estimated_role',
                origin='MODEL_HYPOTHESIS',training_allowed=False,classification_authority=False)
