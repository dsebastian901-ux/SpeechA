"""Packaging accepts the real offline importer schema, not invented metadata."""
from datetime import datetime, timezone
from pathlib import Path
import importlib.util
import json
import pytest
from app.services import local_model_catalog as M
from test_medium_integration import binary_model

ROOT=Path(__file__).resolve().parents[3]
SPEC=importlib.util.spec_from_file_location('r74_model_package',ROOT/'packaging/windows/build_support.py')
BUILD=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(BUILD)


def models(tmp_path):
    for name,layers,hidden in [('small',12,768),('medium',24,1024)]:
        folder=tmp_path/name;folder.mkdir();binary_model(folder/'model.bin',layers,hidden)
        (folder/'config.json').write_text('{}');(folder/'tokenizer.json').write_text('{}')
        (folder/M.MANIFEST).write_text(json.dumps({'schema':1,'model_name':name,
            'architecture':M.inspect_model(folder,name),
            'files_sha256':{f:M.sha256(folder/f)for f in M.FILES},
            'installed_at':datetime.now(timezone.utc).isoformat(),'source':'LOCAL_FOLDER','network_used':False}))


def test_offline_importer_manifest_is_accepted_without_dropping_integrity(tmp_path):
    models(tmp_path)
    checked=BUILD.check_models(tmp_path)
    assert set(checked)=={'small','medium'}
    (tmp_path/'medium/model.bin').write_bytes(b'changed')
    with pytest.raises(ValueError):BUILD.check_models(tmp_path)


@pytest.mark.parametrize('extra', [{'network_used':True},{'network_used':0},{'network_used':None},
    {'private_customer_data':'must not enter the package'}])
def test_network_or_unknown_metadata_is_rejected(tmp_path,extra):
    models(tmp_path);file=tmp_path/'medium'/M.MANIFEST;data=json.loads(file.read_text());data.update(extra)
    file.write_text(json.dumps(data))
    with pytest.raises(ValueError,match='metadatos'):BUILD.check_models(tmp_path)
