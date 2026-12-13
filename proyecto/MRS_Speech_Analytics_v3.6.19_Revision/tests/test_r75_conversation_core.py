"""Contract/chronology/security fixtures. These are NOT language-model accuracy."""
from copy import deepcopy
import json
from pathlib import Path
import pytest
pytest.importorskip('jsonschema',reason='Install explicit requirements-conversation-core.txt for the experimental core')
from app.conversation_core.contract import Source,ground,parse_response,SCHEMA
from app.conversation_core.resolution import resolve
from app.conversation_core.acoustics import acoustic_intervals,voice_for_interval
from app.conversation_core.compliance import evidence_view,MRSCompliance
from app.conversation_core.service import ConversationCore
from app.models.transcriptions import TranscriptionModel


def response(text):
    return {'participants':[
        {'id':'A','role':'AGENT','evidence':[{'span':'S0','quote':'Soy la asesora.'}]},
        {'id':'H','role':'HOLDER','evidence':[{'span':'S0','quote':'Soy la titular.'}]}],
        'events':[],'uncertainties':[]}


def event(identifier,kind,quote,actor='H',**values):
    return dict({'id':identifier,'kind':kind,'actor':actor,'target':'',
        'proposal':'P1','modality':'ASSERTED','period':'CURRENT','amount':'',
        'date':'','count':'','replaces':'','anchor':0,'evidence':[{'span':'S0','quote':quote}]},**values)


def fixture():
    text='Soy la asesora. Soy la titular. Le ofrezco 800 el viernes. No puedo. Mejor sí acepto ese plan. ¿Se puede transferir?'
    raw=response(text);raw['events']=[event('O','OFFER','Le ofrezco 800 el viernes.','A',amount='800',date='viernes'),
        event('R','REJECT','No puedo.'),event('Y','ACCEPT','Mejor sí acepto ese plan.'),
        event('M','PAYMENT_METHOD','¿Se puede transferir?',modality='QUESTION')]
    return text,raw


def test_later_firm_acceptance_replaces_initial_refusal_but_not_method_uncertainty():
    text,raw=fixture();raw['uncertainties']=[{'topic':'METHOD','reason':'Instrumento no aclarado'}]
    out=resolve(ground(raw,Source.from_transcript(text)))
    assert out['status']=='CONVENIO'and out['active_plan']['amounts']==['800']
    assert out['uncertainties']==raw['uncertainties']and out['quality']is None


def test_distributed_installment_terms_are_recovered_without_calculated_amounts():
    text='Soy la asesora. Soy la titular. Serían 700 cada pago. Son dos pagos. El primero el martes. El segundo el viernes. Sí acepto ambos.'
    raw=response(text);raw['events']=[event('A1','OFFER','Serían 700 cada pago.','A',amount='700'),
        event('N','OFFER','Son dos pagos.','A',count='dos'),event('D1','OFFER','El primero el martes.','A',date='martes'),
        event('D2','OFFER','El segundo el viernes.','A',date='viernes'),event('C','ACCEPT','Sí acepto ambos.')]
    plan=resolve(ground(raw,Source.from_transcript(text)))['active_plan']
    assert plan['amounts']==['700']and plan['counts']==['dos']and plan['dates']==['martes','viernes']
    assert '1400'not in json.dumps(plan)


def test_updated_terms_supersede_only_the_explicit_prior_offer():
    text='Soy la asesora. Soy la titular. Serían 400 hoy. Corrijo: serían 500 hoy. Acepto esa corrección.'
    raw=response(text);raw['events']=[event('O1','OFFER','Serían 400 hoy.','A',amount='400',date='hoy'),
        event('O2','COUNTEROFFER','Corrijo: serían 500 hoy.','A',amount='500',date='hoy',replaces='O1'),
        event('Y','ACCEPT','Acepto esa corrección.')]
    assert resolve(ground(raw,Source.from_transcript(text)))['active_plan']['amounts']==['500']


def test_earlier_context_quote_does_not_move_or_misattribute_later_acceptance():
    text,raw=fixture();raw['events'][2]['evidence'].insert(0,{'span':'S0','quote':'Le ofrezco 800 el viernes.'})
    raw['events'][2]['anchor']=1
    source=Source.from_transcript(text);facts=ground(raw,source)
    acceptance=next(e for e in facts['events']if e['id']=='Y')
    assert acceptance['position']==text.index('Mejor sí')
    view,_=evidence_view(source,facts)
    assert 'Titular: Le ofrezco'not in view
    assert resolve(facts)['status']=='CONVENIO'


@pytest.mark.parametrize('mode', ['REPORTED','QUESTION','CONDITIONAL','NEGATED'])
def test_non_asserted_acceptance_is_not_a_firm_commitment(mode):
    text,raw=fixture();raw['events'][2]['modality']=mode
    assert resolve(ground(raw,Source.from_transcript(text)))['status']!='CONVENIO'


def test_transfer_cannot_borrow_proposal_terms_from_previous_area():
    text,raw=fixture();text=text.replace('No puedo.','Le transfiero a otra área. No puedo.')
    raw['events'].append(event('T','TRANSFER','Le transfiero a otra área.','A',proposal=''))
    assert resolve(ground(raw,Source.from_transcript(text)))['active_plan']is None


def test_later_terms_cannot_retroactively_complete_earlier_acceptance():
    text='Soy la asesora. Soy la titular. Acepto. Le propongo 500 mañana.'
    raw=response(text);raw['events']=[event('Y','ACCEPT','Acepto.'),event('O','OFFER','Le propongo 500 mañana.','A',amount='500',date='mañana')]
    assert resolve(ground(raw,Source.from_transcript(text)))['active_plan']is None


@pytest.mark.parametrize('alter', ['quote','amount','partial_number','duplicate','authority','role','replacement'])
def test_unbound_financial_or_authority_claims_cannot_reach_consumers(alter):
    text,raw=fixture()
    if alter=='quote':raw['events'][2]['evidence'][0]['quote']='Acepto pagar 900.'
    elif alter=='amount':raw['events'][0]['amount']='900'
    elif alter=='partial_number':raw['events'][0]['amount']='80'
    elif alter=='duplicate':raw['events'][1]['id']='O'
    elif alter=='authority':raw['approved']=True
    elif alter=='role':raw['participants'][1]['role']='ADMIN'
    else:raw['events'][0]['replaces']='Y'
    with pytest.raises(Exception):ground(raw,Source.from_transcript(text))


def test_grouped_numeric_literal_cannot_supply_its_tail():
    text,raw=fixture();text=text.replace('800','1,800');raw['events'][0]['evidence'][0]['quote']='Le ofrezco 1,800 el viernes.'
    with pytest.raises(ValueError,match='Financial'):ground(raw,Source.from_transcript(text))


def test_duplicate_json_keys_and_nonfinite_numbers_are_rejected():
    with pytest.raises(ValueError):parse_response('{"events": [], "events": []}')
    with pytest.raises(ValueError):parse_response('{"score": NaN}')


def test_asr_containers_are_not_fabricated_word_timing_and_full_text_survives():
    text='Inicio. Falta espacio. Final.'
    source=Source.from_transcript(text,[{'text':'Inicio.','start':0,'end':1},{'text':'Final.','start':4,'end':5}],5)
    assert ''.join(s['text']for s in source.payload())==text
    assert source.spans[1]['start']is None


def test_word_alignment_can_bind_exact_quote_without_claiming_human_timing():
    text='Soy la titular.';source=Source.from_transcript(text,[{'text':text,'start':0,'end':5,
        'words':[{'word':'Soy','start':1,'end':2},{'word':' la','start':2,'end':3},{'word':' titular.','start':3,'end':4}]}],5)
    raw={'participants':[{'id':'P','role':'HOLDER','evidence':[{'span':'S0','quote':'la titular.'}]}],'events':[],'uncertainties':[]}
    p=ground(raw,source)['participants'][0]
    assert p['evidence'][0]['start']==2 and p['evidence'][0]['end']==4
    assert p['evidence'][0]['timing']=='ASR_WORDS_NOT_HUMAN_ALIGNMENT'and not p['acoustic_identity_confirmed']


def test_overlap_and_silence_do_not_assign_a_speaker():
    timeline=acoustic_intervals([{'start':0,'end':2,'speaker':'0'},{'start':1,'end':3,'speaker':'1'}],5)
    assert [s['kind']for s in timeline]==['SPEECH','OVERLAP','SPEECH','SILENCE']
    assert voice_for_interval((1,2),timeline)is None and voice_for_interval((3,5),timeline)is None
    assert voice_for_interval((0,1),timeline)=='0'


class FixtureBackend:
    identity='EXPLICIT_SYNTHETIC_FIXTURE_NOT_NEURAL'
    def __init__(self,raw):self.raw=raw;self.calls=0
    def interpret(self,source,**kw):
        self.calls+=1
        return deepcopy(self.raw),{'model_id':self.identity,'local_only':True}


def test_same_source_reuses_one_inference_and_rebinds_cached_facts(tmp_path):
    text,raw=fixture();backend=FixtureBackend(raw);core=ConversationCore(backend,cache_dir=tmp_path)
    t=TranscriptionModel('synthetic.wav','synthetic.wav',text)
    a=core.analyze(t);b=core.analyze(t)
    assert backend.calls==1 and a['facts']==b['facts']
    assert not b['semantic_runtime']['inference_executed']and not b['operational_promotion_allowed']
    file=next(tmp_path.glob('*.r75.json'));saved=json.loads(file.read_text());saved['raw']['events'][0]['amount']='999';file.write_text(json.dumps(saved))
    with pytest.raises(ValueError,match='Corrupt'):core.analyze(t)
    assert backend.calls==1


def test_dataset_variants_cannot_leak_across_partitions():
    from app.conversation_core.datasets import split_groups
    a=' '.join('palabra'+str(n)for n in range(100));b=a.replace('palabra25','cambio')
    rows=split_groups([{'text':a,'call_id':'same'},{'text':b,'call_id':'same'},
        {'text':'Otra lectura completamente distinta','call_id':'same'},{'text':a}])
    assert len({r['partition']for r in rows})==len({r['group_sha256']for r in rows})==1


def test_semantic_view_changes_actual_rule_input_but_preserves_original_and_policy():
    text='Soy la asesora. Soy la titular. Le vamos a quitar su casa.'
    raw=response(text);raw['events']=[event('T','THREAT','Le vamos a quitar su casa.','A',proposal='')]
    source=Source.from_transcript(text);facts=ground(raw,source);view,conflicts=evidence_view(source,facts)
    assert 'Gestor: Le vamos a quitar su casa.'in view and not conflicts
    t=TranscriptionModel('synthetic.wav','',text,duration_seconds=90)
    result=MRSCompliance().evaluate_shadow(source,facts,resolve(facts),t,{'mora':'1PV','estatus_grabacion':'CONVENIO'})
    assert result['candidate_result']['classification']=='FALLA_GRAVE'
    assert result['candidate_result']['score']<80 and not result['operational_promotion_allowed']
    assert t.text==text and result['excel_comparison']['detected']!='CONVENIO'


def test_typed_accepted_date_enters_real_mrs_grave_policy_without_new_penalty_weights():
    from app.conversation_core.financial_policy import evaluate_plan
    from app.services.mora_payment_policy import payment_policy
    from app.services.quality_decision import evaluate_quality
    from app.services.grave_date_policy import grave_date_folder
    from datetime import date
    text='Soy la asesora. Soy la titular. Serían 800 el 20 de diciembre. Delo por hecho.'
    raw=response(text);raw['events']=[event('O','OFFER','Serían 800 el 20 de diciembre.','A',amount='800',date='20 de diciembre'),event('Y','ACCEPT','Delo por hecho.')]
    facts=ground(raw,Source.from_transcript(text));outcome=resolve(facts)
    m={'negotiation_validation':{'mora_payment_policy':payment_policy('1PV',date(2026,12,13),date(2026,12,18)),
        'due_date':'2026-12-18','saldo_total_esperado':2000}}
    result=evaluate_plan(outcome,m,{'fecha':'2026-12-13'})
    assert result['critical']['code']=='AGREEMENT_AFTER_DUE_DATE'and result['new_penalty_points_added']==0
    m.update(quality_contact_type='TITULAR',negotiation_validation=result['negotiation_input'])
    decision=evaluate_quality(m,100,duration_seconds=90)
    assert outcome['status']=='CONVENIO'and decision['clasificacion']=='FALLA_GRAVE'
    assert grave_date_folder(decision)=='NEGOCIACION_INVALIDA'


def test_llama_json_grammar_compiles_on_real_local_runtime_without_weights():
    pytest.importorskip('llama_cpp',reason='Optional local llama.cpp runtime')
    from llama_cpp import LlamaGrammar
    assert LlamaGrammar.from_json_schema(json.dumps(SCHEMA),verbose=False)is not None


def test_tokenizer_only_gguf_cannot_be_selected_as_language_model(tmp_path):
    import struct
    from app.conversation_core.local_language import LocalSpec,sha256
    model=tmp_path/'vocabulary.gguf';model.write_bytes(b'GGUF'+struct.pack('<IQQ',3,0,0))
    license=tmp_path/'LICENSE';license.write_text('MIT')
    spec=LocalSpec(model,sha256(model),license,sha256(license),'MIT','fixture')
    with pytest.raises(ValueError,match='no inference weights'):spec.verify()


def test_nonlocal_audio_is_rejected_before_model_or_decoder_load(tmp_path):
    from app.conversation_core.acoustics import WhisperRecognizer
    recognizer=WhisperRecognizer(tmp_path/'missing')
    with pytest.raises(FileNotFoundError,match='local audio'):recognizer.transcribe('https://example.org/audio.wav')
    assert recognizer.loads==0 and recognizer._model is None
