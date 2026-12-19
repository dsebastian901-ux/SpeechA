"""Pilot utility contracts: synthetic files/results, not neural or Windows evidence."""
import importlib.util
import json
from pathlib import Path
import sys
import zipfile
import subprocess
import pytest

HERE=Path(__file__).parent
spec=importlib.util.spec_from_file_location('pilot',HERE/'validar.py');V=importlib.util.module_from_spec(spec);spec.loader.exec_module(V)
spec=importlib.util.spec_from_file_location('builder',HERE/'crear_paquete.py');B=importlib.util.module_from_spec(spec);spec.loader.exec_module(B)


def config(tmp_path):
    d={}
    for name in ('audio_dir','small','medium','specialist','settings_dir'):
        p=tmp_path/name;p.mkdir();d[name]=str(p)
    for i in range(20):(Path(d['audio_dir'])/f'call-{i:02}.wav').write_bytes(b'TEST_MARKER_NOT_REAL_AUDIO')
    relation=tmp_path/'relation.xlsx';relation.write_bytes(b'COPY_CONTRACT_NOT_REAL_EXCEL');d['relation_excel']=str(relation)
    (Path(d['settings_dir'])/'app_settings.json').write_text('{"minimum_score": 80}')
    return d


def test_sample_preserves_originals_and_freezes_preferences(tmp_path):
    c=config(tmp_path);run=tmp_path/'new-run';run.mkdir()
    inventory=V.sample(c,run)
    assert len(list((run/'inputs/audios').iterdir()))==20
    assert V.read(run/'inputs/preferences/app_settings.json')=={'minimum_score':80}
    assert all(V.sha(row['source'])==row['sha256'] for row in inventory)


@pytest.mark.parametrize('case',['too_few','duplicate_stem','overlap'])
def test_unsafe_or_incomplete_input_selection_is_rejected(tmp_path,case):
    c=config(tmp_path);run=tmp_path/'new-run';run.mkdir()
    if case=='too_few':next(Path(c['audio_dir']).iterdir()).unlink()
    if case=='duplicate_stem':(Path(c['audio_dir'])/'call-00.mp3').write_bytes(b'TEST')
    if case=='overlap':c['audio_dir']=str(tmp_path)
    with pytest.raises(ValueError):V.sample(c,run)


@pytest.mark.parametrize('case',['no_calls','wrong_model','wrong_source','not_executed','failed_calls'])
def test_executed_label_alone_never_proves_specialist_execution(case):
    import hashlib
    text='EXPLICIT_CONTRACT_NOT_MODEL_OUTPUT';model='model-sha'
    item={'result':{'texto':text},'analytics_metadata':{
        'local_learned_runtime':{'status':'EXECUTED','model_id':model},
        'learned_conversation':{'model_id':model,'trace':{'source':hashlib.sha256(text.encode()).hexdigest()}}}}
    events=[{'stage':'specialist_head','calls':1,'ok':True},{'stage':'minilm','calls':1,'ok':True}]
    if case=='failed_calls':
        for e in events:e['ok']=False
    elif case=='no_calls':events=[]
    elif case=='wrong_model':item['analytics_metadata']['local_learned_runtime']['model_id']='other'
    elif case=='wrong_source':item['result']['texto']='DIFFERENT'
    else:item['analytics_metadata']['local_learned_runtime']['status']='NOT_CONFIGURED'
    assert not V.specialist_proof(item,events,model)['executed_and_source_bound']


def test_package_sources_and_manifest_and_tamper_detection(tmp_path,monkeypatch):
    archive=tmp_path/'pilot.zip';result=B.build(archive)
    extracted=tmp_path/'extracted'
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None;z.extractall(extracted)
        assert 'INICIAR_VALIDACION.cmd' in z.namelist()
        assert not any(name.endswith(('.onnx','.npz','.bin','.wav')) for name in z.namelist())
    monkeypatch.setattr(V,'ROOT',extracted)
    manifest=V.package_integrity()
    assert manifest['versions']['r77'].startswith('0eef59c')
    assert manifest['versions']['r78'].startswith(B.VERSIONS['r78'])
    (extracted/'engines/r78/app/services/analytics_service.py').write_text('TAMPERED')
    with pytest.raises(ValueError,match='modificado'):V.package_integrity()


def test_actual_preflight_missing_models_blocks_without_processing_calls(tmp_path):
    archive=tmp_path/'pilot.zip';B.build(archive);root=tmp_path/'extracted'
    with zipfile.ZipFile(archive) as z:z.extractall(root)
    c=config(tmp_path);run=tmp_path/'run';run.mkdir();V.write(run/'config.json',c)
    # This invokes actual imports/model validators. No sessions or predictions replaced.
    result=subprocess.run([sys.executable,'-I','-X','utf8','-B',str(root/'validar.py'),'--worker','preflight','--run',str(run)],
                          cwd=run,text=True,encoding='utf-8',capture_output=True)
    assert result.returncode==2,(result.stdout,result.stderr)
    report=V.read(run/'modelos.json')
    assert report['status']=='BLOCKED_MODELS'
    assert set(report['components'])=={'small','medium','minilm','incremental'}
    assert not (run/'r78/resultado.json').exists() and not (run/'r77/resultado.json').exists()
    assert not any(Path(c['small']).iterdir()) and not any(Path(c['specialist']).iterdir())


def test_comparison_labels_asr_changes_and_keeps_complete_private_json(tmp_path):
    common={'status':'VERIFIED_RUN','export_seconds':.1,'rows':[]}
    for version,grade,score,text in [('r77','REVISAR',85,'SYNTHETIC_A'),('r78','APROBADO',100,'SYNTHETIC_B')]:
        row={'audio':'fixture.wav','item':{'result':{'texto':text},'classification':{'clasificacion':grade},
             'compliance_score':score,'analytics_metadata':{}},'timing':{},'specialist_proof':{'executed_and_source_bound':False}}
        V.write(tmp_path/version/'resultado.json',{**common,'rows':[row]})
    assert not V.comparison(tmp_path)
    from openpyxl import load_workbook
    b=load_workbook(tmp_path/'COMPARATIVO_R77_R78.xlsx',read_only=True)
    data=list(b['Comparativo'].values);headers=list(data[0]);assert data[1][headers.index('ASR diferente')] is True
    assert data[1][headers.index('Especialista r78 probado')] is False
    b.close();assert V.read(tmp_path/'r78/por_audio/fixture.json')['item']['result']['texto']=='SYNTHETIC_B'


def test_isolation_rejects_writes_to_models_and_inputs_in_subprocess(tmp_path):
    run=tmp_path/'run';run.mkdir();inputs=run/'inputs';inputs.mkdir();model=tmp_path/'outside-model'
    code=f'''import importlib.util
from pathlib import Path
s=importlib.util.spec_from_file_location("v",{str(HERE/'validar.py')!r});v=importlib.util.module_from_spec(s);s.loader.exec_module(v)
v.isolate({str(run)!r},"r78")
for p in [{str(model)!r},{str(inputs/'bad')!r}]:
 try:Path(p).write_text("FORBIDDEN")
 except PermissionError:pass
 else:raise AssertionError("write escaped isolation")
Path({str(run/'allowed.json')!r}).write_text("allowed")
import socket
try:socket.create_connection(("huggingface.co",443))
except RuntimeError:pass
else:raise AssertionError("network not blocked")
'''
    done=subprocess.run([sys.executable,'-I','-X','utf8','-B','-c',code],text=True,encoding='utf-8',capture_output=True)
    assert done.returncode==0,done.stderr
    assert not model.exists() and not (inputs/'bad').exists()


def test_model_snapshot_rejects_symlink(tmp_path):
    root=tmp_path/'models';root.mkdir();target=tmp_path/'outside';target.write_text('TEST')
    try:(root/'link').symlink_to(target)
    except OSError:pytest.skip('Symlinks unavailable on test host')
    with pytest.raises(ValueError,match='enlaces'):V.files_snapshot(root)


def test_controller_end_to_end_stops_at_real_failed_preflight_and_keeps_sources(tmp_path):
    archive=tmp_path/'pilot.zip';B.build(archive);root=tmp_path/'package'
    with zipfile.ZipFile(archive) as z:z.extractall(root)
    c=config(tmp_path);selected=tmp_path/'config.json';V.write(selected,c)
    original={str(p):V.sha(p) for key in ('audio_dir','settings_dir') for p in Path(c[key]).iterdir() if p.is_file()}
    original[c['relation_excel']]=V.sha(c['relation_excel'])
    result=subprocess.run([sys.executable,'-I','-X','utf8','-B',str(root/'validar.py'),'--config',str(selected)],
                          cwd=root,text=True,encoding='utf-8',stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    assert result.returncode==2,(result.stdout,result.stderr)
    if sys.platform=='win32' and (sys.getwindowsversion().build<22000 or sys.getwindowsversion().product_type!=1):
        # Windows Server is not physical Windows 11 acceptance. Preserve the guard.
        assert 'Windows 11' in (result.stdout or ''),(result.returncode,result.stdout)
        assert not (root/'EJECUCIONES').exists()
        assert all(V.sha(p)==digest for p,digest in original.items())
        return
    runs=list((root/'EJECUCIONES').iterdir());assert len(runs)==1
    assert V.read(runs[0]/'modelos.json')['status']=='BLOCKED_MODELS'
    assert len(list((runs[0]/'inputs/audios').iterdir()))==20
    assert not list(runs[0].rglob('resultado.json'))
    assert not (runs[0]/'COMPARATIVO_R77_R78.xlsx').exists()
    assert all(V.sha(p)==digest for p,digest in original.items())


def test_money_normalized_source_verified_only_with_exact_lineage(monkeypatch):
    import hashlib
    from types import SimpleNamespace
    from app.services.specialist_execution import lineage
    raw='Titular: Pagaré 7.2000 pesos mañana.';effective='Titular: Pagaré 7,200 pesos mañana.';model='TEST_NOT_REAL_MODEL'
    source=lineage(SimpleNamespace(text=effective,metadata={'texto_whisper_original':raw}))
    item={'result':{'texto':raw},'analytics_metadata':{'local_learned_runtime':{
        'status':'EXECUTED','model_id':model,'source_lineage':source,
        'execution_receipt':{'model_id':model,'input_sha256':hashlib.sha256(effective.encode()).hexdigest(),
            'actual_neural_execution_proven':True,'operations':{'minilm':{'successful_calls':1},'specialist':{'successful_calls':1}}}},
        'learned_conversation':{'model_id':model,'trace':{'source':source['effective_sha256']}}}}
    # Manually supplied metadata tests only verification logic, not neural evidence.
    assert V.specialist_proof(item,[],model)['executed_and_source_bound']
    item['result']['texto']='Titular: No pagaré.'
    assert not V.specialist_proof(item,[],model)['executed_and_source_bound']


def test_false_receipt_rejected_even_with_successful_legacy_timers():
    import hashlib
    text='SYNTHETIC';model='TEST';digest=hashlib.sha256(text.encode()).hexdigest()
    item={'result':{'texto':text},'analytics_metadata':{'local_learned_runtime':{'status':'EXECUTED','model_id':model,
        'execution_receipt':{'model_id':model,'input_sha256':digest,'actual_neural_execution_proven':False,'operations':{}}},
        'learned_conversation':{'model_id':model,'trace':{'source':digest}}}}
    proof=V.specialist_proof(item,[{'stage':'specialist_head','calls':1,'ok':True},{'stage':'minilm','calls':1,'ok':True}],model)
    assert not proof['executed_and_source_bound'] and 'actual_neural_execution' in proof['failed_checks']


def test_legacy_diagnosis_identifies_representation_mismatch_without_claiming_execution():
    import hashlib
    spec=importlib.util.spec_from_file_location('diagnostic',HERE/'diagnosticar.py');D=importlib.util.module_from_spec(spec);spec.loader.exec_module(D)
    raw='Titular: Pagaré 7.2000 pesos mañana.';normalized='Titular: Pagaré 7,200 pesos mañana.'
    model='SYNTHETIC_TEST';item={'result':{'texto':raw},'analytics_metadata':{'local_learned_runtime':{'status':'EXECUTED','model_id':model},
        'learned_conversation':{'model_id':model,'trace':{'source':hashlib.sha256(normalized.encode()).hexdigest()}}}}
    result=D.diagnose({'rows':[{'audio':'synthetic.wav','item':item}],'events':[]},model)
    assert result['rows'][0]['legacy_money_representation_mismatch']
    assert result['not_proven']==1 and not result['rows'][0]['new_execution_accredited']


def test_rejected_proposal_evidence_is_not_reported_as_consumed():
    item={'analytics_metadata':{'learned_conversation':{'source_proposal_consumed':False,
        'trace':{'integration':{'evidence':[{'quote':'SYNTHETIC'}],'quality_changed':True}}}}}
    proof=V.specialist_proof(item,[],'TEST')
    assert proof['proposal_evidence'] and not proof['evidence_consumed']
    assert not proof['causal_improvement_proven'] and proof['quality_changed_after_specialist_pass']


@pytest.mark.parametrize('platform_name,build,product_type,expected',[
    ('linux',0,0,False),('win32',19045,1,False),('win32',22631,1,True),
    ('win32',20348,3,False),('win32',26100,3,False),('win32',26100,1,True)])
def test_windows11_identity_does_not_call_server_2025_windows11(platform_name,build,product_type,expected):
    from types import SimpleNamespace
    # Predicate contracts on supplied OS metadata, not an actual Windows run.
    assert V.windows11_client(platform_name,SimpleNamespace(build=build,product_type=product_type)) is expected
