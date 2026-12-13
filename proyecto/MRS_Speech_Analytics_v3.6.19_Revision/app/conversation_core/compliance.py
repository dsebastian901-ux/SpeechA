"""Experimental evidence view consumed by the unchanged MRS rule engine.

No production promotion or automatic copies: a grounded language-model claim
still needs operational acceptance. Original ASR and all adverse text survive.
"""
from dataclasses import replace
from copy import deepcopy
from .resolution import compare_label
from .acoustics import contextual_voice_links, voice_for_interval

ROLE_LABEL={'AGENT':'Gestor','HOLDER':'Titular','FAMILY':'Tercero',
    'REFERENCE':'Tercero','UNKNOWN_THIRD':'Tercero'}


def evidence_view(source,facts,acoustic=None):
    assertions=[]
    acoustic=acoustic or{}
    disputed={r['voice']for r in contextual_voice_links(facts,acoustic)if r['conflict']}
    def usable(e):
        if not acoustic.get('timeline')or e['start']is None:return True
        voice=voice_for_interval((e['start'],e['end']),acoustic.get('timeline',[]))
        return voice is not None and voice not in disputed
    for e in facts['events']:
        if e['speaker_role']in ROLE_LABEL:
            s=e['evidence'][e['anchor']]
            if usable(s):assertions.append((s['lo'],s['hi'],e['speaker_role']))
    edges=sorted({0,len(source.text)}|{v for a,b,r in assertions for v in (a,b)})
    parts=[];plain=[];conflicts=[]
    for a,b in zip(edges,edges[1:]):
        roles={r for lo,hi,r in assertions if lo<=a and hi>=b}
        piece=source.text[a:b];plain.append(piece)
        if len(roles)==1:
            parts.append('\n'+ROLE_LABEL[next(iter(roles))]+': '+piece+'\n')
        else:
            parts.append(piece)
            if len(roles)>1:conflicts.append({'lo':a,'hi':b,'roles':sorted(roles)})
    assert ''.join(plain)==source.text
    return ''.join(parts),conflicts


class MRSCompliance:
    def evaluate_shadow(self,source,facts,outcome,transcription,context=None,*,acoustic=None):
        from app.services.analytics_service import AnalyticsService
        if facts['source_sha256']!=source.identity():raise ValueError('Semantic facts belong to a different transcript')
        original=deepcopy(context or{});provided=original.get('estatus_grabacion','')
        # Detection first. Excel status is an OUTPUT comparison only.
        operational={k:v for k,v in original.items()if k!='estatus_grabacion'}
        view,conflicts=evidence_view(source,facts,acoustic)
        baseline=AnalyticsService.analyze_transcription(transcription,deepcopy(original))
        candidate=AnalyticsService.analyze_transcription(replace(transcription,
            text=view,segments=[],metadata={}),operational)
        decision=candidate.metadata.get('shared_classification')or{}
        from .financial_policy import evaluate_plan
        typed_policy=evaluate_plan(outcome,candidate.metadata,operational)
        if typed_policy.get('critical'):
            combined=deepcopy(candidate.metadata)
            combined['negotiation_validation']=typed_policy['negotiation_input']
            combined['quality_contact_type']='TITULAR'
            decision=AnalyticsService.shared_quality_decision(combined,candidate.compliance_score,
                duration_seconds=transcription.duration_seconds)
        if str(decision.get('clasificacion','')).startswith('APROBADO')and candidate.compliance_score<80:
            raise AssertionError('MRS score floor violated')
        return {'experimental':True,'operational_promotion_allowed':False,
            'production_result':{'classification':baseline.metadata['shared_classification']['clasificacion'],
                'score':baseline.compliance_score,'source':'UNCHANGED_R74_RULE_ENGINE'},
            'candidate_result':{'classification':decision.get('clasificacion'),
                'score':candidate.compliance_score,'decision':decision,
                'penalties':candidate.metadata.get('penalties',[]),
                'detected_status':(candidate.metadata.get('status_validation')or{}).get('detected_status'),
                'source':'MRS_RULES_CONSUMING_EXPERIMENTAL_SEMANTIC_FACTS'},
            'typed_plan_policy':typed_policy,
            'role_conflicts':conflicts,'excel_comparison':compare_label(outcome,provided),
            'original_transcript_unchanged':source.text==transcription.text,
            'semantic_fact_consumption':'SOURCE_ANCHORED_ACTOR_UTTERANCES_AND_TYPED_SINGLE_PLAN_DATE_POLICY_NOT_HUMAN_CONFIRMATION'}
