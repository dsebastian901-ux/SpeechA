"""Explicit new local baseline approval, never a historical Whisper manifest."""
from pathlib import Path, PureWindowsPath
from datetime import datetime,timezone
import argparse
import hashlib
import json
import os
import re
import sys
import uuid

ROOT=Path(__file__).resolve().parent
CORE={'model.bin','config.json','tokenizer.json'}
RUNTIME=CORE|{'vocabulary.json','vocabulary.txt','preprocessor_config.json'}
PROPOSAL='mrs-r78-new-whisper-baseline-proposal-1'
APPROVAL='mrs-r78-new-whisper-baseline-approval-1'
SCOPE='ISOLATED_R78_PILOT_ONLY'


def now():return datetime.now(timezone.utc).isoformat()

def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def save_new(path,data):
    with Path(path).open('x',encoding='utf-8') as out:
        json.dump(data,out,ensure_ascii=False,indent=2);out.write('\n')


def directory(value,label='carpeta',*,model=False):
    """Never append or silently strip a pasted file size from a model path."""
    if not isinstance(value,str) or not value.strip():raise ValueError(label+': se requiere una ruta de carpeta, no un tamaño ni un número')
    raw=value.strip()
    if any(c in raw for c in '\r\n\t'):raise ValueError(label+': pegue solo la ruta, sin filas/columnas de PowerShell')
    if model and (re.search(r'\s\d{9,}\s*["\']?$',raw)
            or re.fullmatch(r'\d{9,}',PureWindowsPath(raw.strip('"\'')).name)):
        raise ValueError(label+': parece que agregó un tamaño de archivo (por ejemplo 1527906378). Indique solo la carpeta; no se corregirá silenciosamente.')
    if raw.startswith(('"',"'")):
        if raw[-1]!=raw[0]:raise ValueError(label+': comillas incompletas; copie únicamente la ruta')
        raw=raw[1:-1]
    if '"' in raw:raise ValueError(label+': la ruta contiene texto/comillas después de la carpeta')
    p=Path(raw).expanduser()
    if p.is_symlink() or getattr(p,'is_junction',lambda:False)():raise ValueError(label+': seleccione la carpeta física, no un enlace')
    p=p.resolve()
    if not p.is_dir():raise ValueError(label+': no existe la carpeta exacta '+str(p))
    return p


def inventory(folder):
    out={}
    for name in sorted(RUNTIME):
        p=folder/name
        if not p.exists():
            if name in CORE:raise ValueError('Falta '+str(p))
            continue
        if p.is_symlink() or not p.is_file() or p.stat().st_size<=0:raise ValueError('No es archivo regular completo: '+str(p))
        before=p.stat();digest=sha(p);after=p.stat()
        if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):raise ValueError('Archivo cambió al medirlo: '+str(p))
        out[name]={'bytes':after.st_size,'sha256':digest}
    return out


def validate_proposal(p):
    if (p.get('schema')!=PROPOSAL or p.get('status')!='PROPOSED_NEW_BASELINE'
            or p.get('scope')!=SCOPE or p.get('historical_authenticity_proven') is not False
            or p.get('historical_manifest_reconstructed') is not False
            or p.get('technical_compatibility_verified') is not False):
        raise ValueError('No es una propuesta explícita de línea base nueva')
    if set(p.get('models',{}))!={'small','medium'}:raise ValueError('Se requieren Small y Medium')
    historical=read(ROOT/'REFERENCIAS_WHISPER.json')
    for name,m in p['models'].items():
        if m.get('copies_equal') is not True or m.get('copy_consistency_is_historical_authenticity') is not False:
            raise ValueError('Consistencia de copias no acreditada o confundida con autenticidad')
        files=m.get('files')
        if not isinstance(files,dict) or not CORE<=files.keys() or not files.keys()<=RUNTIME:raise ValueError('Inventario de archivos inválido')
        for file,record in files.items():
            if type(record.get('bytes')) is not int or record['bytes']<=0 or not re.fullmatch('[0-9a-f]{64}',str(record.get('sha256',''))):
                raise ValueError('Tamaño/SHA-256 inválido: '+name+'/'+file)
        old=historical['weights_only'][name]
        if m.get('historical_weight_reference')!=old or m.get('historical_model_bin_matches') is not (files['model.bin']['sha256']==old['sha256']):
            raise ValueError('La comparación histórica parcial fue alterada')
        if not isinstance(m.get('primary'),str) or not isinstance(m.get('witness'),str) or m['primary']==m['witness']:
            raise ValueError('Se requieren dos ubicaciones distintas registradas')
    return p


def check_record_location(target,proposal):
    target=Path(target).resolve()
    for m in proposal['models'].values():
        for key in ('primary','witness'):
            source=Path(m[key]).resolve()
            if target==source or source in target.parents or target in source.parents:
                raise ValueError('El registro debe quedar fuera de los modelos originales')


def propose(primary,witness,output):
    models={};historical=read(ROOT/'REFERENCIAS_WHISPER.json')
    for name in ('small','medium'):
        a=directory(primary[name],name+' principal',model=True);b=directory(witness[name],name+' testigo',model=True)
        if a==b:raise ValueError('La copia testigo no puede ser la misma carpeta')
        left,right=inventory(a),inventory(b)
        if left!=right:raise ValueError('Las copias difieren (incluidos archivos opcionales de ejecución): '+name)
        if any((a/file).samefile(b/file) for file in left):raise ValueError('La copia testigo referencia el mismo archivo físico: '+name)
        old=historical['weights_only'][name]
        models[name]={'primary':str(a),'witness':str(b),'files':left,'copies_equal':True,
            'copy_consistency_is_historical_authenticity':False,
            'historical_weight_reference':old,'historical_model_bin_matches':left['model.bin']['sha256']==old['sha256'],
            'historical_json_tokenizer_reference_available':False}
    record={'schema':PROPOSAL,'status':'PROPOSED_NEW_BASELINE','proposal_id':uuid.uuid4().hex,
        'created_utc':now(),'scope':SCOPE,'historical_authenticity_proven':False,
        'historical_manifest_reconstructed':False,'technical_compatibility_verified':False,'models':models}
    validate_proposal(record);output=Path(output).resolve();check_record_location(output,record)
    output.mkdir(parents=True,exist_ok=False);save_new(output/'proposal.json',record)
    return output/'proposal.json'


def confirmation(digest):return 'APROBAR BASELINE NUEVA '+digest+' ORIGEN HISTORICO NO ACREDITADO'


def approve(proposal_file,operator,reason,typed_confirmation):
    proposal_file=Path(proposal_file).resolve();p=validate_proposal(read(proposal_file));digest=sha(proposal_file)
    if not isinstance(operator,str) or not operator.strip() or not isinstance(reason,str) or not reason.strip():
        raise ValueError('Se requieren nombre de quien aprueba y motivo')
    if typed_confirmation!=confirmation(digest):raise ValueError('Falta aprobación explícita del SHA de esta propuesta y reconocimiento del origen no acreditado')
    check_record_location(proposal_file.parent,p)
    # Detect any change after proposal, including changes in either compared copy.
    for name,m in p['models'].items():
        for key in ('primary','witness'):
            if inventory(directory(m[key],name+' '+key,model=True))!=m['files']:
                raise ValueError('Modelo cambió después de la propuesta: '+name+' '+key)
    if sha(proposal_file)!=digest:raise ValueError('Propuesta cambió durante su aprobación')
    approval={'schema':APPROVAL,'decision':'APPROVE_NEW_CURRENT_BASELINE','approval_id':uuid.uuid4().hex,
        'approved_utc':now(),'operator':operator.strip(),'reason':reason.strip(),'scope':SCOPE,
        'proposal_file':proposal_file.name,'proposal_sha256':digest,
        'acknowledge_unverified_history':True,'historical_authenticity_proven':False,
        'operator_identity':'SELF_DECLARED_LOCAL_NOT_DIGITALLY_AUTHENTICATED',
        'confirmation_text':typed_confirmation}
    target=proposal_file.parent/'approval.json';save_new(target,approval);return target


def load_approval(file):
    file=Path(file).resolve();a=read(file)
    if (a.get('schema')!=APPROVAL or a.get('decision')!='APPROVE_NEW_CURRENT_BASELINE'
            or a.get('scope')!=SCOPE or a.get('acknowledge_unverified_history') is not True
            or a.get('historical_authenticity_proven') is not False
            or a.get('operator_identity')!='SELF_DECLARED_LOCAL_NOT_DIGITALLY_AUTHENTICATED'
            or not isinstance(a.get('operator'),str) or not a['operator'].strip()
            or not isinstance(a.get('reason'),str) or not a['reason'].strip()):
        raise ValueError('La línea base nueva no tiene aprobación explícita válida')
    leaf=a.get('proposal_file')
    if not isinstance(leaf,str) or Path(leaf).name!=leaf or '\\' in leaf or '/' in leaf or leaf in ('.','..'):
        raise ValueError('Referencia de propuesta inválida')
    proposal=file.parent/leaf
    if sha(proposal)!=a.get('proposal_sha256') or a.get('confirmation_text')!=confirmation(a['proposal_sha256']):
        raise ValueError('Aprobación no corresponde al contenido exacto de la propuesta')
    timestamp=datetime.fromisoformat(a['approved_utc'])
    if timestamp.tzinfo is None or timestamp.utcoffset().total_seconds()!=0:raise ValueError('La aprobación debe registrar fecha UTC explícita')
    p=validate_proposal(read(proposal))
    return a,p,proposal


def approved_reference(file,name,folder):
    a,p,_=load_approval(file);m=p['models'][name]
    if str(Path(folder).resolve()) not in {m['primary'],m['witness']}:raise ValueError('La ruta no corresponde a una copia aprobada')
    current=inventory(Path(folder))
    if current!=m['files']:raise ValueError('Modelo actual no coincide con la línea base aprobada: '+name)
    return {key:row['sha256'] for key,row in current.items()},{
        'basis':'NEW_CURRENT_BASELINE_EXPLICITLY_APPROVED','approval_id':a['approval_id'],
        'approved_utc':a['approved_utc'],'operator':a['operator'],'reason':a['reason'],
        'proposal_sha256':a['proposal_sha256'],'approval_sha256':sha(file),'scope':a['scope'],
        'historical_authenticity_proven':False,'historical_manifest_reconstructed':False,
        'historical_model_bin_matches':m['historical_model_bin_matches'],
        'historical_weight_reference':m['historical_weight_reference']}


# Aprobación ya existente (19-dic-2026 UTC) para el piloto aislado r78.
# No es una autorización nueva ni general: solo se reconoce si el registro
# local original coincide exactamente en IDs, alcance, fecha y hashes.
KNOWN_PROPOSAL_ID='fa86dd3db8164a16aee949215df68c5d'
KNOWN_APPROVAL_ID='f42e4a98034f4ae5966c4896e8e1d111'
KNOWN_APPROVED_DATE='2026-12-19'
_SKIP_SEARCH={'site-packages','.git','__pycache__','node_modules','.venv','venv','engines','EJECUCIONES'}

def _approval_candidates(roots):
    seen=set();found=[]
    for root in roots:
        try:root=Path(root).expanduser().resolve()
        except Exception:continue
        if not root.is_dir() or root.is_symlink():continue
        stack=[(root,0)]
        while stack:
            folder,depth=stack.pop()
            if str(folder) in seen:continue
            seen.add(str(folder))
            if len(seen)>20000:return found
            try:entries=sorted(folder.iterdir(),key=lambda p:p.name.lower())
            except OSError:continue
            for entry in entries:
                if entry.is_symlink():continue
                if entry.is_dir():
                    if depth<5 and entry.name not in _SKIP_SEARCH and not entry.name.lower().startswith('mrs-r76-venv'):
                        stack.append((entry,depth+1))
                elif entry.name=='approval.json' and (
                        folder.name.startswith('baseline-')
                        or folder.parent.name=='REGISTROS_BASELINE'):
                    found.append(entry)
    return found

def default_baseline_roots(config=None,extra=None):
    roots=[]
    for value in (extra or []):roots.append(value)
    for key in ('MRS_R78_BASELINE','MRS_R78_REGISTROS_BASELINE'):
        if os.environ.get(key):roots.append(os.environ[key])
    roots += [ROOT,ROOT.parent,Path.cwd()]
    if config:
        for key in ('small','medium','specialist','settings_dir','audio_dir'):
            if config.get(key):
                p=Path(config[key])
                roots += [p,p.parent,p.parent.parent]
    home=Path.home()
    roots += [home/'Documents',home/'Documentos',home/'Downloads',home/'Descargas',
              home/'Desktop',home/'Escritorio',home,
              Path(r'C:\MRS_Desarrollo\SpeechA'),Path(r'C:\MRS_Piloto'),
              Path(r'D:\MRS_Piloto')]
    out=[];seen=set()
    for r in roots:
        k=str(r)
        if k not in seen:seen.add(k);out.append(r)
    return out

def validate_known_approval(file,small,medium):
    """Valida la aprobación conocida contra los modelos actuales.

    Devuelve (approval_path, sha256, detalle). Cualquier discrepancia de
    IDs, alcance, fecha, rutas registradas o hashes bloquea: nunca se
    autoriza un hash nuevo ni se amplía el alcance a producción.
    """
    file=Path(file).resolve();a,p,proposal=load_approval(file)
    if p.get('proposal_id')!=KNOWN_PROPOSAL_ID:
        raise ValueError('proposal_id no coincide con la aprobación conocida del piloto r78')
    if a.get('approval_id')!=KNOWN_APPROVAL_ID:
        raise ValueError('approval_id no coincide con la aprobación conocida del piloto r78')
    if a.get('scope')!=SCOPE or p.get('scope')!=SCOPE:
        raise ValueError('alcance distinto de ISOLATED_R78_PILOT_ONLY')
    if not str(a.get('approved_utc','')).startswith(KNOWN_APPROVED_DATE):
        raise ValueError('fecha de aprobación distinta de 2026-12-19 UTC')
    refs={}
    for name,folder in (('small',small),('medium',medium)):
        expected,ref=approved_reference(file,name,folder)
        refs[name]={'files_sha256':expected,'reference':ref}
    detail={'proposal_id':p['proposal_id'],'approval_id':a['approval_id'],
        'scope':a['scope'],'approved_utc':a['approved_utc'],
        'operator':a['operator'],'proposal_sha256':a['proposal_sha256'],
        'approval_sha256':sha(file),'approval_path':str(file),
        'proposal_path':str(proposal),'models':refs,
        'historical_authenticity_proven':False,
        'vigencia':'sin vencimiento registrado; alcance limitado al piloto aislado r78'}
    return file,sha(file),detail

def discover_known_approval(small,medium,config=None,extra_roots=None):
    """Busca el registro original local; no crea ni aprueba nada.

    Si no aparece, devuelve None con el motivo exacto en el segundo valor
    para documentarlo antes de pedir cualquier autorización nueva. Si
    aparece con los IDs conocidos pero no valida, lanza ValueError.
    """
    candidates=_approval_candidates(default_baseline_roots(config,extra_roots))
    matched=[];rejected=[]
    for file in candidates:
        try:
            a=read(file)
            if a.get('approval_id')!=KNOWN_APPROVAL_ID:continue
            matched.append(file)
        except Exception as error:
            rejected.append({'ruta':str(file),'error':str(error)})
    if not matched:
        return None,{'estado':'NO_LOCALIZADA','proposal_id':KNOWN_PROPOSAL_ID,
            'approval_id':KNOWN_APPROVAL_ID,'scope':SCOPE,
            'candidatos_revisados':len(candidates),'rechazados':rejected,
            'motivo':('No se encontró approval.json con el approval_id conocido '
                      'en REGISTROS_BASELINE de las raíces acotadas; el registro '
                      'original vive fuera del repositorio/paquete y no se '
                      'reconstruye ni se aprueba otro hash automáticamente.')}
    if len(matched)>1:
        # Copias idénticas del mismo registro son aceptables; contenido
        # distinto con el mismo ID bloquea por ambigüedad.
        digests={sha(f) for f in matched}
        if len(digests)!=1:
            raise ValueError('Varios approval.json con el mismo approval_id y contenido distinto; bloqueo por ambigüedad')
    file,digest,detail=validate_known_approval(matched[0],small,medium)
    detail['estado']='RECONOCIDA';detail['copias_localizadas']=[str(f) for f in matched]
    return (file,digest,detail),detail


def main():
    sys.path.insert(0,str(ROOT))
    from validar import package_integrity
    package_integrity()
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--approve',type=Path);parser.add_argument('--config',type=Path,default=ROOT/'config.local.json')
    args=parser.parse_args()
    choice='2' if args.approve else input('1: crear propuesta / 2: aprobar propuesta ya revisada: ').strip()
    if choice=='1':
        c=read(args.config)
        primary={k:str(directory(c.get(k),k+' principal',model=True)) for k in ('small','medium')}
        witness={k:input('Carpeta de la segunda copia '+k+': ').strip() for k in ('small','medium')}
        target=ROOT/'REGISTROS_BASELINE'/('baseline-'+uuid.uuid4().hex)
        file=propose(primary,witness,target)
        print('PROPUESTA, TODAVÍA NO APROBADA:',file)
        print('SHA-256 de propuesta:',sha(file))
        for name,m in read(file)['models'].items():
            print(name,'coincidencia con SHA histórico de model.bin:',m['historical_model_bin_matches'])
            for name_file,data in m['files'].items():print(name_file,data['bytes'],data['sha256'])
        print('Revise proposal.json y ejecute otra vez este inicio, opción 2. No se modificó ningún modelo.')
    elif choice=='2':
        file=args.approve or Path(input('Ruta de proposal.json revisado: ').strip().strip('"'))
        p=validate_proposal(read(file));digest=sha(file)
        print('Se aprobará una línea base NUEVA, no autenticidad ni un manifiesto históricos.')
        operator=input('Nombre de quien aprueba: ');reason=input('Motivo de la aceptación: ')
        print('Escriba exactamente:',confirmation(digest))
        approval=approve(file,operator,reason,input('Confirmación: '))
        print('Aprobación registrada:',approval)
        print('En config.local.json del piloto nuevo agregue:',json.dumps({'approved_baseline':str(approval),'approved_baseline_sha256':sha(approval)},ensure_ascii=False))
        print('La compatibilidad CT2 y la inferencia técnica siguen siendo obligatorias en INICIAR_VALIDACION.cmd.')
    else:raise ValueError('No se eligió un paso válido; no se aprobó nada')


if __name__=='__main__':
    try:main()
    except Exception as error:print('ERROR:',error,file=sys.stderr);sys.exit(2)
