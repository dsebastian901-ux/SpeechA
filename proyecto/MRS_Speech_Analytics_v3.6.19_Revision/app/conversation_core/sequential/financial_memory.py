"""Structured negotiation ledger attached to r75's existing event memory.

Records explicit slots and their provenance, never chooses a date by proximity,
computes a missing total, or grants authority to a model. No policy imports.
"""
from copy import deepcopy
from decimal import Decimal
import re
from .contract import require
from app.services.conversation_evidence import normalize
from app.services.reported_payment_amounts import NUMBER, money_value

_MONEY = re.compile(rf'(?<!\w)(?:\$\s*(?P<currency>{NUMBER})|(?P<pesos>{NUMBER})\s+pesos?\b)', re.I)
_DATE = re.compile(r'\b(?:\d{1,2}/\d{1,2}(?:/\d{2,4})?|(?:d[ií]a\s+)?\d{1,2}\s+de\s+'
                   r'(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)'
                   r'(?:\s+de\s+\d{4})?|pasado mañana|hoy|mañana|lunes|martes|miércoles|jueves|viernes|sábado|domingo)\b', re.I)
_ORDINAL = re.compile(r'\b(?:(primer[oa]?|segund[oa]|tercer[oa]?)\s+(?:pago|abono|parcialidad)|'
                      r'(?:pago|abono|parcialidad)\s+(?:n[uú]mero\s+)?([1-9]\d?))\b', re.I)
_COUNT = re.compile(r'\b(dos|tres|cuatro|cinco|seis|\d+)\s+(?:pagos|parcialidades|exhibiciones|mensualidades)\b', re.I)
_CHANGE = re.compile(r'\b(?:mejor|en lugar|cambi|rectific|corrij|modific)', re.I)
_ALTERNATIVE = re.compile(r'\b(?:alternativa|o bien|otra opci[oó]n)\b', re.I)


def cited(e, match):
    q = e['evidence']
    return dict(event=e['index'], start=q['start']+match.start(),
                end=q['start']+match.end(), quote=match.group())


def terms(e):
    """Explicit denomination and clause-local pairs. Ambiguity is preserved."""
    text = e['evidence']['quote']
    result = dict(total=[], initial=[], installments=[], unassigned=[], dates=[], counts=[], alternatives=[])
    for m in _COUNT.finditer(text):
        v = money_value(normalize(m[1]))
        result['counts'].append(dict(cited(e,m), value=int(v)))
    if _ALTERNATIVE.search(text):
        result['alternatives'].append(dict(event=e['index'], **e['evidence']))
    clauses=[]
    for clause in re.finditer(r'(?:[^;.!?]|\.(?=\d))+',text):
        ordinals=list(_ORDINAL.finditer(clause.group()))
        # Explicit ordinal boundaries, not distance, bind each installment's
        # amount/date. An unlabeled list with two dates remains ambiguous.
        cuts=[clause.start()]+[clause.start()+m.start() for m in ordinals]+[clause.end()]
        cuts=sorted(set(cuts))
        clauses.extend(zip(cuts,cuts[1:]))
    for start,end in clauses:
        fragment = text[start:end]
        amounts = list(_MONEY.finditer(fragment))
        dates = list(_DATE.finditer(fragment))
        ordinals = list(_ORDINAL.finditer(fragment))
        def slot(m):
            # Clause-local offsets are translated to the original transcript.
            q=e['evidence']
            return dict(event=e['index'], start=q['start']+start+m.start(),
                        end=q['start']+start+m.end(), quote=m.group())
        date_slots = [slot(m) for m in dates]
        result['dates'].extend(date_slots)
        # Multiple slots are deliberately NOT zipped: an amount followed by two
        # possible dates does not tell us which date was accepted.
        ordinal = None
        if len(ordinals)==1:
            o=ordinals[0]
            ordinal=int(o[2]) if o[2] else {'primer':1,'primero':1,'primera':1,
                'segundo':2,'segunda':2,'tercer':3,'tercero':3,'tercera':3}[normalize(o[1])]
        kind='installments' if ordinal is not None else 'unassigned'
        folded=normalize(fragment)
        if re.search(r'\b(?:importe total|total a pagar|en total|saldo total)\b',folded):
            kind='total'
        elif re.search(r'\b(?:pago inicial|anticipo|enganche)\b',folded):
            kind='initial'
        for m in amounts:
            amount=dict(slot(m), value=money_value(m['currency'] or m['pesos']))
            entry=dict(amount=amount, dates=deepcopy(date_slots), installment=ordinal,
                       event=e['index'], ambiguous=len(amounts)!=1 or len(dates)>1)
            result[kind].append(entry)
        # A date-only installment intervention is a complementary term, not consent.
        if not amounts and ordinal is not None and date_slots:
            result['installments'].append(dict(amount=None, dates=date_slots,
                installment=ordinal,event=e['index'],ambiguous=len(dates)!=1))
    return result


def complete(plan):
    if plan['alternatives'] or plan['conditions'] or plan['conflicts']:
        return False
    installments=plan['installments']
    if installments:
        if plan['payments']:
            return False  # Unassigned amounts cannot silently disappear.
        expected=plan['count']
        if expected is None or set(installments)!=set(range(1,expected+1)):
            return False
        entries=list(installments.values())
        if plan['initial_payment']:
            entries.append(plan['initial_payment'])
    else:
        entries=plan['payments']
        if len(entries)!=1:
            return False
    grounded=bool(entries) and all(e['amount'] and e['amount']['value'] is not None
        and len(e['dates'])==1 and not e['ambiguous'] for e in entries)
    if not grounded:
        return False
    totals={e['amount']['value'] for e in plan['total']}
    if len(totals)>1 or None in totals:
        return False
    if totals:
        # Check a stated total; never manufacture one when it was not spoken.
        actual=sum(Decimal(str(e['amount']['value'])) for e in entries)
        if actual!=Decimal(str(next(iter(totals)))):
            return False
    return True


def financial_memory(events, speakers=None):
    if speakers is not None:
        require(len(speakers)==len(events),'Desalineación financiera de interlocutores')
    plans=[]
    past=[]
    observations=[]
    current=None
    voice=None
    pending=None
    revoked=set()
    for i,e in enumerate(events):
        require(e['index']==i,'Secuencia financiera incompleta')
        f=e['fields']
        actor, speaker=speakers[i] if speakers is not None else (f['actor'],f['actor'])
        action=f['accion']
        question=e.get('question','?' in e['evidence']['quote'])
        observed=dict(event=i,actor=actor,speaker=speaker,action=action,evidence=dict(e['evidence']))
        observations.append(observed)
        if not e['coherent'] or e.get('disputed') or e.get('quoted'):
            observed['state']='NO_CORROBORADO'
            pending=None
            continue
        if action=='TRANSFERENCIA' and not question:
            current=voice=pending=None
            observed['state']='CAMBIO_INTERLOCUTOR'
            continue
        if actor in {'TITULAR','FAMILIAR','TERCERO'} and (action=='IDENTIDAD' or speakers is not None):
            if voice is not None and voice!=speaker:
                current=pending=None
            voice=speaker
        if action in {'PAGO_PREVIO','PAGO_NEGADO'} and not question:
            past.append(dict(observed,terms=terms(e)))
            pending=None
            continue
        if e.get('secondary') or e.get('channel') or action=='COMPROBANTE' or e.get('prior_match'):
            pending=None
            continue
        t=terms(e)
        proposal=actor=='GESTOR' and action=='OFERTA'
        response=actor=='TITULAR' and not question and action in {'COMPROMISO','TENTATIVA','RECHAZO','RETRACTACION'}
        complement=(current is not None and (proposal or e.get('date_answer_to') is not None or
                    t['installments']) and (t['dates'] or t['installments'] or t['total']))
        if not (proposal or response or complement):
            continue
        # Explicit supplied voice IDs cannot be conflated even for identical roles.
        if response and current and current['owner'] not in (None,speaker):
            observed['state']='OTRA_VOZ'
            continue
        values=t['total']+t['initial']+t['installments']+t['unassigned']
        full_change=bool(current and values and not t['installments'] and
                         (current['payments'] or current['installments']))
        alternative=bool(t['alternatives'])
        modification=bool(_CHANGE.search(e['evidence']['quote']))
        if current is None and (not proposal and not values):
            observed['state']='SIN_ANTECEDENTE'
            continue
        if current is None or alternative or full_change:
            old=current
            current=dict(id=len(plans),previous=old['id'] if old else None,owner=voice,
                         offer=i,counteroffers=[],total=[],initial_payment=None,installments={},
                         payments=[],count=None,conditions=[],alternatives=[],acceptance=[],
                         acceptance_history=[],
                         rejection=[],modifications=[],history=[],conflicts=[],state='PROPUESTO')
            plans.append(current)
            if response and values:
                current['counteroffers'].append(i)
            if alternative and old:
                current['alternatives'].append(old['id'])
        current['history'].append(i)
        observed['plan']=current['id']
        if t['counts']:
            counts={s['value'] for s in t['counts']}
            if len(counts)!=1 or current['count'] not in (None,next(iter(counts))):
                current['conflicts'].append(dict(event=i,kind='NUMERO_PARCIALIDADES'))
            else:
                current['count']=next(iter(counts))
        if t['total']:
            current['total'].extend(t['total'])
        if t['initial']:
            if len(t['initial'])==1 and (not current['initial_payment'] or modification):
                current['initial_payment']=t['initial'][0]
            else:
                current['conflicts'].append(dict(event=i,kind='PAGO_INICIAL'))
        for entry in t['installments']:
            key=entry['installment']
            previous=current['installments'].get(key)
            if previous:
                joined=deepcopy(previous)
                changed=bool(entry['amount'] and previous['amount'] and
                             entry['amount']['value']!=previous['amount']['value']) or bool(
                             entry['dates'] and previous['dates'] and entry['dates']!=previous['dates'])
                if changed and not modification:
                    current['conflicts'].append(dict(event=i,kind='TERMINOS_CONTRADICTORIOS',installment=key))
                    continue
                if changed:
                    current['modifications'].append(dict(event=i,installment=key,previous=previous))
                    current['acceptance']=[]
                if entry['amount']:
                    joined['amount']=entry['amount']
                if entry['dates']:
                    joined['dates']=entry['dates']
                joined['ambiguous']=previous['ambiguous'] or entry['ambiguous']
                current['installments'][key]=joined
            else:
                current['installments'][key]=entry
        if t['unassigned']:
            current['payments'].extend(t['unassigned'])
        elif complement and len(current['payments'])==1 and not current['payments'][0]['dates']:
            current['payments'][0]['dates']=t['dates']
            current['payments'][0]['ambiguous']=len(t['dates'])!=1
        if e.get('conditional') or action=='TENTATIVA' and f['condicion']=='CONDICIONAL':
            current['conditions'].append(dict(event=i,evidence=dict(e['evidence'])))
        if action in {'RECHAZO','RETRACTACION'} and response:
            current['rejection'].append(i)
            current['acceptance']=[]
            current['state']='REVOCADO' if action=='RETRACTACION' else 'RECHAZADO'
            if action=='RETRACTACION':
                revoked.update(p['id'] for p in plans if p['owner'] in (None,speaker))
        elif response and action=='COMPROMISO' and not e.get('conditional'):
            bound=e.get('response_to') in current['history'][:-1] or pending==current['id']
            if values or bound:
                current['owner']=speaker
                current['acceptance'].append(i)
                current['acceptance_history'].append(i)
                current['state']='ACEPTADO' if complete(current) else 'INCOMPLETO'
        elif current['conditions']:
            current['state']='CONDICIONADO'
        elif complement and current['acceptance'] and complete(current):
            current['state']='ACEPTADO'
        elif current['state']=='ACEPTADO' and (values or modification):
            current['acceptance']=[]
            current['state']='PROPUESTO'
        pending=current['id'] if proposal or complement else None
    accepted=[p['id'] for p in plans if p['state']=='ACEPTADO' and p['id'] not in revoked]
    return dict(plans=plans,previous_payments=past,observations=observations,
                active=current['id'] if current else None,
                definitive_agreement=accepted[-1] if accepted else None,
                closing=current['state'] if current else 'SIN_ACUERDO',
                attribution='PROVIDED' if speakers is not None else 'ESTIMATED_ROLE',
                classification_authority=False,training_allowed=False)
