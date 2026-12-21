"""Transactional source update: never replaces models, rubric or checkpoints."""
import hashlib
import importlib.util
import json
from pathlib import Path
import pytest
from app.services.application_identity import package_record,current
from app.config.release import APP_VERSION

ROOT=Path(__file__).resolve().parents[3]
spec=importlib.util.spec_from_file_location('report_updater',ROOT/'validacion/r78-reportes-20261221/actualizar.py')
U=importlib.util.module_from_spec(spec);spec.loader.exec_module(U)


def files(tmp):
    package=tmp/'package';destination=tmp/'test_app';package.mkdir();destination.mkdir()
    values={'main.py':b'pass\n','app/services/analytics_service.py':b'NORMATIVE=1\n','app/services/historical_report_service.py':b'VALUE=2\n'}
    for relative,data in values.items():
        path=package/'codigo'/relative;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
        path=destination/relative;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'VALUE=1\n' if relative.endswith('historical_report_service.py') else data)
    expected={r:hashlib.sha256(v).hexdigest() for r,v in values.items()}
    record=package_record('c'*40,'codex/r78-pipeline-evidencias',APP_VERSION,expected)
    manifest={'source_files':expected,'updated_files':['app/services/historical_report_service.py'],'application_identity':record}
    (package/'ACTUALIZACION.json').write_text(json.dumps(manifest))
    hashes={p.relative_to(package).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in package.rglob('*') if p.is_file()}
    (package/'PAQUETE_SHA256.json').write_text(json.dumps(hashes))
    (destination/'models').mkdir();(destination/'models/model.bin').write_bytes(b'MODEL_FIXTURE_NOT_REAL_WEIGHTS')
    (destination/'batch_checkpoint.json').write_bytes(b'PRIVATE_CHECKPOINT_FIXTURE')
    return package,destination


def test_update_preserves_models_normative_code_and_private_checkpoint(tmp_path):
    package,destination=files(tmp_path)
    original={p: p.read_bytes() for p in [destination/'models/model.bin',destination/'batch_checkpoint.json',destination/'app/services/analytics_service.py']}
    receipt=U.apply(destination,package)
    assert (destination/'app/services/historical_report_service.py').read_bytes()==b'VALUE=2\n'
    assert all(p.read_bytes()==v for p,v in original.items())
    assert current(destination)['identity_state']=='ARCHIVOS DE PAQUETE VERIFICADOS'
    backup=Path(receipt['backup']);assert (backup/'app/services/historical_report_service.py').read_bytes()==b'VALUE=1\n'


def test_incompatible_rubric_rejected_before_any_write(tmp_path):
    package,destination=files(tmp_path);(destination/'app/services/analytics_service.py').write_bytes(b'LOCAL_RULES_CHANGED\n')
    with pytest.raises(ValueError,match='incompatible'):U.apply(destination,package)
    assert (destination/'app/services/historical_report_service.py').read_bytes()==b'VALUE=1\n'
    assert not list(tmp_path.glob('MRS_respaldo_codigo_*'))


def test_tampered_package_and_path_escape_rejected(tmp_path):
    package,destination=files(tmp_path);(package/'codigo/app/services/historical_report_service.py').write_bytes(b'ALTERED')
    with pytest.raises(ValueError,match='Integridad'):U.apply(destination,package)
    with pytest.raises(ValueError):U.safe(destination,'../outside.py')


def test_rolls_back_code_on_publish_failure(tmp_path,monkeypatch):
    package,destination=files(tmp_path);original=Path.replace
    def fail_identity(self,target):
        if str(target).endswith('application_source_identity.json'):raise OSError('Synthetic interrupted update')
        return original(self,target)
    monkeypatch.setattr(Path,'replace',fail_identity)
    with pytest.raises(OSError):U.apply(destination,package)
    assert (destination/'app/services/historical_report_service.py').read_bytes()==b'VALUE=1\n'
    assert not (destination/'app/resources/application_source_identity.json').exists()
    assert (destination/'batch_checkpoint.json').read_bytes()==b'PRIVATE_CHECKPOINT_FIXTURE'
