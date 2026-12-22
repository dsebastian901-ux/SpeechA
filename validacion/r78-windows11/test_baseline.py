"""Baseline/path contracts on explicit synthetic bytes, never approval of real models."""
from pathlib import Path
import json
import hashlib
import sys
import importlib.util
import pytest

HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
import baseline as N
spec=importlib.util.spec_from_file_location('pilot_new',HERE/'validar.py');V=importlib.util.module_from_spec(spec);spec.loader.exec_module(V)


def copies(tmp_path):
    primary={};witness={}
    for name in ('small','medium'):
        for role,collection in [('primary',primary),('witness',witness)]:
            folder=tmp_path/(name+'-'+role);folder.mkdir();collection[name]=str(folder)
            for file in N.CORE:(folder/file).write_bytes(('CONTRACT_NOT_REAL_MODEL_'+name+'_'+file).encode())
    return primary,witness


def proposal(tmp_path):
    p,w=copies(tmp_path);f=N.propose(p,w,tmp_path/'records');return p,w,f


def approve(f):
    return N.approve(f,'DECLARED_TEST_OPERATOR_NOT_A_REAL_APPROVAL','Contract test only',N.confirmation(N.sha(f)))


@pytest.mark.parametrize('raw',[
 r'C:\MRS\medium 1527906378',r'C:\MRS\medium\1527906378',
 r'"C:\MRS\medium" 1527906378',r'"C:\MRS\medium 1527906378"',
 r'1527906378',1527906378,r'C:\MRS\medium\model.bin 1527906378',
 'C:\\MRS\\medium\t1527906378','C:\\MRS\\medium\n1527906378'])
def test_numeric_size_or_pasted_table_is_rejected_without_guessing(raw):
    with pytest.raises(ValueError):N.directory(raw,'Whisper Medium',model=True)


def test_real_existing_directory_with_spaces_and_date_is_accepted(tmp_path):
    p=tmp_path/'Modelos 20261209'/'medium';p.mkdir(parents=True)
    assert N.directory('"'+str(p)+'"','Medium',model=True)==p.resolve()
    assert N.directory(' '+str(p)+' ','Medium',model=True)==p.resolve()


def test_proposal_records_new_consistency_not_historical_authenticity_and_does_not_write_models(tmp_path):
    p,w=copies(tmp_path)
    before={str(f):N.sha(f) for folder in list(p.values())+list(w.values()) for f in Path(folder).iterdir()}
    f=N.propose(p,w,tmp_path/'record');data=N.read(f)
    assert data['status']=='PROPOSED_NEW_BASELINE'
    assert not data['historical_authenticity_proven'] and not data['technical_compatibility_verified']
    assert not data['historical_manifest_reconstructed']
    assert all(m['copies_equal'] and not m['historical_model_bin_matches'] for m in data['models'].values())
    assert not (f.parent/'approval.json').exists()
    assert all(N.sha(file)==digest for file,digest in before.items())
    assert not list(tmp_path.rglob('mrs_model_manifest.json'))


@pytest.mark.parametrize('case',['wrong_sha','no_ack','no_operator','no_reason'])
def test_approval_requires_explicit_separate_human_record(tmp_path,case):
    _,_,f=proposal(tmp_path);text=N.confirmation(N.sha(f));operator='TEST_ONLY';reason='TEST_ONLY'
    if case=='wrong_sha':text=N.confirmation('0'*64)
    if case=='no_ack':text='APROBAR BASELINE NUEVA '+N.sha(f)
    if case=='no_operator':operator=' '
    if case=='no_reason':reason=' '
    with pytest.raises(ValueError):N.approve(f,operator,reason,text)
    assert not (f.parent/'approval.json').exists()


def test_approved_baseline_binds_six_hashes_and_can_be_frozen_for_run(tmp_path):
    p,w,f=proposal(tmp_path);a=approve(f);decision,record,_=N.load_approval(a)
    assert decision['operator_identity']=='SELF_DECLARED_LOCAL_NOT_DIGITALLY_AUTHENTICATED'
    assert decision['proposal_sha256']==N.sha(f) and decision['scope']==N.SCOPE
    assert decision['historical_authenticity_proven'] is False and 'installed_at' not in decision
    for name in ('small','medium'):
        for folder in (p[name],w[name]):
            expected,ref=N.approved_reference(a,name,folder)
            assert len(expected)==3 and ref['basis']=='NEW_CURRENT_BASELINE_EXPLICITLY_APPROVED'
            assert ref['historical_authenticity_proven'] is False
    run=tmp_path/'run';(run/'inputs').mkdir(parents=True);inventory=[]
    c=V.freeze_baseline({'approved_baseline':str(a),'approved_baseline_sha256':N.sha(a)},run,inventory)
    assert Path(c['approved_baseline'])!=a and V.sha(c['approved_baseline'])==N.sha(a)
    assert len(inventory)==2
    N.load_approval(c['approved_baseline'])


@pytest.mark.parametrize('case',['primary','witness','proposal','duplicate_approval'])
def test_changes_between_proposal_and_approval_are_not_silently_accepted(tmp_path,case):
    p,w,f=proposal(tmp_path)
    if case=='primary':(Path(p['small'])/'model.bin').write_bytes(b'CHANGED')
    if case=='witness':(Path(w['medium'])/'tokenizer.json').write_bytes(b'CHANGED')
    if case=='proposal':
        data=N.read(f);data['historical_authenticity_proven']=True;V.write(f,data)
    if case=='duplicate_approval':
        a=approve(f);before=a.read_bytes()
        with pytest.raises(FileExistsError):approve(f)
        assert a.read_bytes()==before;return
    with pytest.raises(ValueError):approve(f)
    assert not (f.parent/'approval.json').exists()


@pytest.mark.parametrize('case',['weight','optional_added','proposal_tamper','false_history','unapproved'])
def test_reference_rejects_mutation_and_unapproved_records(tmp_path,case):
    p,w,f=proposal(tmp_path)
    if case=='unapproved':
        with pytest.raises(ValueError):N.approved_reference(f,'small',p['small'])
        return
    a=approve(f)
    if case=='weight':(Path(p['small'])/'model.bin').write_bytes(b'X'*43)
    if case=='optional_added':(Path(p['small'])/'vocabulary.json').write_text('{}')
    if case=='proposal_tamper':
        value=N.read(f);value['created_utc']='changed';V.write(f,value)
    if case=='false_history':
        value=N.read(a);value['historical_authenticity_proven']=True;V.write(a,value)
    with pytest.raises(ValueError):N.approved_reference(a,'small',p['small'])


@pytest.mark.parametrize('case',['copy_mismatch','same_folder','optional_difference','output_in_model'])
def test_proposal_rejects_inconsistent_copies_and_writing_into_originals(tmp_path,case):
    p,w=copies(tmp_path);out=tmp_path/'record'
    if case=='copy_mismatch':(Path(w['medium'])/'model.bin').write_bytes(b'DIFFERENT')
    if case=='same_folder':w=dict(p)
    if case=='optional_difference':(Path(w['small'])/'vocabulary.json').write_text('{}')
    if case=='output_in_model':out=Path(p['small'])/'record'
    with pytest.raises(ValueError):N.propose(p,w,out)
    assert not out.exists()


def test_historical_references_are_partial_and_bound_to_repository_record():
    refs=N.read(HERE/'REFERENCIAS_WHISPER.json');repo=HERE.parents[1]
    source=repo/refs['source_file']
    import subprocess,hashlib
    canonical=subprocess.check_output(['git','show',refs['source_commit']+':'+refs['source_file']],cwd=repo)
    assert hashlib.sha256(canonical).hexdigest()==refs['source_file_sha256']
    # Historical provenance is the exact pinned Git blob, not a CRLF-converted checkout.
    assert source.read_bytes().replace(b'\r\n',b'\n')==canonical.replace(b'\r\n',b'\n')
    original=json.loads(canonical)
    for row in original['offline_decoder_small_medium']:
        assert refs['weights_only'][row['model']]['sha256']==row['model_sha256_unchanged']
    assert refs['complete_six_file_reference_available'] is False and len(refs['missing_historical_files'])==4


def test_saved_size_in_medium_config_is_rejected_without_creating_run(tmp_path):
    from test_validar import config
    c=config(tmp_path);c['medium']=c['medium']+' 1527906378'
    with pytest.raises(ValueError,match='tamaño'):V.normalize_config(c)
    assert not (tmp_path/'EJECUCIONES').exists()


def test_configuration_pins_the_whole_approval_content(tmp_path):
    from test_validar import config
    c=config(tmp_path);p,w,f=proposal(tmp_path);a=approve(f)
    c.update(approved_baseline=str(a),small=p['small'],medium=p['medium'])
    with pytest.raises(ValueError,match='approved_baseline_sha256'):V.normalize_config(c)
    c['approved_baseline_sha256']=N.sha(a)
    assert V.normalize_config(c)['approved_baseline']==str(a)
    modified=N.read(a);modified['reason']='AFTER_APPROVAL_EDIT';V.write(a,modified)
    with pytest.raises(ValueError,match='approved_baseline_sha256'):V.normalize_config(c)


def test_policy_history_can_be_frozen_without_changing_installation_and_is_append_only(tmp_path):
    from test_validar import config
    c=config(tmp_path);old={'schema':'mrs-bradescard-policy-history-1','revisions':[{'version':'original'}]}
    original=Path(c['settings_dir'])/'bradescard_policy_history.json';V.write(original,old);digest=V.sha(original)
    new=tmp_path/'future-policy.json';V.write(new,{**old,'revisions':old['revisions']+[{'version':'next'}]})
    c['policy_history']=str(new);run=tmp_path/'run';run.mkdir();V.sample(c,run)
    assert V.read(run/'inputs/preferences/bradescard_policy_history.json')['revisions'][-1]['version']=='next'
    assert V.sha(original)==digest
    V.write(new,{**old,'revisions':[{'version':'rewritten'}]})
    second=tmp_path/'second';second.mkdir()
    with pytest.raises(ValueError,match='conservar'):V.sample(c,second)


def _known(tmp_path,monkeypatch):
    p,w,f=proposal(tmp_path);a=approve(f)
    prop=N.read(f);appr=N.read(a)
    monkeypatch.setattr(N,'KNOWN_PROPOSAL_ID',prop['proposal_id'])
    monkeypatch.setattr(N,'KNOWN_APPROVAL_ID',appr['approval_id'])
    monkeypatch.setattr(N,'KNOWN_APPROVED_DATE',appr['approved_utc'][:10])
    # Mover el registro a la estructura real REGISTROS_BASELINE/baseline-*
    reg=tmp_path/'previo'/'REGISTROS_BASELINE'/('baseline-'+prop['proposal_id'])
    reg.mkdir(parents=True)
    import shutil;shutil.copy2(f,reg/'proposal.json');shutil.copy2(a,reg/'approval.json')
    return p,w,reg/'approval.json'

def test_discover_known_approval_recognizes_existing_record(tmp_path,monkeypatch):
    p,w,a=_known(tmp_path,monkeypatch)
    found,detail=N.discover_known_approval(p['small'],p['medium'],{},extra_roots=[tmp_path/'previo'])
    assert found is not None and found[0]==a.resolve()
    assert detail['estado']=='RECONOCIDA' and detail['scope']=='ISOLATED_R78_PILOT_ONLY'
    assert set(detail['models']['small']['files_sha256'])==N.CORE

def test_discover_known_approval_absent_documents_without_creating(tmp_path,monkeypatch):
    p,w,a=_known(tmp_path,monkeypatch)
    found,detail=N.discover_known_approval(p['small'],p['medium'],{},extra_roots=[tmp_path/'vacio'])
    assert found is None and detail['estado']=='NO_LOCALIZADA'
    assert not list((tmp_path/'vacio').rglob('approval.json')) if (tmp_path/'vacio').exists() else True

def test_discover_known_approval_hash_mismatch_blocks(tmp_path,monkeypatch):
    p,w,a=_known(tmp_path,monkeypatch)
    Path(p['small'],'model.bin').write_bytes(b'OTRO_MODELO_NO_APROBADO')
    with pytest.raises(ValueError):
        N.discover_known_approval(p['small'],p['medium'],{},extra_roots=[tmp_path/'previo'])

def test_discover_known_approval_wrong_id_not_recognized(tmp_path,monkeypatch):
    p,w,a=_known(tmp_path,monkeypatch)
    monkeypatch.setattr(N,'KNOWN_APPROVAL_ID','0'*32)
    found,detail=N.discover_known_approval(p['small'],p['medium'],{},extra_roots=[tmp_path/'previo'])
    assert found is None and detail['estado']=='NO_LOCALIZADA'
