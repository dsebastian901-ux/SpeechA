"""Build a source-only pilot ZIP, not an installed/frozen MRS distribution."""
from pathlib import Path
import argparse,hashlib,json,subprocess,zipfile

REPO=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
PREFIX='proyecto/MRS_Speech_Analytics_v3.6.19_Revision/'
VERSIONS={'r77':'0eef59c','r78':'ad0643e'}


def build(output):
    output=Path(output).resolve()
    if output.exists():raise FileExistsError(output)
    values={};versions={}
    for name,revision in VERSIONS.items():
        revision=subprocess.check_output(['git','rev-parse',revision],cwd=REPO,text=True).strip();versions[name]=revision
        paths=subprocess.check_output(['git','ls-tree','-r','--name-only',revision,'--',PREFIX+'app'],cwd=REPO,text=True).splitlines()
        for p in paths:
            # No trained files, datasets, previous state, GUI user data or caches.
            if Path(p).suffix.lower() not in {'.py','.json','.txt','.ico','.png','.yaml','.yml'}:continue
            if '/resources/models/' in p:raise ValueError('Unexpected embedded models')
            values[f'engines/{name}/'+p[len(PREFIX):]]=subprocess.check_output(['git','show',revision+':'+p],cwd=REPO)
    for name in ('validar.py','INICIAR_VALIDACION.cmd','LEEME.md','.gitignore','VALIDACION_PREPARACION.json','baseline.py','REGISTRAR_BASELINE.cmd','BASELINE_OPERATIVO.md','REFERENCIAS_WHISPER.json','bradescard_policy_history.example.json','POLITICA_BRADESCARD.md','diagnosticar.py','REPORTES_HISTORICOS.md'):
        data=(HERE/name).read_bytes()
        if name.endswith('.cmd'):data=data.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
        values[name]=data
    values['DEPENDENCIAS_REFERENCIA.txt']=(REPO/'packaging/windows/requirements-win64.lock').read_bytes()+b'\nnumpy\n'
    # Dependency references are informational; nothing invokes pip/install.
    manifest={'schema':'mrs-r78-windows-pilot-1','versions':versions,
        'installer':False,'models_included':False,'customer_data_included':False,
        'files':{name:hashlib.sha256(data).hexdigest() for name,data in values.items()}}
    values['PAQUETE.json']=(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n').encode()
    with zipfile.ZipFile(output,'x',zipfile.ZIP_DEFLATED) as z:
        for name,data in sorted(values.items()):z.writestr(name,data)
    with zipfile.ZipFile(output) as z:
        assert z.testzip() is None
        for name,digest in manifest['files'].items():assert hashlib.sha256(z.read(name)).hexdigest()==digest
    digest=hashlib.sha256(output.read_bytes()).hexdigest()
    output.with_suffix('.zip.sha256').write_text(digest+'  '+output.name+'\n')
    return {'file':str(output),'bytes':output.stat().st_size,'sha256':digest,'entries':len(values),'versions':versions}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    print(json.dumps(build(p.parse_args().output),indent=2))
