"""Narrow source-bound specialist input to the existing normative rubric.

No transcript replacement, label authority, new points or model changes.
Only a single accepted current plan is supported; multipart stays with the
existing schedule validators. Rejection/conditions/source conflicts veto input.
"""
from copy import deepcopy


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
        if len(plan.get('amounts',[]))!=1 or len(plan.get('dates',[]))!=1:
            return None
        for slot in plan['amounts']+plan['dates']:
            if (slot['event'] not in resolution['evidence'] or type(slot['start']) is not int
                    or type(slot['end']) is not int or not 0<=slot['start']<slot['end']<=len(text)
                    or text[slot['start']:slot['end']]!=slot['quote']):return None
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
        return {'evidence':excerpt,'position':accepted[-1]['evidence']['start'],
            'amount_literal':plan['amounts'][0]['quote'],'date_literal':plan['dates'][0]['quote'],
            'source_sha256':trace['source'],'evidence_indices':resolution['evidence'],
            'evidence_records':deepcopy(support),'source':'CURRENT_SOURCE_BOUND_SPECIALIST'}
    except (KeyError,IndexError,TypeError,ValueError):
        return None
