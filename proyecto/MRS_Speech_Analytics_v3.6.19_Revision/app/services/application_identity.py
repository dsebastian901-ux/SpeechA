"""Verifiable running source/build identity, independent of historical results."""
import hashlib
import json
from pathlib import Path
import subprocess
import re
import sys


def source_files(app):
    app=Path(app);result={}
    for p in sorted((app/'app').rglob('*')):
        if p.is_file() and p.suffix in {'.py','.json','.yaml','.yml'} and 'resources/models' not in p.as_posix():
            result[p.relative_to(app).as_posix()]=hashlib.sha256(p.read_bytes().replace(b'\r\n',b'\n')).hexdigest()
    for name in ('main.py','mrs_runtime.py'):
        p=app/name
        if p.is_file():result[name]=hashlib.sha256(p.read_bytes().replace(b'\r\n',b'\n')).hexdigest()
    return result


def digest(files):
    return hashlib.sha256(json.dumps(files,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def current(app=None):
    from app.config.release import APP_VERSION
    root=Path(app) if app else Path(__file__).resolve().parents[2]
    result={'functional_version':APP_VERSION,'commit':None,'branch':None,'state':'DESARROLLO',
        'build_type':'SOURCE','identity_state':'COMMIT NO ACREDITADO','source_fingerprint':None}
    if getattr(sys,'frozen',False):
        result['build_type']='FROZEN'
        try:
            manifest=json.loads((root/'app/resources/engine_source_manifest.json').read_text(encoding='utf-8'))
            from app.services.batch_runtime_state import digest as engine_digest
            files=manifest['files_sha256']
            assert manifest.get('schema')==1 and manifest['manifest_digest']==engine_digest(files)
            record=manifest['application_identity']
            assert record['manifest_digest']==digest(record['source_files'])
            assert record['record_sha256']==digest({k:v for k,v in record.items() if k!='record_sha256'})
            assert re.fullmatch('[0-9a-f]{40}',record.get('commit') or '')
            assert record['functional_version']==APP_VERSION
            result.update({k:record[k] for k in ('commit','branch','source_fingerprint')})
            result['identity_state']='MANIFIESTO DE COMPILACIÓN VERIFICADO'
        except (OSError,ValueError,KeyError,AssertionError,TypeError):
            result['identity_state']='COMPILACIÓN SIN IDENTIDAD COMPLETA ACREDITADA'
        return result
    files=source_files(root);result['source_fingerprint']=digest(files)
    try:
        record=json.loads((root/'app/resources/application_source_identity.json').read_text(encoding='utf-8'))
        actual={k:v for k,v in files.items() if k!='app/resources/application_source_identity.json'}
        assert record['manifest_digest']==digest(record['source_files']) and actual==record['source_files']
        assert record['record_sha256']==digest({k:v for k,v in record.items() if k!='record_sha256'})
        assert record['functional_version']==APP_VERSION and re.fullmatch('[0-9a-f]{40}',record.get('commit') or '')
        result.update(commit=record['commit'],branch=record.get('branch'),build_type='SOURCE_PACKAGE',identity_state='ARCHIVOS DE PAQUETE VERIFICADOS')
        return result
    except (OSError,ValueError,KeyError,TypeError,AssertionError):pass
    try:
        def git(*args):
            return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.DEVNULL,timeout=8).decode('utf-8').strip()
        commit=git('rev-parse','HEAD');branch=git('rev-parse','--abbrev-ref','HEAD')
        # Dirty status is explicit; the base commit is never called the executed commit.
        status=git('status','--porcelain','--untracked-files=all','--','app','main.py','mrs_runtime.py')
        result.update(commit=commit,branch=branch,identity_state='FUENTES GIT VERIFICADAS' if not status else 'FUENTES MODIFICADAS; COMMIT BASE')
    except (OSError,subprocess.SubprocessError,UnicodeError):pass
    return result


def display(identity=None):
    info=current() if identity is None else identity
    commit=info.get('commit');prefix='base ' if 'MODIFICADAS' in info['identity_state'] else ''
    return f"{info['functional_version']} · {prefix}{commit[:10] if commit else 'commit no acreditado'} · {info['state']}"


def build_record(app):
    value=current(app);files=source_files(app)
    if value['identity_state'] not in {'FUENTES GIT VERIFICADAS','ARCHIVOS DE PAQUETE VERIFICADOS'}:value['commit']=None
    return package_record(value['commit'],value['branch'],value['functional_version'],files)


def package_record(commit,branch,version,files):
    record={'commit':commit,'branch':branch,'functional_version':version,'source_files':files,
        'manifest_digest':digest(files),'source_fingerprint':digest(files)}
    record['record_sha256']=digest(record)
    return record
