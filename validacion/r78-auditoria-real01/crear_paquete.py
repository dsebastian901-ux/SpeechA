"""Paquete único fijado a un commit; sin modelos, datos, venv ni instalador."""
from pathlib import Path
import argparse,hashlib,json,subprocess,zipfile
ROOT=Path(__file__).resolve().parents[2]
PREFIX='proyecto/MRS_Speech_Analytics_v3.6.19_Revision/'

def build(output,revision='HEAD',resultados=None):
    git=lambda *a:subprocess.check_output(['git',*a],cwd=ROOT)
    commit=git('rev-parse',revision).decode().strip();values={}
    for version,rev in [('r78',commit),('r77','0eef59c')]:
        for full in git('ls-tree','-r','--name-only',rev,'--',PREFIX+'app').decode().splitlines():
            name=full[len(PREFIX):]
            if '/resources/models/' in name:continue
            if Path(name).suffix not in {'.py','.json','.yaml','.yml','.png','.ico','.txt'}:continue
            values['engines/'+version+'/'+name]=git('show',rev+':'+full)
    for full in git('ls-tree','-r','--name-only',commit,'--','validacion/r78-validacion-portable').decode().splitlines():
        if Path(full).suffix in {'.py','.cmd','.json'}:values[Path(full).name]=git('show',commit+':'+full)
    for name in ('validar.py','baseline.py','REFERENCIAS_WHISPER.json'):
        values[name]=git('show',commit+':validacion/r78-windows11/'+name)
    values['.gitignore']=git('show',commit+':validacion/r78-validacion-portable/.gitignore')
    values['INFORME_AUDITORIA.md']=git('show',commit+':validacion/r78-auditoria-real01/INFORME.md')
    values['LEEME.md']=git('show',commit+':validacion/r78-auditoria-real01/LEEME.md')
    for name in list(values):
        if name.endswith('.cmd'):values[name]=values[name].replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
    if resultados:
        evidence=json.loads(Path(resultados).read_text(encoding='utf-8'))
        if evidence['codigo_validado']!=commit:raise ValueError('Resultados ajenos al commit empaquetado')
        values['PRUEBAS_DEL_CODIGO.json']=json.dumps(evidence,ensure_ascii=False,indent=2).encode()
    manifest={'schema':'mrs-r78-windows-pilot-1','package_version':'r78-auditoria-real01-2',
        'versions':{'r78':commit,'r77':git('rev-parse','0eef59c').decode().strip()},
        'reference_commit':git('rev-parse','4bee4ce').decode().strip(),
        'installer':False,'models_included':False,'customer_data_included':False,'operational_closure':False,
        'files':{n:hashlib.sha256(raw).hexdigest() for n,raw in values.items()}}
    values['PAQUETE.json']=json.dumps(manifest,ensure_ascii=False,indent=2).encode()
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'x',zipfile.ZIP_DEFLATED) as z:
        for name,raw in sorted(values.items()):z.writestr(name,raw)
    with zipfile.ZipFile(output) as z:
        assert z.testzip() is None
        assert all(hashlib.sha256(z.read(n)).hexdigest()==h for n,h in manifest['files'].items())
    digest=hashlib.sha256(output.read_bytes()).hexdigest();output.with_suffix('.zip.sha256').write_text(digest+'  '+output.name+'\n')
    return {'archivo':str(output),'bytes':output.stat().st_size,'sha256':digest,'commit':commit,'cierre_operativo':False}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--revision',default='HEAD');p.add_argument('--resultados',type=Path);a=p.parse_args();print(json.dumps(build(a.output,a.revision,a.resultados),indent=2))
