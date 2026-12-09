"""Installed update/offline state tests; no customer accounts or recordings."""
import hashlib
import json
from pathlib import Path
import sys
import tracemalloc
import pytest
from app.config import runtime_paths as R
from app.services.settings_service import SettingsService as S
from app.services.local_io import file_sha256


def test_source_and_frozen_paths_survive_new_program_directory(tmp_path, monkeypatch):
    monkeypatch.delenv('MRS_DATA_DIR', raising=False)
    monkeypatch.delenv('MRS_LEGACY_DIR', raising=False)
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path/'profile'))
    monkeypatch.setattr(sys, 'frozen', False, raising=False)
    assert R.writable_roots(tmp_path/'source')[0] == tmp_path/'source/data'
    monkeypatch.setattr(sys, 'frozen', True)
    monkeypatch.setattr(sys, 'executable', str(tmp_path/'install-v1/MRS.exe'))
    before=R.writable_roots(tmp_path/'install-v1/_internal')
    monkeypatch.setattr(sys, 'executable', str(tmp_path/'install-v2/MRS.exe'))
    assert R.writable_roots(tmp_path/'install-v2/_internal') == before
    assert before[0] == tmp_path/'profile/MRS_Speech_Analytics/data'


def test_update_copies_legacy_without_replacing_settings_projects_or_models(tmp_path, monkeypatch):
    old=tmp_path/'old';target=tmp_path/'profile/data'
    for root,value in [(old/'data','legacy'),(target,'installed')]:
        (root/'models/small').mkdir(parents=True)
        (root/'app_settings.json').write_text(value)
        (root/'models/small/model.bin').write_text(value)
    (old/'data/projects/p1').mkdir(parents=True)
    (old/'data/projects/p1/batch_checkpoint.json').write_text('{"items":[]}')
    (old/'reports').mkdir();(old/'reports/history.xlsx').write_bytes(b'preserved fixture')
    monkeypatch.setenv('MRS_DATA_DIR', str(target));monkeypatch.setenv('MRS_LEGACY_DIR', str(old))
    monkeypatch.setattr(sys,'frozen',True,raising=False)
    R.writable_roots(tmp_path/'new/_internal');R.writable_roots(tmp_path/'new/_internal')
    assert (target/'app_settings.json').read_text()=='installed'
    assert (target/'models/small/model.bin').read_text()=='installed'
    assert (target/'projects/p1/batch_checkpoint.json').read_bytes()==(old/'data/projects/p1/batch_checkpoint.json').read_bytes()
    assert (target.parent/'reports/history.xlsx').read_bytes()==b'preserved fixture'
    assert (old/'data/app_settings.json').read_text()=='legacy'
    assert not list(target.rglob('.mrs-migrate-*'))


def test_settings_update_retains_unknown_keys_and_bom_preferences(tmp_path,monkeypatch):
    file=tmp_path/'app_settings.json';monkeypatch.setattr(S,'SETTINGS_FILE',file)
    file.write_text('\ufeff'+json.dumps({'whisper_model':'medium','custom_policy':{'keep':True}}),encoding='utf-8')
    assert S.load()['whisper_model']=='medium'
    settings=S.load();settings['whisper_beam_size']=7;S.save(settings)
    result=json.loads(file.read_text());assert result['custom_policy']=={'keep':True}
    assert result['whisper_model']=='medium' and result['whisper_beam_size']==7


def test_interrupted_settings_write_keeps_previous_bytes(tmp_path,monkeypatch):
    import app.services.local_io as L
    file=tmp_path/'app_settings.json';original=b'{"whisper_model":"small"}';file.write_bytes(original)
    monkeypatch.setattr(S,'SETTINGS_FILE',file)
    def failed(*a):raise PermissionError('Simulated replacement failure')
    monkeypatch.setattr(L.os,'replace',failed)
    with pytest.raises(PermissionError):S.save(S.get_defaults())
    assert file.read_bytes()==original
    assert list(tmp_path.iterdir())==[file]


def test_corrupt_settings_are_preserved_for_recovery(tmp_path,monkeypatch):
    file=tmp_path/'app_settings.json';file.write_bytes(b'{interrupted')
    monkeypatch.setattr(S,'SETTINGS_FILE',file)
    with pytest.raises(json.JSONDecodeError):S.save(S.get_defaults())
    assert file.read_bytes()==b'{interrupted'


def test_rule_migration_keeps_literals_without_executing_legacy_code(tmp_path):
    source=tmp_path/'approval_rules.py';target=tmp_path/'data/approval_rules.json'
    source.write_text('raise RuntimeError("must not execute")\nMIN_APPROVAL_DURATION_SECONDS=45\nMAX_APPROVAL_DURATION_SECONDS=None\nMAX_DURATION_ACTION="REVISAR"\n')
    R.migrate_approval_rules(source,target)
    assert json.loads(target.read_text())['MIN_APPROVAL_DURATION_SECONDS']==45
    source.write_text('MIN_APPROVAL_DURATION_SECONDS=10\n');R.migrate_approval_rules(source,target)
    assert json.loads(target.read_text())['MIN_APPROVAL_DURATION_SECONDS']==45


def test_streaming_audio_digest_does_not_allocate_whole_recording(tmp_path):
    file=tmp_path/'long-audio.fixture';block=b'x'*1024*1024
    with file.open('wb')as out:
        for _ in range(16):out.write(block)
    expected=hashlib.sha256(block*16).hexdigest()
    tracemalloc.start()
    try:
        assert file_sha256(file)==expected
        peak=tracemalloc.get_traced_memory()[1]
    finally:tracemalloc.stop()
    assert peak<3*1024*1024


def test_existing_signed_credentials_and_individual_permissions_survive_update(tmp_path,monkeypatch):
    from app.services.access_service import AccessStore
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path/'profile'))
    store=AccessStore();store.initialize('Local-fixture-password-72!')
    store.create_operator('OPERADOR PRUEBA','Operator-fixture-72!',permissions=['reports'])
    files={p.name:p.read_bytes()for p in store.directory.iterdir()if p.is_file()}
    monkeypatch.setattr(sys,'frozen',True,raising=False)
    monkeypatch.setattr(sys,'executable',str(tmp_path/'install-v2/MRS.exe'))
    monkeypatch.delenv('MRS_DATA_DIR',raising=False);monkeypatch.delenv('MRS_LEGACY_DIR',raising=False)
    R.writable_roots(tmp_path/'install-v2/_internal')
    updated=AccessStore();updated.login('OPERADOR PRUEBA','Operator-fixture-72!')
    assert updated.allowed('reports') and not updated.allowed('users') and not updated.allowed('batch')
    assert files=={p.name:p.read_bytes()for p in updated.directory.iterdir()if p.is_file()}


def test_existing_model_directory_is_not_mixed_with_missing_files_from_legacy(tmp_path):
    old=tmp_path/'old';target=tmp_path/'current'
    (old/'models/medium').mkdir(parents=True);(target/'models/medium').mkdir(parents=True)
    (old/'models/medium/config.json').write_text('old revision configuration')
    (old/'models/medium/model.bin').write_bytes(b'old weights')
    (target/'models/medium/model.bin').write_bytes(b'current weights')
    R.migrate_legacy(old,target)
    assert not(target/'models/medium/config.json').exists()
    assert(target/'models/medium/model.bin').read_bytes()==b'current weights'


def test_completed_migration_does_not_restore_a_project_intentionally_deleted_later(tmp_path,monkeypatch):
    old=tmp_path/'old';target=tmp_path/'profile/data';(old/'data/projects').mkdir(parents=True)
    (old/'data/projects/p1.json').write_text('preserved original')
    monkeypatch.setenv('MRS_DATA_DIR',str(target));monkeypatch.setenv('MRS_LEGACY_DIR',str(old))
    monkeypatch.setattr(sys,'frozen',True,raising=False)
    R.writable_roots(tmp_path/'installed');(target/'projects/p1.json').unlink()
    R.writable_roots(tmp_path/'installed')
    assert not(target/'projects/p1.json').exists()
    assert(old/'data/projects/p1.json').read_text()=='preserved original'


def test_nested_migration_destination_cannot_recopy_itself(tmp_path):
    (tmp_path/'file').write_text('original')
    with pytest.raises(ValueError,match='dentro del origen'):R.migrate_legacy(tmp_path,tmp_path/'nested')
    assert not(tmp_path/'nested').exists()


def test_legacy_repository_root_finds_its_original_application_data(tmp_path,monkeypatch):
    repo=tmp_path/'old repository';app=repo/'proyecto/MRS_Speech_Analytics_v3.6.19_Revision'
    (app/'data').mkdir(parents=True);(app/'data/app_settings.json').write_text('{"whisper_model":"medium"}')
    target=tmp_path/'profile/data';monkeypatch.setenv('MRS_DATA_DIR',str(target));monkeypatch.setenv('MRS_LEGACY_DIR',str(repo))
    monkeypatch.setattr(sys,'frozen',True,raising=False)
    R.writable_roots(tmp_path/'new')
    assert(target/'app_settings.json').read_bytes()==(app/'data/app_settings.json').read_bytes()


def test_explicit_unrecognized_legacy_path_is_not_reported_as_migrated(tmp_path,monkeypatch):
    monkeypatch.setenv('MRS_DATA_DIR',str(tmp_path/'profile/data'));monkeypatch.setenv('MRS_LEGACY_DIR',str(tmp_path/'wrong'))
    monkeypatch.setattr(sys,'frozen',True,raising=False)
    with pytest.raises(ValueError,match='instalación anterior'):R.writable_roots(tmp_path/'new')
    assert not(tmp_path/'profile/data/.legacy_migrations_v1.json').exists()
