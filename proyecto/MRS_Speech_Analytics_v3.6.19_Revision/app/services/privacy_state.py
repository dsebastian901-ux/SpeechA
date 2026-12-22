"""Reconcile learned privacy alerts against independently attributed source facts.

No alert is cleared by score, a negative classifier or call-wide role alone.
Unknown/contradictory source spans and existing material doubts stay visible.
"""
from copy import deepcopy
import hashlib
from app.services.conversation_evidence import normalize


def state(privacy, contact=None):
    if privacy.get('confirmed_disclosure'):return 'CONFIRMED_DISCLOSURE'
    if privacy.get('review_required'):return 'INSUFFICIENT_EVIDENCE'
    if (contact or {}).get('confirmed') and not privacy.get('third_party_confirmed'):
        return 'NOT_APPLICABLE_TO_VERIFIED_HOLDER'
    if privacy.get('third_party_confirmed'):return 'NO_DISCLOSURE_IN_EXAMINED_SOURCE'
    return 'INSUFFICIENT_EVIDENCE'


def reconcile(metadata, trace, text):
    original=metadata.get('privacy_validation') or {}
    privacy=deepcopy(original)
    flags=(trace.get('privacy') or {}).get('possible_disclosures') or []
    events=trace.get('privacy_events',trace.get('events') or [])
    rejected=[];pending=[];corroborated=[]
    for flag in flags:
        i=flag.get('event');matches=[]
        if trace.get('source')==hashlib.sha256(text.encode()).hexdigest() and type(i) is int and 0<=i<len(events):
            event=events[i];ev=event.get('evidence') or {};lo,hi=ev.get('start'),ev.get('end')
            quote=ev.get('quote') or ''
            if (type(lo) is int and type(hi) is int and 0<=lo<hi<=len(text)
                    and text[lo:hi]==quote and text.count(quote)==1):
                # The same utterance must have an explicit independent actor;
                # a call-wide role or silence from PEN003 is not exculpatory.
                for row in original.get('evidence') or []:
                    q=normalize(row.get('text') or '')
                    role=row.get('speaker_role')
                    if (q and normalize(quote)==q and not row.get('review_required')
                            and not row.get('confirmed') and role in {'TITULAR','TERCERO'}
                            and not row.get('role_conflict')):matches.append(row)
        if matches:
            corroborated.append({'event':i,'resolution':'INFORMATION_PROVIDED_BY_RECIPIENT',
                'source_evidence':deepcopy(matches),'alert':deepcopy(flag)})
        else:
            pending.append(deepcopy(flag))
            if not matches:rejected.append({'event':i,'reason':'NO_INDEPENDENT_ATTRIBUTED_SOURCE_EXCULPATION'})
    if pending:
        privacy['review_required']=not bool(privacy.get('confirmed_disclosure'))
        privacy['learned_alerts']=pending
        if not privacy.get('confirmed_disclosure'):
            privacy['reason']='Información protegida detectada por el especialista; emisor o receptor pendientes de corroborar.'
    privacy['state']=state(privacy,metadata.get('contact_validation'))
    if privacy['state']=='INSUFFICIENT_EVIDENCE' and flags:
        privacy['reason']='Evidencia de privacidad insuficiente; no acredita ausencia ni divulgación confirmada.'
    privacy['learned_alert_reconciliation']={'resolved':corroborated,'pending':pending,
        'unresolved_reasons':rejected,'original_review_preserved':bool(original.get('review_required')),
        'source_sha256':trace.get('source'),'pen003_modified':False}
    return privacy,pending
