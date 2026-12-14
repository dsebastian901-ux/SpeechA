"""Role/voice interaction tests; not speaker-model accuracy."""
from app.conversation_core.contract import Source,ground
from app.conversation_core.acoustics import acoustic_intervals
from app.conversation_core.compliance import evidence_view
from app.conversation_core.roles import assess_roles
from test_r75_conversation_core import response,event


def test_split_cluster_does_not_erase_context_or_claim_confirmed_voice_identity():
    text='Soy la asesora. Soy la titular. La llamaré mañana.'
    raw=response(text);raw['events']=[event('C','CLOSE','La llamaré mañana.','A',proposal='')]
    source=Source.from_transcript(text,[{'text':text,'start':0,'end':5}],5)
    facts=ground(raw,source)
    acoustic={'timeline':acoustic_intervals([{'start':0,'end':2,'speaker':0},{'start':2,'end':5,'speaker':1}],5)}
    view,conflicts=evidence_view(source,facts,acoustic)
    assert 'Gestor: La llamaré mañana.'in view and not conflicts
    result=assess_roles(facts,acoustic)['claims'][0]
    assert result['contextual_role']=='AGENT'and result['state']=='CONTEXT_ONLY'
    assert not result['acoustic_role_identity_confirmed']


def test_conflicting_text_actors_are_not_resolved_by_a_single_voice_cluster():
    text='Soy la asesora. Soy la titular. Muy bien.';raw=response(text)
    raw['events']=[event('A1','CLOSE','Muy bien.','A',proposal=''),event('H1','CLOSE','Muy bien.','H',proposal='')]
    source=Source.from_transcript(text);facts=ground(raw,source)
    view,conflicts=evidence_view(source,facts)
    assert conflicts and 'Gestor: Muy bien.'not in view and 'Titular: Muy bien.'not in view


def test_reference_comparison_is_optional_and_does_not_replace_new_core(monkeypatch):
    from app.conversation_core.compliance import MRSCompliance
    from app.conversation_core.resolution import resolve
    from app.models.transcriptions import TranscriptionModel
    from app.services.analytics_service import AnalyticsService
    text='Soy la asesora. Soy la titular. Le vamos a quitar su casa.'
    raw=response(text);raw['events']=[event('T','THREAT','Le vamos a quitar su casa.','A',proposal='')]
    source=Source.from_transcript(text);facts=ground(raw,source)
    transcription=TranscriptionModel('synthetic.wav','',text,duration_seconds=90)
    original=AnalyticsService.analyze_transcription;inputs=[]
    def track(t,*args,**kwargs):
        inputs.append(t.text)
        return original(t,*args,**kwargs)
    monkeypatch.setattr(AnalyticsService,'analyze_transcription',track)
    context={'mora':'1PV','estatus_grabacion':'CONVENIO'}
    normal=MRSCompliance().evaluate_shadow(source,facts,resolve(facts),transcription,context)
    assert len(inputs)==1 and inputs[0]!=text and normal['reference_result']is None
    comparison=MRSCompliance(compare_baseline=True).evaluate_shadow(source,facts,resolve(facts),transcription,context)
    assert len(inputs)==3 and inputs[1]==text and inputs[2]==inputs[0]
    assert comparison['reference_result']['source']=='EXPLICIT_REFERENCE_COMPARISON'
    assert comparison['candidate_result']==normal['candidate_result']
    assert normal['candidate_result']['classification']=='FALLA_GRAVE'
    assert not normal['operational_promotion_allowed']
