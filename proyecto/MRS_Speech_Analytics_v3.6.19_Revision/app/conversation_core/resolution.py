"""Chronological management outcome, without spreadsheet labels or grading."""


def resolve(facts):
    people={p['id']:p['role']for p in facts['participants']}
    plans={};decisions={};area=0;message=[];reported=[];unknown=[]
    for e in facts['events']:
        if e['modality']!='ASSERTED' or e['period']!='CURRENT':continue
        if e['kind']=='TRANSFER':area+=1;continue
        if e['kind']=='PAYMENT_REPORTED':reported.append(e['id'])
        if e['kind']=='IDENTITY_CLAIM'and people[e['actor']]=='UNKNOWN_THIRD':unknown.append(e['id'])
        if e['kind']in{'MESSAGE_ACCEPT','MESSAGE_REFUSE'}and people[e['actor']]in{'FAMILY','REFERENCE'}:
            message.append(e)
        if not e['proposal']:continue
        key=(area,e['proposal'])
        if e['kind']in{'OFFER','COUNTEROFFER'}:
            plan=plans.setdefault(key,{'area':area,'id':e['proposal'],'amounts':[],
                'dates':[],'counts':[],'evidence':[],'first_position':e['position']})
            for field, dest in [('amount','amounts'),('date','dates'),('count','counts')]:
                if e[field]and e[field]not in plan[dest]:plan[dest].append(e[field])
            plan['evidence'].append(e['id'])
        if e['kind']in{'ACCEPT','REJECT'}and people[e['actor']]=='HOLDER':
            decisions.setdefault(key,[]).append(e)
    accepted=[];incomplete=[]
    for key,history in decisions.items():
        latest=history[-1];plan=plans.get(key)
        if latest['kind']!='ACCEPT':continue
        if not plan or plan['first_position']>=latest['position']:
            incomplete.append({'topic':'PAYMENT','reason':'Acceptance lacks preceding terms in the same area'});continue
        # Later terms cannot retroactively supply a previous acceptance.
        term_events=[e for e in facts['events']if e['id']in plan['evidence']and e['position']<latest['position']]
        replaced={e['replaces']for e in term_events if e['replaces']}
        term_events=[e for e in term_events if e['id']not in replaced]
        active={**plan,'amounts':list(dict.fromkeys(e['amount']for e in term_events if e['amount'])),
            'dates':list(dict.fromkeys(e['date']for e in term_events if e['date'])),
            'counts':list(dict.fromkeys(e['count']for e in term_events if e['count'])),
            'evidence':[e['id']for e in term_events]+[latest['id']],'accepted_at':latest['position']}
        if active['amounts']and active['dates']:accepted.append(active)
        else:incomplete.append({'topic':'PAYMENT','reason':'Accepted plan has incomplete explicit amount/date'})
    status='';evidence=[];active=None
    if accepted:
        active=max(accepted,key=lambda p:p['accepted_at']);status='CONVENIO';evidence=active['evidence']
    elif message:
        e=message[-1];status=('SE NIEGAN A TOMAR RECADO'if e['kind']=='MESSAGE_REFUSE'
            else 'MENSAJE CON FAMILIAR'if people[e['actor']]=='FAMILY'else'MENSAJE CON TERCERO');evidence=[e['id']]
    elif unknown:status='NO CONOCEN A DEUDOR';evidence=unknown
    elif decisions:
        latest=max((h[-1]for h in decisions.values()),key=lambda e:e['position'])
        status='NEGATIVA DE PAGO'if latest['kind']=='REJECT'else'NO DEFINE FECHA DE PAGO';evidence=[latest['id']]
    elif plans or reported:status='NO DEFINE FECHA DE PAGO';evidence=reported
    return {'status':status,'active_plan':active,'evidence':evidence,
        'uncertainties':[*facts['uncertainties'],*incomplete],
        'method_uncertainty_does_not_revoke_acceptance':True,
        'source':'CONVERSATION_BEFORE_EXCEL','quality':None,'compliance':None}


def compare_label(outcome,label):
    """Output-only comparison; never feeds back into resolution."""
    from app.services.relation_service import RelationService
    def key(value):
        v=RelationService._status_key(value)
        if v in {RelationService._status_key('RECADO REF1'),RelationService._status_key('RECADO REF2')}:
            return RelationService._status_key('MENSAJE CON FAMILIAR')
        return v
    return {'detected':outcome['status'],'provided':str(label or''),
        'matches':None if not label or not outcome['status']else key(outcome['status'])==key(label)}
