"""Auditable search over model hypotheses. No approval authority."""
from .contract import require


def evidence_index(trace,text):
    index={}
    for event in trace['events']:
        if not event['coherent'] or event.get('disputed'):
            continue
        action=event['fields']['accion']
        if action=='OTRO':
            continue
        ref=event['evidence']
        require(text[ref['start']:ref['end']]==ref['quote'],'Se perdió la cita')
        state=trace['memory']['events'][event['index']]
        entry=dict(index=event['index'],actor=event['fields']['actor'],state=state['state'],
                   start=ref['start'],end=ref['end'],links=state['links'])
        index.setdefault(action,[]).append(entry)
    return dict(authority=False,origin='MODEL_HYPOTHESIS',by_action=index)
