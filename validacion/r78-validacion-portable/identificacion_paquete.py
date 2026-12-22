"""Integridad local del paquete y auditoría retrospectiva sin Internet."""
from pathlib import Path
import hashlib,json,subprocess,zipfile

ROOT=Path(__file__).resolve().parent

def sha(raw):return hashlib.sha256(raw).hexdigest()

def verificar():
    p=ROOT/'PAQUETE.json'
    if not p.is_file():
        try:
            commit=subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],stderr=subprocess.DEVNULL).decode().strip()
        except (OSError,subprocess.SubprocessError):commit=None
        return {'estado':'FUENTES_DE_DESARROLLO_NO_PAQUETE','commit':commit,'version':'r78-auditoria-real01','cierre_operativo':False}
    manifest=json.loads(p.read_text(encoding='utf-8'))
    for rel,digest in manifest['files'].items():
        path=ROOT/rel
        if Path(rel).is_absolute() or '..' in Path(rel).parts or not path.resolve().is_relative_to(ROOT.resolve()) or path.is_symlink() or not path.is_file() or sha(path.read_bytes())!=digest:raise ValueError('PAQUETE_MEZCLADO_O_ALTERADO: '+rel)
    return {'estado':'PAQUETE_VERIFICADO','commit':manifest['versions']['r78'],'version':manifest.get('package_version'),'referencia':manifest.get('reference_commit'),'cierre_operativo':False}

def anunciar():
    info=verificar();print('MRS '+str(info['version'])+' | commit '+str(info['commit'])+' | '+info['estado'],flush=True);return info


def auditar_anterior(root):
    baseline=json.loads((ROOT/'REFERENCIA_4bee4ce.json').read_text())
    motor=json.loads((ROOT/'REFERENCIA_MOTOR_4bee4ce.json').read_text())
    root=Path(root);files={}
    def relevant(name):return Path(name).name in baseline or Path(name).name=='PAQUETE.json' or ('app/' in name.replace('\\','/') and not '/r77/' in name.replace('\\','/'))
    if root.is_file() and zipfile.is_zipfile(root):
        with zipfile.ZipFile(root) as z:
            for name in z.namelist():
                if relevant(name) and not name.endswith("/"):
                    if z.getinfo(name).file_size>8*1024*1024:raise ValueError("Archivo de código demasiado grande")
                    files[name]=z.read(name)
    elif root.is_dir():
        for pattern in (*baseline,"PAQUETE.json","*.py","*.yaml","*.yml","*.json"):
            for p in root.rglob(pattern):
                if p.is_file() and relevant(str(p.relative_to(root)).replace('\\','/')) and not p.is_symlink() and not any(x in p.parts for x in ('.venv','venv','site-packages','.git')):files[str(p.relative_to(root))]=p.read_bytes()
    else:raise ValueError('Seleccione el ZIP o la carpeta del paquete anterior')
    checks={}
    for name,expected in baseline.items():
        found=[{'archivo':n,'sha256_lf':sha(raw.replace(b'\r\n',b'\n'))} for n,raw in files.items() if Path(n).name==name]
        checks[name]={'esperado_4bee4ce':expected,'candidatos':found,'coincide':len(found)==1 and found[0]['sha256_lf']==expected}
    engines={}
    for n,raw in files.items():
        n=n.replace('\\','/')
        if '/r77/' in n:continue
        if 'app/' in n:
            rel='app/'+n.split('app/',1)[1]
            if rel in motor:engines.setdefault(rel,[]).append(sha(raw.replace(b'\r\n',b'\n')))
    motor_ok=all(engines.get(n)==[digest] for n,digest in motor.items())
    declared=[]
    for n,raw in files.items():
        if Path(n).name=='PAQUETE.json':
            try:declared.append(json.loads(raw).get('versions',{}).get('r78'))
            except ValueError:declared.append('MANIFIESTO_ILEGIBLE')
    return {'commit_declarado':declared,'motor_coincide_4bee4ce':motor_ok,'archivos_motor_presentes':len(engines),'archivos_motor_requeridos':len(motor),
        'corresponde_referencia_completa':motor_ok and all(v['coincide'] for v in checks.values()),'referencia':'4bee4ce8b347d4afcec0b41c1e9f54098f72054e' ,'archivos_criticos_coinciden':all(v['coincide'] for v in checks.values()),'alcance':'Solo archivos críticos; sin el paquete original no se acredita su entrega ni ejecución en Windows','archivos':checks,'cierre_operativo':False}

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--anterior');a=p.parse_args()
    print(json.dumps(auditar_anterior(a.anterior or input('Ruta del ZIP/carpeta anterior: ').strip('"')),ensure_ascii=False,indent=2))
