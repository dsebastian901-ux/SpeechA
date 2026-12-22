"""Independent structural regression; fixtures are NOT trained-model evidence."""
from pathlib import Path
import hashlib,importlib.util,json,subprocess,sys
import pytest
from test_identidad_cabeza_r78 import _privado,_etapa,_sha,loc as L
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'validacion/r78-validacion-portable'))
import identidad_real01 as I
import entorno_r78 as E


def test_user_identity_is_an_independent_anchor():
    assert I.REAL01_SHA256=='a479b4dbc3bc011742f01c224f9e7b322f83f091eb8d91beae3abf88d0b5bf49'
    assert I.SEMILLAS_SHA256=='1bc193a5bc7ee2a4206dc934a9d960162db526b4ba7cc076e6ee9b16cc766420'


def test_self_consistent_manifest_and_privacy_rename_do_not_accredit_real01(tmp_path):
    p=_etapa(tmp_path,'real01',b'privacidad',previous=_sha(b'prev'),total=100,synthetic=10,added=90,learning=True)
    old_source=subprocess.check_output(['git','show','4bee4ce:validacion/r78-validacion-portable/localizar_modelos_r78.py'],cwd=ROOT).decode()
    old={'__name__':'original4bee','__file__':str(tmp_path/'original.py')};exec(compile(old_source,'original4bee','exec'),old)
    assert old['clasificar_cabeza'](p/'hechos.int8.onnx')['autorizada'] is True
    assert L.clasificar_cabeza(p/'hechos.int8.onnx')['autorizada'] is False


def test_original_present_seeds_selected_by_legacy_and_contaminated_destination(tmp_path,monkeypatch):
    # Same topology as the supplied Windows report; bytes are explicit fixtures.
    monkeypatch.setattr(L,'REAL01_SHA256',_sha(b'REAL01'*20))
    monkeypatch.setattr(L,'default_roots',lambda extra=None,amplio=True:[tmp_path])
    original,seeds,real=_privado(tmp_path)
    before={p:p.read_bytes() for p in original.rglob('*') if p.is_file()}
    contaminated=tmp_path/'modelos_reparados_r78/incremental/real01';contaminated.mkdir(parents=True)
    (contaminated/'hechos.int8.onnx').write_bytes((seeds/'hechos.int8.onnx').read_bytes())
    report=L.locate([str(tmp_path)],amplio=False)
    assert report['cabeza_onnx_hechos']['verificado']['ruta']==str(real/'hechos.int8.onnx')
    out=L.repair(report,tmp_path/'modelos_reparados_r78')
    target=Path(out['carpeta_modelos_reparados'])/'incremental/real01/hechos.int8.onnx'
    assert target.read_bytes()==before[real/'hechos.int8.onnx']
    assert (contaminated/'hechos.int8.onnx').read_bytes()==before[seeds/'hechos.int8.onnx']
    assert all(p.read_bytes()==v for p,v in before.items())
    assert out['carpeta_modelos_reparados']!=str(tmp_path/'modelos_reparados_r78')


def test_fake_ok_subprocess_and_nonzero_exit_cannot_complete():
    reply={'ok':True,'ejecutada':True,'minilm_cabeza':{'ok':True},'whisper':{'small':{'ok':True},'medium':{'ok':True}}}
    def fake(*args):return 0,json.dumps(reply),''
    assert E.ejecutar_inferencias(sys.executable,'mini','real',{},runner=fake,cabeza_sha256_esperado=I.REAL01_SHA256)['ok'] is False
    reply['sesiones_real01']=[{'ejecutada':True,'sha256_cargado':I.REAL01_SHA256}]
    def nonzero(*args):return 2,json.dumps(reply),''
    assert E.ejecutar_inferencias(sys.executable,'mini','real',{},runner=nonzero,cabeza_sha256_esperado=I.REAL01_SHA256)['ok'] is False


def test_actual_ort_session_records_loaded_bytes_not_later_path_contents(tmp_path,monkeypatch):
    onnx=pytest.importorskip('onnx');ort=pytest.importorskip('onnxruntime');np=pytest.importorskip('numpy')
    from onnx import helper,TensorProto
    graph=helper.make_graph([helper.make_node('Identity',['x'],['y'])],'FIXTURE_NOT_MRS',
        [helper.make_tensor_value_info('x',TensorProto.FLOAT,[1,2])],[helper.make_tensor_value_info('y',TensorProto.FLOAT,[1,2])])
    model=helper.make_model(graph,opset_imports=[helper.make_opsetid('',13)]);model.ir_version=8
    raw=model.SerializeToString();expected=hashlib.sha256(raw).hexdigest()
    monkeypatch.setattr(I,'REAL01_SHA256',expected)
    monkeypatch.setattr(ort,'InferenceSession',ort.InferenceSession)
    receipts=I.instalar_guardia_onnx(lambda:'FIXTURE.wav')
    p=tmp_path/'real01/hechos.int8.onnx';p.parent.mkdir();p.write_bytes(raw)
    session=ort.InferenceSession(str(p),providers=['CPUExecutionProvider'])
    p.write_bytes(b'REPLACEMENT_NOT_AUTHORIZED')
    value=session.run(None,{'x':np.array([[1,2]],dtype=np.float32)})[0]
    assert value.tolist()==[[1,2]] and receipts[0]['sha256_cargado']==expected
    assert receipts[0]['audio']=='FIXTURE.wav'
    with pytest.raises(ValueError):ort.InferenceSession(str(p),providers=['CPUExecutionProvider'])
    privacy=tmp_path/'real01/privacy/hechos.int8.onnx';privacy.parent.mkdir();privacy.write_bytes(raw)
    auxiliary=ort.InferenceSession(str(privacy),providers=['CPUExecutionProvider']);n=len(receipts)
    auxiliary.run(None,{'x':np.array([[1,2]],dtype=np.float32)})
    assert len(receipts)==n # privacy never serves as main-head evidence


def test_previous_package_critical_files_can_be_checked_without_execution(tmp_path,monkeypatch):
    import identificacion_paquete as P
    previous=tmp_path/'old';previous.mkdir()
    for name in json.loads((P.ROOT/'REFERENCIA_4bee4ce.json').read_text()):
        (previous/name).write_bytes(subprocess.check_output(['git','show','4bee4ce:validacion/r78-validacion-portable/'+name],cwd=ROOT))
    assert P.auditar_anterior(previous)['archivos_criticos_coinciden']
    (previous/'localizar_modelos_r78.py').write_bytes(b'PREVIOUS_OR_MIXED_FIXTURE')
    assert not P.auditar_anterior(previous)['archivos_criticos_coinciden']


def test_real_pilot_sampler_requires_23_inputs_and_preserves_them(tmp_path):
    spec=importlib.util.spec_from_file_location('pilot_count_only',ROOT/'validacion/r78-windows11/validar.py')
    pilot=importlib.util.module_from_spec(spec);spec.loader.exec_module(pilot)
    folder=tmp_path/'originals';folder.mkdir();settings=tmp_path/'settings';settings.mkdir()
    relation=tmp_path/'relation.xlsx';relation.write_bytes(b'SAMPLING_FIXTURE_NOT_A_REAL_EXCEL')
    for i in range(23):(folder/f'FIXTURE-{i:02}.wav').write_bytes(b'NOT_REAL_AUDIO')
    config={'audio_dir':str(folder),'relation_excel':str(relation),'settings_dir':str(settings),'sample_size':23,
        'small':str(tmp_path/'small'),'medium':str(tmp_path/'medium'),'specialist':str(tmp_path/'specialist')}
    run=tmp_path/'run';run.mkdir();before={p:p.read_bytes() for p in folder.iterdir()}
    inventory=pilot.sample(config,run)
    assert len(list((run/'inputs/audios').iterdir()))==23
    assert len(inventory)==24 and all(p.read_bytes()==v for p,v in before.items())


def test_stale_bytecode_cannot_change_model_pin_in_new_entry(tmp_path):
    import os,py_compile,shutil
    source=ROOT/'validacion/r78-validacion-portable'
    for p in source.glob('*.py'):shutil.copy2(p,tmp_path/p.name)
    model=tmp_path/'identidad_real01.py';raw=model.read_text()
    model.write_text(raw.replace(I.REAL01_SHA256,I.SEMILLAS_SHA256));os.utime(model,(1700000000,1700000000))
    prefix=sys.pycache_prefix;sys.pycache_prefix=None
    try:py_compile.compile(str(model),doraise=True)
    finally:sys.pycache_prefix=prefix
    model.write_text(raw);os.utime(model,(1700000000,1700000000))
    # Same size and timestamp reproduces genuine timestamp-based stale pyc.
    env=dict(__import__('os').environ);env.pop('PYTHONPYCACHEPREFIX',None)
    old=subprocess.check_output([sys.executable,'-c','import identidad_real01 as i;print(i.REAL01_SHA256)'],cwd=tmp_path,env=env,text=True).strip()
    assert old==I.SEMILLAS_SHA256
    new=subprocess.check_output([sys.executable,'-c',"import runpy,sys;sys.argv=['reparar_preflight_r78.py','--help'];\ntry:runpy.run_path('reparar_preflight_r78.py',run_name='__main__')\nexcept SystemExit:pass\nimport identidad_real01 as i;print(i.REAL01_SHA256)"],cwd=tmp_path,env=env,text=True).strip()
    assert new.splitlines()[-1]==I.REAL01_SHA256
