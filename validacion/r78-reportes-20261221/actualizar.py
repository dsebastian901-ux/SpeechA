"""Apply only verified r78 source changes to an existing TEST folder.

No imports from MRS, model loading, training, network, installer or reanalysis.
A complete source manifest prevents claiming an unidentified mixture as a commit.
"""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import uuid

HERE=Path(__file__).resolve().parent
REPORT_FILES={'app/config/release.py','app/services/historical_report_service.py','app/services/historical_report_exports.py','app/services/historical_report_audit.py','app/services/historical_report_tables.py','app/services/application_identity.py','app/services/report_supervisor_groups.py','app/ui/views/reports_view.py','app/ui/views/historical_reports_panel.py','app/ui/components/status_bar.py'}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b'\r\n',b'\n')).hexdigest()


def safe(root,relative):
    rel=Path(relative)
    if rel.is_absolute() or '..' in rel.parts or '\\' in relative:raise ValueError('Ruta no permitida en manifiesto')
    candidate=root/rel
    for part in [candidate,*candidate.parents]:
        if part==root.parent:break
        if part.is_symlink() or getattr(part,'is_junction',lambda:False)():raise ValueError('No se actualizan enlaces ni junctions')
    if not candidate.resolve().is_relative_to(root.resolve()):raise ValueError('Ruta fuera de la carpeta seleccionada')
    return candidate


def apply(destination,package=HERE):
    package=Path(package).resolve();original=Path(str(destination).strip().strip('"')).expanduser().absolute()
    if any(p.is_symlink() or getattr(p,'is_junction',lambda:False)() for p in [original,*original.parents]):raise ValueError('No se actualizan rutas con enlaces ni junctions')
    destination=original.resolve()
    if destination==package or destination.is_relative_to(package):raise ValueError('Seleccione su carpeta de pruebas existente, no el paquete nuevo')
    if not (destination/'main.py').is_file() or not (destination/'app').is_dir():raise ValueError('Se requiere carpeta de código Python con main.py y app; no una instalación EXE, audios o modelos')
    manifest=json.loads((package/'ACTUALIZACION.json').read_text(encoding='utf-8'))
    hashes=json.loads((package/'PAQUETE_SHA256.json').read_text(encoding='utf-8'))
    for relative,expected_hash in hashes.items():
        entry=safe(package,relative)
        if not entry.is_file() or hashlib.sha256(entry.read_bytes()).hexdigest()!=expected_hash:raise ValueError('Integridad de paquete no válida: '+relative)
    expected=manifest['source_files'];updates=manifest['updated_files']
    if set(updates)-REPORT_FILES:raise ValueError('La actualización intenta cambiar componentes ajenos a Reportes/identidad; no se permite')
    for relative,digest in expected.items():
        source=safe(package/'codigo',relative)
        if not source.is_file() or sha(source)!=digest:raise ValueError('Paquete incompleto o alterado: '+relative)
    for relative in updates:
        if relative not in expected:raise ValueError('Actualización ajena al manifiesto')
        if not relative.startswith('app/') or '/resources/models/' in relative:raise ValueError('Solo se actualiza código app autorizado')
    # Before any write, unchanged code (including ALL rubric/model components)
    # must match. An incompatible base is never silently overwritten.
    for relative,digest in expected.items():
        target=safe(destination,relative)
        if relative not in updates and (not target.is_file() or sha(target)!=digest):
            raise ValueError('Base de código incompatible; no se cambió nada: '+relative)
    allowed=set(expected)|{'app/resources/application_source_identity.json'}
    for p in (destination/'app').rglob('*'):
        if not p.is_file() or p.suffix not in {'.py','.json','.yaml','.yml'} or 'resources/models' in p.as_posix():continue
        if p.relative_to(destination).as_posix() not in allowed:raise ValueError('Código adicional no identificado; conserve la carpeta y revise: '+p.name)
    identity=manifest['application_identity'];record_sha=identity.get('record_sha256')
    canonical=lambda obj:hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if identity['source_files']!=expected or identity['manifest_digest']!=canonical(expected) or record_sha!=canonical({k:v for k,v in identity.items() if k!='record_sha256'}):raise ValueError('Identidad de origen no válida')
    backup=destination.parent/('MRS_respaldo_codigo_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:6]);backup.mkdir()
    changed=[];identity_name='app/resources/application_source_identity.json'
    try:
        for relative in [*updates,identity_name]:
            target=safe(destination,relative);exists=target.is_file()
            if exists:
                saved=backup/relative;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(target,saved)
            changed.append((relative,exists));target.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as f:
                stage=Path(f.name)
                f.write((package/'codigo'/relative).read_bytes() if relative!=identity_name else json.dumps(identity,ensure_ascii=False,indent=2).encode())
            try:stage.replace(target)
            finally:stage.unlink(missing_ok=True)
        for relative,digest in expected.items():
            if sha(safe(destination,relative))!=digest:raise ValueError('Verificación posterior fallida: '+relative)
    except BaseException:
        for relative,existed in reversed(changed):
            target=destination/relative
            if existed:shutil.copy2(backup/relative,target)
            else:target.unlink(missing_ok=True)
        raise
    receipt={'source_commit':identity['commit'],'functional_version':identity['functional_version'],
        'updated_files':updates,'backup':str(backup),'models_modified':False,'checkpoints_modified':False,'rubric_files_modified':False}
    (backup/'ACTUALIZACION_APLICADA.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
    return receipt


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--destino');a=p.parse_args()
    destination=a.destino or input('Ruta de la carpeta de PRUEBAS con main.py y app (cierre MRS primero): ')
    result=apply(destination)
    print('Actualización verificada. Respaldo de código:',result['backup'])
    print('Commit de los archivos:',result['source_commit'])
    print('Abra INICIAR_MRS.bat de su carpeta de pruebas o su mismo Python con main.py. No se actualizó ningún EXE.')
    return 0


if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as error:print('NO ACTUALIZADO:',error);raise SystemExit(2)
