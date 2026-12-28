"""Narrow source-bound specialist input to the existing normative rubric.

No transcript replacement, label authority, new points or model changes.
A single accepted current plan and an accepted multi-part plan (2-3
installments, the range the existing schedule validators support) are
consumed as facts; the existing MRS validators still decide amount, date,
window, receipt and payment-place obligations. A restructure is never
authorized by this module: it only forwards the evidenced installments.
Rejection/conditions/source conflicts veto input.
"""
from copy import deepcopy

# Existing installment validators (installment_plan, accepted_calendar,
# two_installment_window) only validate calendars of 2-3 payments. A plan
# with more parts stays pending review instead of being partially promoted.
MAX_INSTALLMENTS = 3


def accepted_plan(observation, text, segments, contact, active):
    if not isinstance(observation, dict):
        return None
    trace=observation.get('trace') or {}
    resolution=trace.get('resolution') or {}
    if (resolution.get('intent')!='FIRME' or resolution.get('role')!='TITULAR'
            or resolution.get('conflict') or resolution.get('firm_blockers')
            or not contact.get('confirmed') or active.get('kind') in {'SINGLE','SCHEDULE','DECLINED','CONDITIONAL'}):
        return None
    try:
        from app.services.learned_quality import bound_evidence,learned_metadata
        support=bound_evidence(trace,resolution,text,segments)
        memory=trace['memory'];plan=memory['plans'][memory['active']]
        amounts=plan.get('amounts') or []
        dates=plan.get('dates') or []
        # Every installment needs its own evidenced amount AND date, paired
        # in source order. An unpaired or duplicated slot is not a plan the
        # normative validators can check, so it stays pending review.
        if not amounts or len(amounts)!=len(dates) or len(amounts)>MAX_INSTALLMENTS:
            return None
        seen=set()
        for slot in amounts+dates:
            if (slot['event'] not in resolution['evidence'] or type(slot['start']) is not int
                    or type(slot['end']) is not int or not 0<=slot['start']<slot['end']<=len(text)
                    or text[slot['start']:slot['end']]!=slot['quote']):return None
            key=(slot['start'],slot['end'])
            if key in seen:return None
            seen.add(key)
        # Installments must be stated in chronological source order; a
        # scrambled pairing would bind amounts to the wrong dates.
        if [s['start'] for s in amounts]!=sorted(s['start'] for s in amounts):return None
        if [s['start'] for s in dates]!=sorted(s['start'] for s in dates):return None
        _,gate=learned_metadata({},resolution,plan,'CONVENIO','TITULAR','FIRME',grounded_events=trace['events'])
        if not gate['propagated'] or not support or not all(s['timestamps_available'] for s in support):return None
        events=[trace['events'][s['event']] for s in support]
        from app.conversation_core.sequential.contract import validate
        for event in events:validate(event['fields'])
        if any(e.get('quoted') or e.get('prior_match') or e.get('secondary') or e.get('channel') for e in events):return None
        accepted=[e for e in events if e.get('payment_response')=='ACCEPTANCE' and e['fields'].get('actor')=='TITULAR']
        if not accepted:return None
        # A later decision/transfer may invalidate the selected closure even if
        # the earlier offer is still present in the memory.
        last=max(e['index'] for e in accepted)
        if any(e['index']>last and e['fields'].get('accion') in {'RECHAZO','RETRACTACION','TRANSFERENCIA','TENTATIVA'} for e in trace['events']):return None
        excerpt=' '.join(e['evidence']['quote'] for e in events)
        installments=[{'installment':i+1,'amount_literal':a['quote'],'date_literal':d['quote'],
                       'amount_event':a['event'],'date_event':d['event'],
                       'amount_start':a['start'],'amount_end':a['end'],
                       'date_start':d['start'],'date_end':d['end']}
                      for i,(a,d) in enumerate(zip(amounts,dates))]
        return {'evidence':excerpt,'position':accepted[-1]['evidence']['start'],
            'amount_literal':amounts[0]['quote'],'date_literal':dates[-1]['quote'],
            'installments':installments,'installment_count':len(installments),
            'multi_part':len(installments)>1,
            'restructure_authorization_inferred':False,
            'source_sha256':trace['source'],'evidence_indices':resolution['evidence'],
            'evidence_records':deepcopy(support),'source':'CURRENT_SOURCE_BOUND_SPECIALIST'}
    except (KeyError,IndexError,TypeError,ValueError):
        return None


def build_schedule(learned_plan, parse_date, call_date_iso=None):
    """Horario multipartes para los validadores MRS existentes.

    Solo parsea los literales ya vinculados a fuente: importes positivos,
    fechas parseables, estrictamente crecientes y no anteriores a la
    llamada. Sin parseo completo devuelve None y el plan queda pendiente
    de revisión; nunca se promueve una parte ni se autoriza reestructura.
    """
    if not learned_plan or not learned_plan.get('multi_part'):
        return None
    from decimal import Decimal
    from app.services.reported_payment_amounts import money_value
    amounts, dates = [], []
    for installment in learned_plan['installments']:
        value = money_value(
            str(installment['amount_literal']).replace('$', '').strip())
        parsed = parse_date('pago el ' + installment['date_literal'])
        if not value or value <= 0 or parsed['date'] is None:
            return None
        amounts.append(float(value))
        dates.append({'installment': installment['installment'],
                      'date': parsed['date'].isoformat(),
                      'text': parsed['text'],
                      'evidence': learned_plan['evidence'],
                      'method': 'PARCIALIDADES_ESPECIALISTA_VINCULADO_FUENTE'})
    ordered = [d['date'] for d in dates]
    if ordered != sorted(set(ordered)):
        return None
    if call_date_iso and ordered[0] < call_date_iso:
        return None
    return {'confirmed': True, 'amounts': amounts,
            'total': float(sum(Decimal(str(v)) for v in amounts)),
            'dates': dates, 'evidence': learned_plan['evidence'],
            'method': 'PARCIALIDADES_ESPECIALISTA_VINCULADO_FUENTE',
            'human_verified': False,
            'restructure_authorization_inferred': False}
