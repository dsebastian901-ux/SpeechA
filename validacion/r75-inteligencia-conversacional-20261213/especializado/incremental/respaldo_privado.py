"""Private complete stage backups. No network and no model training."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile


def fingerprint(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def sync_code(root):
    repo=Path(__file__).resolve().parents[4]
    try:
        names=subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard'],
                                      cwd=repo,text=True,stderr=subprocess.DEVNULL).splitlines()
        commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()
        (root/'SOURCE_COMMIT.txt').write_text(commit+'\n',encoding='utf8')
    except subprocess.CalledProcessError:
        # Exported private backups deliberately have no .git directory. Their
        # exact source files remain covered by the backup manifest's hashes.
        if not (root/'SOURCE_COMMIT.txt').is_file():
            raise ValueError('Falta procedencia del código restaurado')
        names=[str(p.relative_to(repo)) for p in repo.rglob('*') if p.is_file()]
    for name in names:
        p=Path(name)
        if (p.parts[0]=='proyecto' or str(p).startswith('validacion/r75-inteligencia-conversacional-20261213') or
                name in ['AGENTS.md','README.md','.gitignore']) and p.suffix in {'.py','.json','.jsonl','.txt','.md','.csv'}:
            target=root/'code'/p
            target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            if (repo/p).resolve()!=target.resolve():
                shutil.copyfile(repo/p,target)
    env=subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True) if (
        subprocess.run([sys.executable,'-c','import pip'],capture_output=True).returncode==0) else subprocess.check_output(
        ['uv','pip','freeze','--python',sys.executable],text=True,env=dict(os.environ,UV_CACHE_DIR='/workspace/.cache/uv'))
    (root/'requirements-restauracion.lock').write_text(env,encoding='utf8')
    (root/'RESTAURAR.txt').write_text('CONFIDENCIAL. No subir a GitHub.\nPython 3.12 Linux x64.\n'
        'Crear un venv e instalar requirements-restauracion.lock (wheelhouse cuando esté disponible).\n'
        'Código en code/. Modelos en models/. Corpus y procedencia en corpus/.\n'
        'Pesos reconstruidos: no son una copia acreditada de los originales.\n'
        'Las muestras históricas no acreditan independencia de inspecciones anteriores.\n'
        'Verificar MANIFEST_BACKUP.json y restauracion_final.json antes de continuar.\n',encoding='utf8')


def backup(root,out,stage):
    root,out=Path(root).resolve(),Path(out).resolve()
    if root in out.parents or out.exists():
        raise ValueError('Respaldo nuevo fuera del directorio de trabajo obligatorio')
    sync_code(root)
    files=[]
    for p in sorted(root.rglob('*')):
        rel=p.relative_to(root)
        if rel==Path('MANIFEST_BACKUP.json'):
            continue  # A restored manifest describes the previous archive, not a payload file.
        if any(x in {'cache','__pycache__','restauraciones','venv'} or x.startswith('.venv') for x in rel.parts):
            continue
        if p.is_symlink():
            raise ValueError('No respaldar enlaces indirectos')
        if not p.is_file():
            continue
        if p.name=='training.jsonl' and 'annotations' in rel.parts and not (p.parent/'summary.json').exists():
            continue  # Do not snapshot an incomplete, concurrently written annotation stage.
        files.append(p)
    manifest=dict(schema='mrs-r75-private-backup-1',stage=stage,original_weights_reproduced=False,
        source_commit=(root/'SOURCE_COMMIT.txt').read_text().strip(),
        files={str(p.relative_to(root)):dict(bytes=p.stat().st_size,sha256=fingerprint(p)) for p in files})
    out.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    tmp=out.with_suffix('.part')
    with zipfile.ZipFile(tmp,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        for p in files:
            z.write(p,str(p.relative_to(root)))
        z.writestr('MANIFEST_BACKUP.json',json.dumps(manifest,indent=2))
    verify(tmp)
    os.replace(tmp,out)
    os.chmod(out,0o600)
    report=dict(stage=stage,file=out.name,bytes=out.stat().st_size,sha256=fingerprint(out),
                files=len(files),zip_and_hashes_verified=True)
    out.with_suffix('.verification.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    return report


def verify(archive,destination=None):
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:
            raise ValueError('ZIP dañado')
        spec=json.loads(z.read('MANIFEST_BACKUP.json'))
        expected=set(spec['files'])|{'MANIFEST_BACKUP.json'}
        if set(z.namelist())!=expected or len(z.namelist())!=len(expected):
            raise ValueError('Inventario del respaldo incorrecto')
        for name,meta in spec['files'].items():
            rel=Path(name)
            if rel.is_absolute() or '..' in rel.parts:
                raise ValueError('Ruta del respaldo no permitida')
            with z.open(name) as f:
                actual=hashlib.file_digest(f,'sha256').hexdigest()
            if actual!=meta['sha256'] or z.getinfo(name).file_size!=meta['bytes']:
                raise ValueError('Archivo alterado: '+name)
        if destination:
            destination=Path(destination)
            destination.mkdir(mode=0o700,parents=True,exist_ok=False)
            z.extractall(destination)
            for name,meta in spec['files'].items():
                if fingerprint(destination/name)!=meta['sha256']:
                    raise ValueError('Restauración incorrecta')
            if not (destination/'SOURCE_COMMIT.txt').exists():
                (destination/'SOURCE_COMMIT.txt').write_text(spec.get('source_commit','UNKNOWN')+'\n',encoding='utf8')
    return spec


if __name__=='__main__':
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest='command',required=True)
    b=sub.add_parser('backup')
    b.add_argument('root',type=Path)
    b.add_argument('out',type=Path)
    b.add_argument('stage')
    v=sub.add_parser('verify')
    v.add_argument('archive',type=Path)
    v.add_argument('--destination',type=Path)
    args=vars(p.parse_args()); command=args.pop('command')
    result=backup(**args) if command=='backup' else verify(**args)
    print(json.dumps(result if command=='backup' else dict(files=len(result['files']),verified=True),indent=2))
