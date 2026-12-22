"""Pinned portable rule replay, no installer, weights or customer files."""
from pathlib import Path
import argparse,hashlib,json,subprocess,zipfile
ROOT=Path(__file__).resolve().parents[2]
PREFIX='proyecto/MRS_Speech_Analytics_v3.6.19_Revision/'
BASE='6ce4effe19b7c847233ccdc80b0bab8f03fcb85e'
R77='0eef59c3c77c9a94691add8e0dbee43efcadf4aa'


def build(output,revision):
    git=lambda *a:subprocess.check_output(['git',*a],cwd=ROOT)
    commit=git('rev-parse',revision).decode().strip();values={};versions={'r77':R77,'r78':BASE,'r79':commit}
    for version,rev in versions.items():
        for path in git('ls-tree','-r','--name-only',rev,'--',PREFIX+'app').decode().splitlines():
            if '/resources/models/' in path:continue
            if Path(path).suffix in {'.py','.json','.yaml','.yml','.png','.ico','.txt'}:
                values['engines/'+version+'/'+path[len(PREFIX):]]=git('show',rev+':'+path)
    for name in ('validar_focal_r79.py','INICIAR_REANALISIS_R79.cmd','AUTORIZAR_REANALISIS_R79.cmd','LEEME.md','INFORME.md'):
        values[name]=git('show',commit+':validacion/r79-integracion-normativa-rendimiento/'+name)
    values['identidad_real01.py']=git('show',commit+':validacion/r78-validacion-portable/identidad_real01.py')
    values['.gitignore']=b'EJECUCIONES/\n*.local.json\nAUTORIZACION_R79.json\n'
    for name in values:
        if name.endswith('.cmd'):values[name]=values[name].replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
    m={'schema':'mrs-r79-focal-replay-1','versions':versions,'branch':'codex/r79-integracion-normativa-rendimiento',
        'package_version':'r79-focal-1','asr_reexecuted':False,'production_authorized':False,
        'models_modified':False,'installer':False,'operational_closure':False,
        'files':{n:hashlib.sha256(raw).hexdigest() for n,raw in values.items()}}
    values['PAQUETE.json']=json.dumps(m,ensure_ascii=False,indent=2).encode()
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'x',zipfile.ZIP_DEFLATED) as z:
        for n,raw in sorted(values.items()):z.writestr(n,raw)
    with zipfile.ZipFile(output) as z:
        assert z.testzip() is None and all(hashlib.sha256(z.read(n)).hexdigest()==h for n,h in m['files'].items())
    sha=hashlib.sha256(output.read_bytes()).hexdigest();output.with_suffix('.zip.sha256').write_text(sha+'  '+output.name+'\n')
    return {'file':str(output),'bytes':output.stat().st_size,'sha256':sha,'versions':versions,'operational_closure':False}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--revision',default='HEAD');p.add_argument('--output',required=True,type=Path);a=p.parse_args();print(json.dumps(build(a.output,a.revision),indent=2))
