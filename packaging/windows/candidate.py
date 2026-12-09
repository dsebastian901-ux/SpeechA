"""Create a traceable validation candidate; production release gates stay separate."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import shutil
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED
from build_support import ROOT, APP, engine_manifest, check_candidate_readiness, check_models, distribution_inventory
sys.path.insert(0, str(APP))


def source_files():
    roots = [APP/'app', APP/'tools', APP/'tests', ROOT/'packaging/windows', ROOT/'.github/workflows']
    files = [APP/'main.py', APP/'mrs_runtime.py']
    for root in roots:
        files.extend(p for p in root.rglob('*') if p.is_file() and '__pycache__'not in p.parts
                     and p.suffix in {'.py','.json','.ps1','.spec','.iss','.yml','.lock'})
    return {str(p.relative_to(ROOT)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()for p in sorted(set(files))}


def write_new(path, value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8')as f:json.dump(value,f,indent=2,ensure_ascii=False)


def freeze(path):
    env=dict(os.environ,PYTHONUTF8='1')
    result=subprocess.run([sys.executable,'-m','pytest','--collect-only','-q'],cwd=APP,env=env,text=True,capture_output=True,check=True)
    count=int(re.search(r'(\d+) tests? collected',result.stdout).group(1))
    write_new(path,{'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'source_files':source_files(),'collected_tests':count})


def prepare(frozen, junit, models, manifest, report):
    saved=json.loads(Path(frozen).read_text());assert saved['source_files']==source_files(),'Source changed during regression'
    root=ET.parse(junit).getroot();suites=list(root.iter('testsuite'))
    counts={k:sum(int(s.get(k,'0'))for s in suites)for k in ['tests','failures','errors','skipped']}
    assert counts['tests']==saved['collected_tests']and counts['tests']>0
    assert counts['failures']==counts['errors']==0,'Candidate blocked by regression failures'
    inputs=check_models(models);identity=engine_manifest()
    report_data={'purpose':'PHYSICAL_VALIDATION_CANDIDATE','validation_candidate_requested':True,
        'authorization':'User request dated 2026-12-09: Windows x64 candidate for physical validation; not production',
        'production_ready':False,'operational_acceptance_passed':False,'full_regression_passed':True,
        'engine_fingerprint':identity['engine_fingerprint'],'source_commit':saved['source_commit'],
        'source_files':saved['source_files'],'regression':counts,'models':inputs,
        'open_operational_limitations':['Physical Windows 11 acceptance pending','Independent 22-call acceptance not complete',
            'Discrepant Windows checkpoint and original target22 audio unavailable','Human acoustic adjudication pending']}
    check_candidate_readiness(report_data,identity['engine_fingerprint'])
    write_new(manifest,identity);write_new(report,report_data)


def seal(bundle, report, provenance):
    from app.admin_entry import tool_launchers
    bundle=Path(bundle);data=json.loads(Path(report).read_text())
    manifest=json.loads((bundle/'_internal/app/resources/engine_source_manifest.json').read_text())
    check_candidate_readiness(data,manifest['engine_fingerprint'])
    tool_launchers(bundle/'Herramientas_administrativas')
    shutil.copy2(ROOT/'packaging/windows/Whisper-LICENSE.txt',bundle/'Whisper-LICENSE.txt')
    write_new(bundle/'CANDIDATO_VALIDACION.json',data)
    (bundle/'LEER_ANTES_DE_VALIDAR.txt').write_text('CANDIDATO r72 PARA VALIDACION. NO LISTO PARA PRODUCCION.\n'
        'Use primero un respaldo de sus datos operativos. Usuarios y datos se conservan en el perfil local.\n'
        'Las herramientas administrativas usan este ejecutable y exigen acceso de administradora.\n'
        'No requieren Python externo. No se descargan ni sobrescriben modelos al iniciar.\n'
        'Instalacion, actualizacion, desinstalacion y aceptacion fisica siguen pendientes.\n',encoding='utf-8')
    if provenance:write_new(bundle/'PROCEDENCIA_MODELOS.json',json.loads(Path(provenance).read_text()))
    files=distribution_inventory(bundle)
    write_new(Path(report).with_name('candidate-inventory.json'),{'files_sha256':files,'engine_fingerprint':data['engine_fingerprint'],
        'source_commit':data['source_commit'],'production_ready':False})


def portable(bundle, inventory, output):
    bundle=Path(bundle);saved=json.loads(Path(inventory).read_text());assert distribution_inventory(bundle)==saved['files_sha256']
    with ZipFile(output,'x',compression=ZIP_DEFLATED,compresslevel=1,allowZip64=True)as archive:
        for file in bundle.rglob('*'):
            if file.is_file():archive.write(file,Path(bundle.name)/file.relative_to(bundle))
    with ZipFile(output)as archive:assert archive.testzip()is None


def main():
    if os.name!='nt' or struct.calcsize('P')!=8 or sys.version_info[:2]!=(3,10):
        raise SystemExit('Candidate builds require native Windows x64 CPython 3.10.')
    p=argparse.ArgumentParser();p.add_argument('action',choices=['freeze','prepare','seal','portable'])
    for name in ['frozen','junit','models','manifest','report','bundle','provenance','inventory','output']:p.add_argument('--'+name,type=Path)
    a=p.parse_args()
    if a.action=='freeze':freeze(a.frozen)
    elif a.action=='prepare':prepare(a.frozen,a.junit,a.models,a.manifest,a.report)
    elif a.action=='seal':seal(a.bundle,a.report,a.provenance)
    else:portable(a.bundle,a.inventory,a.output)

if __name__=='__main__':
    try:
        main()
    except Exception as error:
        message=re.sub(r'https?://[^\s]+','[URL]',type(error).__name__+': '+str(error))[:1500]
        print('::error title=Candidate preparation failure::'+message.replace('%','%25').replace('\r','%0D').replace('\n','%0A'))
        raise
