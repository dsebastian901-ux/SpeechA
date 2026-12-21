"""Packaging contract and frozen identity; not an installed EXE certification."""
import ast
import importlib.util
import json
from pathlib import Path
import sys
import pytest
from app.services import batch_runtime_state as B
ROOT=Path(__file__).resolve().parents[3]
SPEC=importlib.util.spec_from_file_location('r72_build_support',ROOT/'packaging/windows/build_support.py')
BUILD=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(BUILD)


def test_packaged_engine_identity_is_same_as_source_and_changes_with_code(tmp_path,monkeypatch):
    B.engine_fingerprint.cache_clear();before=B.engine_fingerprint();manifest=BUILD.engine_manifest()
    assert manifest['engine_fingerprint']==before
    app=tmp_path/'app';(app/'resources').mkdir(parents=True)
    (app/'resources/engine_source_manifest.json').write_text(json.dumps(manifest))
    monkeypatch.setattr(B,'__file__',str(app/'services/batch_runtime_state.py'))
    monkeypatch.setattr(sys,'frozen',True,raising=False)
    B.engine_fingerprint.cache_clear()
    try:assert B.engine_fingerprint()==before
    finally:B.engine_fingerprint.cache_clear()
    (tmp_path/'source/app/services').mkdir(parents=True)
    (tmp_path/'source/app/services/engine.py').write_text('revision=1')
    first=BUILD.engine_manifest(tmp_path/'source')['engine_fingerprint']
    (tmp_path/'source/app/services/engine.py').write_text('revision=2')
    assert BUILD.engine_manifest(tmp_path/'source')['engine_fingerprint']!=first


def test_missing_frozen_identity_cannot_silently_reuse_an_empty_engine_hash(tmp_path,monkeypatch):
    monkeypatch.setattr(B,'__file__',str(tmp_path/'app/services/batch_runtime_state.py'))
    monkeypatch.setattr(sys,'frozen',True,raising=False);B.engine_fingerprint.cache_clear()
    try:
        with pytest.raises(FileNotFoundError):B.engine_fingerprint()
    finally:B.engine_fingerprint.cache_clear()


def test_installer_readiness_requires_real_platform_evidence():
    with pytest.raises(ValueError,match='otro código'):BUILD.check_readiness({},'test')
    r={'engine_fingerprint':'test','critical_code_defects':0,'full_regression_passed':True,'operational_acceptance_passed':True}
    BUILD.check_readiness(r,'test')
    with pytest.raises(ValueError,match='nativa'):BUILD.check_readiness(r,'test',installer=True)
    r['operational_acceptance_passed']=False
    with pytest.raises(ValueError,match='aceptación operativa'):BUILD.check_readiness(r,'test')
    r['operational_acceptance_passed']=True
    r['critical_code_defects']=1
    with pytest.raises(ValueError,match='críticos'):BUILD.check_readiness(r,'test')


def test_recipe_bundles_runtime_and_both_models_and_preserves_user_state():
    source=(ROOT/'packaging/windows/MRS.spec').read_text();tree=ast.parse(source)
    assert 'COLLECT('in source and 'console=False'in source and 'sys.executable'not in source
    assert "('small','medium')"in source and 'engine_source_manifest.json'not in source # Path provided as the checked manifest input.
    iss=(ROOT/'packaging/windows/MRS.iss').read_text()
    assert 'MinVersion=10.0.22000'in iss and 'uninsneveruninstall'in iss
    assert "CopySmall := not DirExists"in iss and "CopyMedium := not DirExists"in iss
    assert '[UninstallDelete]'not in '\n'.join(line for line in iss.splitlines()if not line.lstrip().startswith(';'))
    assert 'data\\models\\small'in iss and 'data\\models\\medium'in iss
    assert '{localappdata}\\MRS_Speech_Analytics'in iss


def test_a_missing_or_partial_model_cannot_be_published_as_ready(tmp_path):
    with pytest.raises(ValueError,match='small'):BUILD.check_models(tmp_path)
    (tmp_path/'small').mkdir()
    with pytest.raises(ValueError,match='incompleto'):BUILD.check_models(tmp_path)


def test_duration_customizations_change_resume_stamp(monkeypatch):
    from app.config import approval_rules as P
    before=B.duration_policy();monkeypatch.setattr(P,'MIN_APPROVAL_DURATION_SECONDS',before['MIN_APPROVAL_DURATION_SECONDS']+1)
    assert before!=B.duration_policy()


def test_model_payload_cannot_include_customer_documents_or_local_profiles(tmp_path):
    for name in ('model.bin','config.json','tokenizer.json','cuentas.json','customer_document.xlsx','batch_checkpoint.json'):
        (tmp_path/name).write_bytes(b'synthetic fixture')
    assert {p.name for p in BUILD.model_payload(tmp_path)}=={'model.bin','config.json','tokenizer.json'}


def test_historical_report_runtime_and_official_catalog_are_bundled():
    spec=(ROOT/'packaging/windows/MRS.spec').read_text()
    assert "'pptx'" in spec and "'app/config/bradescard_20261219_catalog.json'" in spec
    locks=(ROOT/'packaging/windows/requirements-win64.lock').read_text()
    assert 'python-pptx==1.0.2' in locks
    from tools.check_startup_environment import COMPONENTS
    assert ('pptx','python-pptx') in COMPONENTS
