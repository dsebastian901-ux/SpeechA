"""Source/build identity, not a claim of native Windows acceptance."""
import json
from pathlib import Path
import subprocess
import pytest
from app.services import application_identity as I
from app.config.release import APP_VERSION


def test_pinned_package_identity_without_git_and_tampered_sources_rejected(tmp_path,monkeypatch):
    root=tmp_path/'application';(root/'app/resources').mkdir(parents=True)
    code=root/'app/example.py';code.write_text('value=1\n')
    record=I.package_record('a'*40,'codex/r78-pipeline-evidencias',APP_VERSION,I.source_files(root))
    path=root/'app/resources/application_source_identity.json';path.write_text(json.dumps(record))
    monkeypatch.setattr(I.subprocess,'check_output',lambda *a,**k:(_ for _ in ()).throw(OSError('No Git')))
    identity=I.current(root);assert identity['commit']=='a'*40
    assert identity['identity_state']=='ARCHIVOS DE PAQUETE VERIFICADOS'
    code.write_text('value=2\n')
    assert I.current(root)['commit'] is None


def test_git_dirty_source_reports_base_commit_not_verified_executed_commit(tmp_path):
    root=tmp_path/'source';(root/'app').mkdir(parents=True);code=root/'app/sample.py';code.write_text('value=1\n')
    def git(*args):return subprocess.check_output(['git',*args],cwd=root,stderr=subprocess.DEVNULL)
    git('init','-q');git('add','app/sample.py');git('-c','user.name=TEST_ONLY','-c','user.email=test@example.invalid','commit','-qm','Synthetic identity fixture')
    assert I.current(root)['identity_state']=='FUENTES GIT VERIFICADAS'
    code.write_text('value=2\n');dirty=I.current(root)
    assert dirty['identity_state']=='FUENTES MODIFICADAS; COMMIT BASE'
    assert 'base ' in I.display(dirty)


def test_frozen_build_uses_checked_identity_and_rejects_commit_tampering(tmp_path,monkeypatch):
    from app.services.batch_runtime_state import digest
    root=tmp_path/'frozen';(root/'app/resources').mkdir(parents=True)
    record=I.package_record('b'*40,'codex/r78-pipeline-evidencias',APP_VERSION,{'app/code.py':'c'*64})
    files={'config/release.py':'d'*64}
    manifest={'schema':1,'manifest_digest':digest(files),'files_sha256':files,'application_identity':record}
    path=root/'app/resources/engine_source_manifest.json';path.write_text(json.dumps(manifest))
    monkeypatch.setattr(I.sys,'frozen',True,raising=False)
    assert I.current(root)['identity_state']=='MANIFIESTO DE COMPILACIÓN VERIFICADO'
    manifest['application_identity']['commit']='e'*40;path.write_text(json.dumps(manifest))
    assert I.current(root)['commit'] is None
    assert 'SIN IDENTIDAD' in I.current(root)['identity_state']


def test_source_identity_changes_with_ui_source_not_only_rubric(tmp_path):
    (tmp_path/'app/ui').mkdir(parents=True);p=tmp_path/'app/ui/view.py';p.write_text('theme="white"\n')
    one=I.digest(I.source_files(tmp_path));p.write_text('theme="purple"\n')
    assert one!=I.digest(I.source_files(tmp_path))
