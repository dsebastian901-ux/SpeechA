"""Combine context and voice observations without making clustering a veto."""
from .acoustics import contextual_voice_links,voice_for_interval


def assess_roles(facts,acoustic=None):
    acoustic=acoustic or{}
    links=contextual_voice_links(facts,acoustic)
    disputed={r['voice']for r in links if r['conflict']}
    result=[]
    for e in facts['events']:
        anchor=e['evidence'][e['anchor']]
        voice=voice_for_interval((anchor['start'],anchor['end']),acoustic.get('timeline',[]))
        state=('CONTEXT_ONLY'if voice is None else'CONFLICTING_VOICE_CLUSTER'
            if voice in disputed else'CONTEXT_WITH_VOICE_CLUSTER')
        result.append({'event':e['id'],'participant':e['actor'],'contextual_role':e['speaker_role'],
            'source_anchor':anchor,'voice_cluster':voice,'state':state,
            'context_claim_available':e['speaker_role']!='UNIDENTIFIED',
            'acoustic_role_identity_confirmed':False,
            'cluster_conflict_is_not_proof_of_wrong_context':True})
    return {'claims':result,'voice_links':links,'role_source':'GROUNDED_SEMANTIC_CONTEXT',
        'clustering_is_not_role_identity':True,'human_verified':False}
