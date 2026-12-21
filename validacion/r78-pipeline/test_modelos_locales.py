"""File/loader contracts only; no model inference or semantic accuracy fixtures."""
import hashlib
import importlib.util
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('modelos_locales',HERE/'modelos_locales.py')
M=importlib.util.module_from_spec(spec);spec.loader.exec_module(M)


def test_missing_npz_is_optional_and_missing_runtime_files_are_explicit(tmp_path):
    root=tmp_path/'models';(root/'mini').mkdir(parents=True)
    # Deliberately incomplete file contract; no generated or substituted weights.
    config={'hidden_size':384}
    (root/'mini/config.json').write_text(json.dumps(config))
    report=M.inspect(root,probe=True)
    assert M.STATE not in report['blocked_files']
    assert report['optional_state_warnings']==[M.STATE]
    assert not report['probe_executed']
    assert 'mini/tokenizer.json' in report['blocked_files']
    assert 'mini/model_quint8_avx2.onnx' in report['blocked_files']
    assert not report['training_performed'] and not report['downloads_performed']


def test_two_byte_tokenizer_fixture_cannot_pass_as_real_minilm(tmp_path):
    (tmp_path/'mini').mkdir();p=tmp_path/'mini/tokenizer.json';p.write_text('{}')
    before=hashlib.sha256(p.read_bytes()).hexdigest()
    report=M.inspect(tmp_path)
    row=next(r for r in report['files'] if r['file']=='mini/tokenizer.json')
    assert row['status']=='IDENTITY_MISMATCH'
    assert p.read_text()=='{}' and hashlib.sha256(p.read_bytes()).hexdigest()==before


def test_private_directory_and_external_model_directory_resolve_identically(tmp_path):
    models=tmp_path/'private/models';models.mkdir(parents=True)
    assert M.model_root(tmp_path/'private')==models
    assert M.model_root(models)==models


def test_version_without_onnx_identity_is_rejected(tmp_path):
    folder=tmp_path/'incremental/real01';folder.mkdir(parents=True)
    (folder/'version.json').write_text('{}')
    report=M.inspect(tmp_path)
    row=next(r for r in report['files'] if r['file']=='incremental/real01/version.json')
    assert row['status']=='INVALID_VERSION_METADATA'
    assert not report['probe_executed']
