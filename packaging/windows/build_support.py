"""Native Windows build inputs and immutable engine identity; no downloads."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
APP=ROOT/'proyecto/MRS_Speech_Analytics_v3.6.19_Revision'
sys.path.insert(0,str(APP))
MODEL_FILES=('model.bin','config.json','tokenizer.json','vocabulary.json',
             'vocabulary.txt','preprocessor_config.json','mrs_model_manifest.json')


def model_payload(folder):
    """Explicit model files only; never collect unrelated documents or profiles."""
    folder=Path(folder)
    return [folder/name for name in MODEL_FILES if (folder/name).is_file()]


def engine_manifest(app=APP):
    from app.services.batch_runtime_state import digest
    files={};fingerprint=hashlib.sha256()
    for name in ('services','models','config','conversation_core'):
        for path in sorted((Path(app)/'app'/name).rglob('*')):
            if path.is_file()and path.suffix in{'.py','.json','.yaml','.yml'}:
                relative=path.relative_to(Path(app)/'app').as_posix();data=path.read_bytes().replace(b'\r\n',b'\n')
                files[relative]=hashlib.sha256(data).hexdigest();fingerprint.update(relative.encode());fingerprint.update(data)
    from app.services.application_identity import build_record
    return {'schema':1,'engine_fingerprint':fingerprint.hexdigest(),'files_sha256':files,'manifest_digest':digest(files),
            'application_identity':build_record(app)}


def check_models(root):
    from app.services.local_model_catalog import inspect_model
    from app.services.local_io import file_sha256
    root=Path(root);out={}
    for name in ('small','medium'):
        path=root/name
        # Imported sources must be explicit complete folders, never a cache
        # symlink which points outside the selected build inputs.
        if path.is_symlink()or not path.is_dir():raise ValueError('Falta carpeta local completa del modelo '+name)
        architecture=inspect_model(path,name)
        if any(p.is_symlink()for p in path.rglob('*')):raise ValueError('El modelo contiene enlaces; no se empaqueta.')
        manifest=path/'mrs_model_manifest.json'
        if manifest.is_file():
            from app.services.local_model_catalog import imported_model_info
            metadata=imported_model_info(path,verify=True)
            allowed={'schema','model_name','architecture','files_sha256','installed_at','source','network_used'}
            if (set(metadata)-allowed or metadata.get('source')!='LOCAL_FOLDER'
                    or metadata.get('architecture')!=architecture
                    or ('network_used' in metadata and metadata['network_used'] is not False)):
                raise ValueError('El manifiesto contiene metadatos ajenos al modelo; no se empaqueta.')
            from datetime import datetime
            datetime.fromisoformat(metadata.get('installed_at',''))
        out[name]={'architecture':architecture,'files':{f.name:file_sha256(f)for f in model_payload(path)}}
    return out


def check_readiness(report, fingerprint, *, installer=False):
    if report.get('engine_fingerprint')!=fingerprint:raise ValueError('La validación pertenece a otro código.')
    if report.get('critical_code_defects')!=0 or report.get('full_regression_passed')is not True:
        raise ValueError('Compilación bloqueada: defectos críticos o regresión pendiente.')
    if report.get('operational_acceptance_passed')is not True:
        raise ValueError('Compilación bloqueada: falta aceptación operativa; una duda no se convierte en defecto confirmado.')
    if installer:
        keys=('windows_offline_no_python','clean_install','upgrade_preserves_state','uninstall_preserves_state','installed_regression')
        if any(report.get(k)is not True for k in keys):raise ValueError('Instalador bloqueado: falta validación nativa del candidato instalado.')


def check_candidate_readiness(report, fingerprint):
    """Explicit validation candidate, never a substitute production approval."""
    if (report.get('purpose') != 'PHYSICAL_VALIDATION_CANDIDATE'
            or report.get('production_ready') is not False
            or report.get('operational_acceptance_passed') is not False
            or report.get('validation_candidate_requested') is not True):
        raise ValueError('Falta alcance explícito de candidato de validación, sin aprobación de producción.')
    if report.get('engine_fingerprint') != fingerprint or report.get('full_regression_passed') is not True:
        raise ValueError('Candidato bloqueado: falta regresión del mismo código.')
    if not isinstance(report.get('open_operational_limitations'), list) or not report['open_operational_limitations']:
        raise ValueError('Conserve explícitamente las limitaciones operativas pendientes.')


def distribution_inventory(folder):
    from app.services.local_io import file_sha256
    folder=Path(folder)
    required=('MRS-Speech-Analytics.exe','_internal/python310.dll','_internal/_tkinter.pyd',
              '_internal/_tcl_data/init.tcl','_internal/_tk_data/tk.tcl',
              '_internal/app/resources/engine_source_manifest.json')
    if any(not(folder/f).is_file() for f in required):raise ValueError('Distribución incompleta: falta runtime Python/Tk o huella del motor.')
    check_models(folder/'_internal/app/resources/models')
    files={}
    for file in folder.rglob('*'):
        relative=file.relative_to(folder)
        if file.is_symlink():raise ValueError('Enlace no permitido en la distribución.')
        if file.is_file():
            if (file.name in {'cuentas.json','administradora.pem','administradora.pub','app_settings.json'}
                    or ('checkpoint' in file.name.lower() and file.suffix.lower()=='.json')
                    or relative.parts[0] in {'data','logs','reports'}):
                raise ValueError('La distribución contiene estado operativo; se cancela el empaquetado.')
            files[relative.as_posix()]=file_sha256(file)
    return files


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--models',type=Path);p.add_argument('--manifest',type=Path)
    p.add_argument('--distribution',type=Path);p.add_argument('--inventory-output',type=Path)
    p.add_argument('--validation',type=Path);p.add_argument('--installer',action='store_true');args=p.parse_args()
    if os.name!='nt' or struct.calcsize('P')!=8:raise SystemExit('Se requiere Python nativo de Windows x64 para preparar la distribución Windows.')
    if args.distribution:
        files=distribution_inventory(args.distribution)
        manifest=json.loads((args.distribution/'_internal/app/resources/engine_source_manifest.json').read_text())
        if args.validation:
            report=json.loads(args.validation.read_text(encoding='utf-8-sig'))
            check_readiness(report,manifest['engine_fingerprint'],installer=args.installer)
            if report.get('tested_distribution_files_sha256')!=files:
                raise ValueError('El candidato difiere de la distribución instalada y probada; no recompilar para sustituirla.')
        if args.inventory_output:
            with args.inventory_output.open('x',encoding='utf-8')as stream:json.dump(files,stream,indent=2)
        print(json.dumps({'distribution_verified':True,'files':len(files)}));return
    if not args.models or not args.manifest:p.error('--models y --manifest son obligatorios para Check/Build.')
    models=check_models(args.models);manifest=engine_manifest()
    if args.validation:check_readiness(json.loads(args.validation.read_text(encoding='utf-8-sig')),manifest['engine_fingerprint'],installer=args.installer)
    args.manifest.parent.mkdir(parents=True,exist_ok=True)
    with args.manifest.open('x',encoding='utf-8')as stream:json.dump(manifest,stream,indent=2)
    print(json.dumps({'engine_fingerprint':manifest['engine_fingerprint'],'models':models,'python_bits':64}))


if __name__=='__main__':main()
