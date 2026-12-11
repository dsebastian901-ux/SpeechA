"""Términos propios corroborados por lecturas vinculadas al mismo audio.

No atribuye voces por repetir texto, ni convierte una propuesta y un «sí»
aislado en aceptación. Reutiliza las respuestas actuales de importe y fecha.
"""
from datetime import date
import re


from app.services.conversation_facts import shared_evidence


@shared_evidence
def extract_payment_plans(text,segments=(),relation=None):
    from app.services.payment_lifecycle import financial_response_events
    from app.services.conversation_evidence import payment_commitment,normalize
    from app.services.contact_dialogue_resolution import declared_intermediary
    from app.services.contextual_identity_evidence import nonholder_counter_evidence,proxy_account_evidence
    from app.services.analytics_service import AnalyticsService as A
    if (declared_intermediary(text,segments)['confirmed'] or nonholder_counter_evidence(text,segments)
            or proxy_account_evidence(text,segments)):
        return []
    call=A._parse_context_date((relation or{}).get('fecha'))
    from app.services.negotiation_resolution import resolve_negotiation
    active=resolve_negotiation(text,segments,call)
    schedule=active['schedule']
    if schedule['confirmed']:
        return [{'value':{'amount':schedule['total'],'date':schedule['dates'][-1]['date'],
                          'amounts':schedule['amounts'],'dates':[{'installment':d['installment'],'date':d['date']}for d in schedule['dates']]},'text':schedule['evidence']}]
    commitment=active['commitment']
    if not commitment.get('accepted')or commitment.get('declined')or commitment.get('conditional'):return []
    call=A._parse_context_date((relation or{}).get('fecha'))
    if call is None:return []
    plans=[]
    for event in ([active['single_terms']] if active['single_terms'] else []):
        method=event.get('method')
        if method not in {'RESPUESTA_ACTUAL_DE_IMPORTE_Y_FECHA',
                          'ACEPTACION_DE_RECAPITULACION_FINANCIERA_INMEDIATA'}:continue
        if method=='ACEPTACION_DE_RECAPITULACION_FINANCIERA_INMEDIATA':
            # Importe inequívoco ligado por resolve_negotiation a la respuesta.
            # No convertir una parcialidad en el acuerdo completo.
            from app.services.payment_intent_frames import DATE
            offer=normalize(event.get('offer',''))
            if not DATE.search(offer) or re.search(
                r'\b(?:primer[oa]?|segund[oa]|tercer[oa]?|ultimo) (?:pago|abono|parcialidad)\b|\b(?:parcialidades|exhibiciones|varios pagos|dos pagos|tres pagos)\b',offer):
                continue
        if event.get('position')!=commitment.get('position'):continue
        detail=A._extract_payment_promise_date_details(event['date_evidence'],call.isoformat())
        day=detail.get('date')
        if day is None or day<call:continue
        if (day-call).days>90 and not re.search(r'\b20\d{2}\b',normalize(event['date_evidence'])):continue
        plans.append({'value':{'amount':event['amount'],'date':day.isoformat()},'text':event['evidence']})
    return plans


def confirmed_payment_plan(context,*,contact_type,commitment,completed_payment=False):
    from app.services.context_evidence_policy import confirmed_fact
    if (contact_type!='TITULAR' or context.get('model')!='Faster-Whisper:medium'
            or completed_payment):
        return None
    fact=confirmed_fact(context,'PAYMENT_PLAN')
    if not fact:
        fact = composed_payment_plan(context, commitment)
    if not fact:return None
    from app.services.negotiation_chronology import payment_method_only
    if (commitment.get('declined')or commitment.get('conditional')) and not payment_method_only(commitment.get('evidence','')):
        # A positive decode of the same refused exchange is a contradiction.
        # Only a located later exchange may supersede that source decision.
        declined_end=context.get('source_decision_end')
        starts=[e.get('reading_start')for e in fact.get('matching_evidence',[])]
        if declined_end is None or not starts or any(t is None or t<declined_end for t in starts):return None
    evidence=fact['matching_evidence'];values=[e['value']for e in evidence]
    if not values:return None
    value=values[0]
    if not isinstance(value,dict)or any(v!=value for v in values):return None
    # La huella, archivo, cuenta y calidad ya los verifica validate(); dos
    # lecturas deben confirmar el mismo plan y conservar la procedencia.
    if len({e.get('listening_index')for e in evidence})<2:return None
    return {'amount':value['amount'],'date':date.fromisoformat(value['date']),
            'amounts':value.get('amounts',[]),'dates':value.get('dates',[]),
            'evidence':evidence[0]['text'],'readings':evidence,'source':'LOCAL_AUDIO_CONTEXT',
            'human_verified':False,'speaker_assignment':'CONTEXTUAL_NO_ACOUSTIC_DIARIZATION',
            'method':fact.get('method','PLAN_CORROBORADO_EN_VENTANA')}


def composed_payment_plan(context, commitment=None):
    """Join independently corroborated answers from one bounded validation.

    No amount, date or acceptance is filled from the account spreadsheet.
    Ordinary policy/identity/security evaluation still runs afterwards.
    """
    from app.services.context_evidence_policy import confirmed_fact
    groups=context.get('fact_validations') or []
    fields=[e for g in groups for r in g.get('rules',[]) for e in r.get('matching_evidence',[])
            if e.get('source_object') and r['state']=='CONFIRMADO']
    if not fields:
        return None
    latest=max(fields,key=lambda e:e.get('source_object_end',-1))
    from app.services.payment_lifecycle import AMOUNT, DATE
    decision = commitment or {}
    if decision.get('position', -1) > latest.get('source_object_end', -1) and (AMOUNT.search(decision.get('evidence','')) or DATE.search(decision.get('evidence',''))):
        return None
    identifier=latest['source_object'];scoped=[]
    start=min(e.get('reading_start',0)for e in fields if e['source_object']==identifier)
    for group in groups:
        if group.get('window_end',float('inf'))<start:
            continue
        rules=[]
        for rule in group.get('rules',[]):
            matches=[e for e in rule.get('matching_evidence',[])if e.get('source_object')==identifier]
            contradictions=[e for e in rule.get('contradictory_evidence',[])if e.get('source_object')==identifier]
            if matches or contradictions:
                rules.append(dict(rule,matching_evidence=matches,contradictory_evidence=contradictions))
        scoped.append(dict(group,rules=rules))
    candidate=dict(context,fact_validations=scoped)
    amount=confirmed_fact(candidate,'AMOUNT');day=confirmed_fact(candidate,'PAYMENT_DATE')
    if not amount or not day:
        return None
    values=[amount['matching_evidence'][0]['value'],day['matching_evidence'][0]['value']]
    if not isinstance(values[0],(float,int)) or not isinstance(values[1],str):
        return None
    evidence=amount['matching_evidence']+day['matching_evidence']
    value={'amount':values[0],'date':values[1]}
    return {'rule':'PAYMENT_PLAN','state':'CONFIRMADO','matching_evidence':[
        dict(e,value=value,source_field_value=e['value'],source_field_rule=e['rule'],
             text=' | '.join(x['text']for x in evidence)) for e in evidence],
        'method':'CAMPOS_CORROBORADOS_DEL_MISMO_INTERCAMBIO'}
