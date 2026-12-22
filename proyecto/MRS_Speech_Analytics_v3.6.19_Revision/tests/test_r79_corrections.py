"""Structural regression fixtures, not the reserved 23 calls or model accuracy."""
from copy import deepcopy
from hashlib import sha256
import pytest
from app.services.privacy_state import reconcile,state
from app.services.learned_rubric_facts import accepted_plan
from test_r78_learned_quality import case


def accepted():
    c=case('FIRME');t=c['trace'];t['resolution']={**c['resolution'],'intent':'FIRME','role':'TITULAR'}
    t['memory']={'active':0,'plans':[c['plan']]}
    for i,event in enumerate(t['events']):
        event['fields'].update(intencion='NEGOCIAR',tiempo='FUTURO',condicion='PREGUNTA' if i==0 else 'NINGUNA',aceptacion='NO_APLICA' if i==0 else 'SI',negacion='NO')
    return c


def test_accepted_source_plan_is_input_not_score_or_verdict():
    c=accepted();p=accepted_plan({'trace':c['trace']},c['transcription'].text,c['transcription'].segments,{'confirmed':True},{})
    assert p and p['evidence_indices']==[0,1] and p['date_literal']
    assert 'score' not in p and 'valid' not in p


@pytest.mark.parametrize('change',['source','slice','timestamps','contact','conditional','later_refusal','later_transfer','multipart','bound','past','current_schedule'])
def test_no_plan_input_without_current_unconditional_attributed_source(change):
    c=accepted();t=c['trace'];tr=c['transcription'];contact={'confirmed':True};active={}
    if change=='source':t['source']='another'
    elif change=='slice':t['events'][0]['evidence']['quote']='not source'
    elif change=='timestamps':tr.segments=[]
    elif change=='contact':contact['confirmed']=False
    elif change=='conditional':c['plan']['conditions']=[1]
    elif change=='multipart':c['plan']['amounts']*=2
    elif change=='bound':c['plan']['dates'][0]['quote']='not date'
    elif change=='past':t['events'][1]['fields']['tiempo']='PASADO'
    elif change=='current_schedule':active['kind']='SCHEDULE'
    else:
        e=deepcopy(t['events'][-1]);e['index']=2;e['fields']['accion']='RECHAZO' if change=='later_refusal' else 'TRANSFERENCIA';t['events'].append(e)
    assert accepted_plan({'trace':t},tr.text,tr.segments,contact,active) is None


def privacy_case(role='TITULAR'):
    q='Ya pagué 500 pesos.'
    trace={'source':sha256(q.encode()).hexdigest(),'events':[{'evidence':{'start':0,'end':len(q),'quote':q}}],
           'privacy':{'possible_disclosures':[{'event':0,'state':'ATRIBUCION_PENDIENTE'}]}}
    meta={'contact_validation':{'confirmed':True},'privacy_validation':{'confirmed_disclosure':False,'review_required':False,
        'third_party_confirmed':role=='TERCERO','reason':'Sin divulgación a terceros confirmada.',
        'evidence':[{'text':q,'speaker_role':role,'confirmed':False,'review_required':False}]}}
    return q,trace,meta


@pytest.mark.parametrize('role',['TITULAR','TERCERO'])
def test_recipient_information_independently_attributed_resolves_only_learned_alert(role):
    q,t,m=privacy_case(role);original=deepcopy(m);p,flags=reconcile(m,t,q)
    assert not flags and not p['review_required'] and not p['confirmed_disclosure']
    assert p['learned_alert_reconciliation']['resolved'] and m==original


@pytest.mark.parametrize('change',['uncertain','source','quotedifferent','actor','prior_review','confirmed'])
def test_privacy_doubts_and_confirmed_disclosure_never_cleared(change):
    q,t,m=privacy_case()
    if change=='uncertain':m['privacy_validation']['evidence'][0]['review_required']=True
    elif change=='source':t['source']='wrong'
    elif change=='quotedifferent':t['events'][0]['evidence']['quote']='wrong'
    elif change=='actor':m['privacy_validation']['evidence'][0]['speaker_role']='NO DETERMINADO'
    elif change=='prior_review':m['privacy_validation']['review_required']=True
    else:m['privacy_validation']['confirmed_disclosure']=True
    p,flags=reconcile(m,t,q)
    if change=='confirmed':assert p['confirmed_disclosure'] and p['state']=='CONFIRMED_DISCLOSURE'
    else:
        assert p['review_required']
        assert 'Sin divulgación' not in p['reason'] if flags else True


@pytest.mark.parametrize('privacy,contact,expected',[
    ({'confirmed_disclosure':True},{},'CONFIRMED_DISCLOSURE'),
    ({'review_required':True},{},'INSUFFICIENT_EVIDENCE'),
    ({'third_party_confirmed':True},{},'NO_DISCLOSURE_IN_EXAMINED_SOURCE'),
    ({},{'confirmed':True},'NOT_APPLICABLE_TO_VERIFIED_HOLDER'),
    ({},{},'INSUFFICIENT_EVIDENCE')])
def test_four_privacy_states_are_not_boolean_negation(privacy,contact,expected):
    assert state(privacy,contact)==expected


def test_performance_is_measured_with_honest_scopes():
    from app.services.pipeline_telemetry import begin,finish
    r=finish(begin(),{'result':{'duracion_segundos':120},'transcription_recovered':True})
    assert r['wall_seconds']>=0 and r['audio_duration_seconds']==120 and r['transcription_reused']
    assert r['cpu_scope']=='WHOLE_PROCESS_NOT_EXCLUSIVE_AUDIO'


def test_existing_rubric_consumes_new_bound_plan_and_charges_obligations():
    from app.services.analytics_service import AnalyticsService as A
    from app.models.transcriptions import TranscriptionModel
    text='Gestor: ¿Me comunico con Juan Pérez? Titular: Sí, él habla. Gestor: Soy Ana de MRS de Bradescard por su tarjeta. Gestor: ¿Le parece $500 mañana? Titular: Sí, acepto.'
    t=TranscriptionModel('fixture.wav','',text,duration_seconds=120,segments=[{'text':text,'start':0.,'end':120.}])
    context={'fecha':'2026-12-01','asignacion':'1PV','vencimiento':'2026-12-10','fecha_asignacion':'2026-12-01','pago_minimo':500}
    # Explicit observation fixture. This proves normative consumption, not
    # that the frozen classifier can resolve this particular wording.
    c=accepted();trace=c['trace'];offer=text.index('Gestor: ¿Le parece');reply=text.index('Titular: Sí, acepto')
    trace['source']=sha256(text.encode()).hexdigest()
    trace['events'][0]['evidence']={'start':offer,'end':reply-1,'quote':text[offer:reply-1]}
    trace['events'][1]['evidence']={'start':reply,'end':len(text),'quote':text[reply:]}
    for field,literal in [('amounts','$500'),('dates','mañana')]:
        lo=text.index(literal);c['plan'][field]=[{'event':0,'start':lo,'end':lo+len(literal),'quote':literal}]
    before=A.analyze_transcription(t,context,_apply_local_learning=False)
    after=A.analyze_transcription(t,context,_apply_local_learning=False,_learned_facts={'trace':trace})
    assert after.metadata['negotiation_validation']['learned_plan_input']
    assert after.metadata['convenio_payment_validation']['applies']
    assert after.metadata['status_validation']['detected_status']=='CONVENIO'
    assert after.metadata['shared_classification']['score']==after.compliance_score
    ids=[p['id'] for p in after.metadata['penalties']]
    assert len(ids)==len(set(ids))
    assert any('LUGAR' in i or 'COMPROB' in i or 'CONV' in i for i in ids)
    assert not after.metadata['shared_classification']['aprobado']


def focal_module():
    import importlib.util
    from pathlib import Path
    p=Path(__file__).resolve().parents[3]/'validacion/r79-integracion-normativa-rendimiento/validar_focal_r79.py'
    spec=importlib.util.spec_from_file_location('r79_focal_test',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def test_new_scope_is_explicit_and_bound_to_checkpoint_and_commit():
    m=focal_module()
    a={'schema':'mrs-r79-focal-authorization-1','scope':'ISOLATED_R79_RULE_REPLAY_ONLY',
       'checkpoint_sha256':'a'*64,'commit':'b'*40,'approved':True,'operator':'TEST_OPERATOR','approved_at':'2026-12-22T00:00:00Z'}
    assert m.authorize(a,'a'*64,'b'*40)==a
    for field,value in [('scope','ISOLATED_R78_PILOT_ONLY'),('approved',False),('operator',''),('commit','c'*40),('checkpoint_sha256','d'*64)]:
        with pytest.raises(ValueError):m.authorize(dict(a,**{field:value}),'a'*64,'b'*40)


def test_focal_package_integrity_refuses_mixed_code(tmp_path,monkeypatch):
    m=focal_module();monkeypatch.setattr(m,'ROOT',tmp_path)
    import json
    (tmp_path/'code.py').write_text('x=1\n')
    manifest={'versions':{'r79':'f'*40},'files':{'code.py':m.sha(tmp_path/'code.py')}}
    (tmp_path/'PAQUETE.json').write_text(json.dumps(manifest))
    assert m.check_package()==manifest
    (tmp_path/'code.py').write_text('x=2\n')
    with pytest.raises(ValueError):m.check_package()


def test_terminal_actor_only_recovery_does_not_ask_asr_again():
    from app.services.recovery_requests import requests
    from app.services.context_audio_recovery import needs_recovery
    meta={'shared_classification':{'clasificacion':'REVISAR','decision_findings':[
        {'code':'UNCERTAIN_DISCLOSURE','severity':'REVIEW'},
        {'code':'CONTEXT_AUDIO_THIRD_INSUFFICIENT','severity':'REVIEW'}]},
        'context_audio_validation':{'valid':True,'third_listening_pending':False,
        'fact_validations':[{'rules':[{'rule':'DISCLOSURE','state':'SIN_ATRIBUCION',
        'matching_evidence':[{'value':'same'}, {'value':'same'}]}]}]}}
    routed=requests(meta)
    assert {r['action'] for r in routed}=={'HUMAN_ATTRIBUTION','REVIEW_EXISTING_EVIDENCE'}
    assert not needs_recovery(meta)
    assert meta['shared_classification']['clasificacion']=='REVISAR'


def test_direct_worker_rechecks_scope_before_loading_models_or_creating_profile(tmp_path,monkeypatch):
    m=focal_module();monkeypatch.setattr(m,'check_package',lambda:{'versions':{'r79':'b'*40}})
    import json
    (tmp_path/'inputs').mkdir();(tmp_path/'inputs/checkpoint.json').write_text('{}')
    (tmp_path/'config.json').write_text(json.dumps({'settings':str(tmp_path/'old_settings')}))
    (tmp_path/'inputs/authorization.json').write_text(json.dumps({'scope':'ISOLATED_R78_PILOT_ONLY'}))
    with pytest.raises(ValueError,match='autorización explícita R79'):m.worker(tmp_path,'r79')
    assert not (tmp_path/'r79/profile').exists()


def test_windows_memory_query_is_real_when_available():
    import sys
    if sys.platform!='win32':pytest.skip('Native Windows process counters')
    from app.services.pipeline_telemetry import memory
    m=memory()
    assert m['rss_bytes']>0 and m['process_peak_rss_bytes']>=m['rss_bytes']
    assert not m.get('memory_measurement_error')


@pytest.mark.parametrize('record',[{'groups':[None]}, {'groups':[{'attempts':[{'start':'bad','end':5}]}]}])
def test_malformed_diagnostic_record_cannot_abort_normative_pipeline(record):
    from app.services.pipeline_telemetry import begin,finish
    original=deepcopy(record)
    r=finish(begin(),{'context_asr_recovery':record})
    assert r['measurement_error'] and r['normative_evaluation_changed'] is False
    assert record==original and r['inference_count_available'] is False


@pytest.mark.parametrize('failure',[False,True])
def test_nested_source_pass_cannot_rebind_real_audio_receipt_to_audio_wav(failure):
    from types import SimpleNamespace
    m=focal_module();current={'audio':None};seen=[]
    def analyze(t):
        seen.append(current['audio'])
        if t.file_name=='audio.wav':
            if failure:raise RuntimeError('explicit nested test error')
            return
        observed(SimpleNamespace(file_name='audio.wav'))
        seen.append(current['audio'])
    observed=m.source_observer(analyze,current)
    if failure:
        with pytest.raises(RuntimeError):observed(SimpleNamespace(file_name='SOURCE_FIXTURE.wav'))
    else:observed(SimpleNamespace(file_name='SOURCE_FIXTURE.wav'))
    assert seen and all(name=='SOURCE_FIXTURE.wav' for name in seen)
    assert current['audio'] is None


def test_focal_worker_environment_protects_originals_and_redirects_caches(tmp_path):
    import subprocess,sys
    from pathlib import Path
    m=focal_module();run=tmp_path/'run';run.mkdir();(run/'inputs').mkdir()
    settings=tmp_path/'old-settings';settings.mkdir()
    outside=tmp_path/'MUST_NOT_BE_WRITTEN'
    code=f'''import importlib.util,os,socket
from pathlib import Path
spec=importlib.util.spec_from_file_location('focal', {str(Path(m.__file__))!r})
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
m.isolate(Path({str(run)!r}),'r79',Path({str(settings)!r}))
assert Path.home()==Path({str(run/'r79/profile')!r})
assert Path(os.environ['HF_HOME']).is_relative_to(Path({str(run)!r}))
for action in (lambda:Path({str(outside)!r}).write_text('bad'),lambda:Path({str(run/'inputs/bad')!r}).write_text('bad'),lambda:socket.create_connection(('127.0.0.1',1))):
 try:action()
 except (PermissionError,RuntimeError):pass
 else:raise AssertionError('Isolation gate did not block')
Path({str(run/'r79/profile/allowed')!r}).write_text('test fixture')
'''
    result=subprocess.run([sys.executable,'-I','-B','-c',code],capture_output=True,text=True)
    assert result.returncode==0,result.stderr
    assert not outside.exists() and not (run/'inputs/bad').exists()
