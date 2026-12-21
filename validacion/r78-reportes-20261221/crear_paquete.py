"""Source update of the existing MRS application, never an installer."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent
PREFIX='proyecto/MRS_Speech_Analytics_v3.6.19_Revision/'
sys.path.insert(0,str(ROOT/PREFIX))
sys.path.insert(0,str(HERE))
from actualizar import REPORT_FILES


def build(output,revision='HEAD',base='0c03f6a'):
    from app.services.application_identity import package_record
    def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT)
    commit=git('rev-parse',revision).decode().strip()
    names=git('ls-tree','-r','--name-only',commit,'--',PREFIX+'app',PREFIX+'main.py',PREFIX+'mrs_runtime.py').decode().splitlines()
    content={};hashes={}
    for full in names:
        relative=full[len(PREFIX):]
        if Path(relative).suffix not in {'.py','.json','.yaml','.yml','.png','.ico','.txt'} or '/resources/models/' in relative:continue
        raw=git('show',commit+':'+full);content['codigo/'+relative]=raw
        if Path(relative).suffix in {'.py','.json','.yaml','.yml'}:
            hashes[relative]=hashlib.sha256(raw.replace(b'\r\n',b'\n')).hexdigest()
    version_source=content['codigo/app/config/release.py'].decode('utf-8')
    import ast
    version=next(ast.literal_eval(n.value) for n in ast.parse(version_source).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='APP_VERSION' for t in n.targets))
    branch=git('rev-parse','--abbrev-ref','HEAD').decode().strip()
    record=package_record(commit,branch,version,hashes)
    changes=git('diff','--name-only',base,commit,'--',PREFIX+'app').decode().splitlines()
    updates=[p[len(PREFIX):] for p in changes if p[len(PREFIX):] in hashes]
    if set(updates)-REPORT_FILES:raise ValueError('Cambios fuera del alcance de Reportes/identidad; revise la rama antes de empaquetar')
    manifest={'schema':'mrs-r78-source-report-update-1','source_files':hashes,'updated_files':updates,'application_identity':record,'base_commit':git('rev-parse',base).decode().strip()}
    content['ACTUALIZACION.json']=json.dumps(manifest,ensure_ascii=False,indent=2).encode()
    for name in ('actualizar.py','ACTUALIZAR_CARPETA_PRUEBAS.cmd','LEEME_WINDOWS11.md'):
        raw=(HERE/name).read_bytes()
        if name.endswith('.cmd'):raw=raw.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
        content[name]=raw
    content['PAQUETE_SHA256.json']=json.dumps({p:hashlib.sha256(b).hexdigest() for p,b in content.items()},indent=2).encode()
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'x',zipfile.ZIP_DEFLATED) as archive:
        for name,raw in sorted(content.items()):archive.writestr(name,raw)
    with zipfile.ZipFile(output) as archive:
        assert archive.testzip() is None
        assert all(hashlib.sha256(archive.read(p)).hexdigest()==h for p,h in json.loads(archive.read('PAQUETE_SHA256.json')).items())
    sha=hashlib.sha256(output.read_bytes()).hexdigest();output.with_suffix('.zip.sha256').write_text(sha+'  '+output.name+'\n')
    return {'file':str(output),'bytes':output.stat().st_size,'sha256':sha,'commit':commit,'updated_files':updates,'installer':False,'models_included':False}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--revision',default='HEAD');a=p.parse_args()
    print(json.dumps(build(a.output,a.revision),ensure_ascii=False,indent=2))
