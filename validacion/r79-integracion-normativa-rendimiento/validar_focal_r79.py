"""Offline rule replay of an existing checkpoint; never reruns ASR or writes originals."""
from pathlib import Path
import argparse,hashlib,json,os,shutil,socket,subprocess,sys,time,uuid
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
VERSIONS=('r77','r78','r79')


def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def write(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf-8')


def resolve_focal_checkpoint(reference):
    """Resolve a pilot result pointer or validate the 23-item input read-only.
    An explicitly recovered wrapper is never presented as the original hash.
    """
    origin=Path(reference).expanduser().resolve()
    if not origin.is_file():
        raise ValueError('No existe el archivo indicado. Seleccione resultado.json del piloto o el checkpoint recuperado de 23 audios.')
    doc=read(origin)
    source=origin
    # Only an explicit checkpoint pointer, never a guessed search or SUMMARY.
    if isinstance(doc,dict) and not isinstance(doc.get('items'),list):
        pointer=doc.get('checkpoint')
        if not isinstance(pointer,str) or not pointer.strip():
            raise ValueError('El archivo no contiene items ni una ruta checkpoint del piloto.')
        source=Path(pointer).expanduser()
        if not source.is_absolute():source=origin.parent/source
        source=source.resolve()
        if not source.is_file():raise ValueError('El checkpoint señalado en resultado.json no existe: '+str(source))
        doc=read(source)
    items=doc.get('items') if isinstance(doc,dict) else None
    if not isinstance(items,list) or len(items)!=23:
        raise ValueError('El piloto focal requiere exactamente 23 registros, no '+str(len(items) if isinstance(items,list) else 0)+'.')
    names=set()
    for item in items:
        if not isinstance(item,dict) or item.get('status')!='completado':
            raise ValueError('El checkpoint contiene un registro sin finalizar.')
        name=item.get('file_name')
        data=item.get('result')
        if not isinstance(name,str) or not name.strip() or name.casefold() in names:
            raise ValueError('Nombre de audio ausente o duplicado.')
        names.add(name.casefold())
        if not isinstance(data,dict) or not str(data.get('texto') or '').strip() or not isinstance(data.get('segmentos'),list) or not data['segmentos']:
            raise ValueError('Falta transcripción o segmentos de una llamada; no se reconstruirá evidencia ausente.')
    recovery=doc.get('recovery_provenance')
    if recovery is not None:
        if not isinstance(recovery,dict) or recovery.get('kind')!='RECONSTRUCTED_FROM_R78_PER_AUDIO_DETAIL' or recovery.get('recovered_count')!=23 or recovery.get('asr_reexecuted') is not False:
            raise ValueError('Procedencia del checkpoint recuperado inválida.')
        members=recovery.get('members')
        if not isinstance(members,list) or len(members)!=23:raise ValueError('Inventario de recuperación incompleto.')
        for item,member in zip(items,members):
            content=(json.dumps(item,ensure_ascii=False,separators=(',',':'))+'\n').encode('utf-8')
            if not isinstance(member,dict) or hashlib.sha256(content).hexdigest()!=member.get('item_sha256'):
                raise ValueError('Un registro recuperado no coincide con su huella de origen.')
        print('RECUPERADO: 23 registros R78 íntegros; envoltura reconstruida, SHA nuevo. No es el JSON original.')
    print('CHECKPOINT_VALIDADO: 23 registros; archivo '+str(source),flush=True)
    return source


def check_package():
    m=read(ROOT/'PAQUETE.json')
    for name,digest in m['files'].items():
        p=ROOT/name
        if Path(name).is_absolute() or '..' in Path(name).parts or p.is_symlink() or not p.resolve().is_relative_to(ROOT) or sha(p)!=digest:raise ValueError('Paquete alterado: '+name)
    print('MRS r79 | '+m['versions']['r79']+' | PAQUETE_VERIFICADO',flush=True)
    return m


def authorize(record,checkpoint_sha,commit):
    if (record.get('schema')!='mrs-r79-focal-authorization-1'
            or record.get('scope')!='ISOLATED_R79_RULE_REPLAY_ONLY'
            or record.get('checkpoint_sha256')!=checkpoint_sha or record.get('commit')!=commit
            or record.get('approved') is not True or not str(record.get('operator') or '').strip()
            or not str(record.get('approved_at') or '').strip()):
        raise ValueError('Falta autorización explícita R79 para este checkpoint/commit; la aprobación r78 no amplía alcance')
    return record


def isolate(run,version,settings):
    profile=run/version/'profile';profile.mkdir(parents=True)
    for name in ('app_settings.json','approval_rules.json','bradescard_policy_history.json'):
        p=settings/name
        if p.is_file():shutil.copy2(p,profile/name)
    tmp=profile/'tmp';tmp.mkdir()
    os.environ.update(MRS_DATA_DIR=str(profile),APPDATA=str(profile),LOCALAPPDATA=str(profile),
        HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',
        PYTHONDONTWRITEBYTECODE='1',TEMP=str(tmp),TMP=str(tmp),TMPDIR=str(tmp),
        HOME=str(profile),USERPROFILE=str(profile),XDG_CACHE_HOME=str(profile/'cache'),
        HF_HOME=str(profile/'hf'),HUGGINGFACE_HUB_CACHE=str(profile/'hf/hub'))
    import tempfile
    tempfile.tempdir=str(tmp);sys.dont_write_bytecode=True
    sys.pycache_prefix=str(tmp/'unused-cache')
    def denied(*a,**k):raise RuntimeError('RED_BLOQUEADA_R79')
    socket.create_connection=denied;socket.socket.connect=denied;socket.socket.connect_ex=denied
    allowed=run.resolve();inputs=allowed/'inputs'
    def writable(path):
        if isinstance(path,int):return
        p=Path(os.fsdecode(path)).resolve()
        if not p.is_relative_to(allowed) or p.is_relative_to(inputs):raise PermissionError('Original o entrada protegida: '+str(p))
    def audit(event,args):
        if event=='open':
            mode=args[1];flags=args[2]
            if (isinstance(mode,str) and any(x in mode for x in 'wax+')) or (isinstance(flags,int) and flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC)):writable(args[0])
        elif event in {'os.remove','os.rmdir','os.mkdir','os.chmod','os.utime'}:writable(args[0])
        elif event in {'os.rename','os.replace'}:writable(args[0]);writable(args[1])
    sys.addaudithook(audit)


def source_observer(function,current):
    def observed(transcription,*args,**kwargs):
        previous=current['audio']
        # Internal norm() calls use audio.wav. Their receipts still belong to
        # the outer source, including the subsequent rubric reevaluation.
        if previous is None:current['audio']=transcription.file_name
        try:return function(transcription,*args,**kwargs)
        finally:current['audio']=previous
    return observed


def worker(run,version):
    m=check_package();config=read(run/'config.json');settings=Path(config['settings'])
    authorize(read(run/'inputs/authorization.json'),sha(run/'inputs/checkpoint.json'),m['versions']['r79'])
    if not settings.is_dir() or settings.is_symlink():raise ValueError('Carpeta de preferencias congeladas inexistente o enlazada; no se sustituye por LEGACY')
    isolate(run,version,settings)
    sys.path.insert(0,str(ROOT/'engines'/version))
    os.environ['MRS_CONVERSATIONAL_MODELS']=config['models']
    os.environ.pop('MRS_R76_PRIVADO',None)
    import onnxruntime as ort
    ort.disable_telemetry_events()
    from identidad_real01 import archivo_real01,instalar_guardia_onnx
    archivo_real01(Path(config['models'])/'incremental/real01/hechos.int8.onnx')
    current={'audio':None};receipts=instalar_guardia_onnx(lambda:current['audio']) if version in ('r78','r79') else []
    from app.services.analytics_service import AnalyticsService as A
    from app.services.checkpoint_reanalysis import reanalyze_checkpoint
    original=A.analyze_transcription
    A.analyze_transcription=source_observer(original,current)
    began=time.perf_counter()
    result=reanalyze_checkpoint(run/'inputs/checkpoint.json',run/version/'results',acoustic=False)
    payload=read(result['checkpoint']);errors=[];missing=[]
    for item in payload['items']:
        name=item.get('file_name');meta=item.get('analytics_metadata') or {}
        if item.get('status')!='completado':errors.append(name)
        proof=(meta.get('local_learned_runtime') or {}).get('execution_receipt') or {}
        source=(meta.get('learned_conversation') or {}).get('trace') or {}
        actual=[r for r in receipts if r.get('audio')==name]
        item['r79_replay_receipts']=actual
        if version in ('r78','r79') and str((item.get('result') or {}).get('texto') or '').strip():
            if not (proof.get('actual_neural_execution_proven') and proof.get('input_sha256')==source.get('source') and actual):missing.append(name)
    write(run/version/'resultado.json',{'version':version,'commit':m['versions'][version],
        'items':payload['items'],'wall_seconds':time.perf_counter()-began,'errors':errors,
        'specialist_not_proven':missing,'receipts':receipts,'asr_executed':False,
        'basis':'SAME_FROZEN_CHECKPOINT_RULE_REPLAY','production_accepted':False,'report':result['report']})
    return 3 if errors or missing else 0


def comparison(run):
    from openpyxl import Workbook,load_workbook
    data={v:read(run/v/'resultado.json') for v in VERSIONS}
    by={v:{i['file_name']:i for i in d['items']} for v,d in data.items()}
    if any(set(by[v])!=set(by['r78']) for v in VERSIONS):raise ValueError('Inventarios distintos')
    wb=Workbook();ws=wb.active;ws.title='Comparativo'
    ws.append(['Audio','Calidad r77','Calidad r78','Calidad r79','Puntos r77','Puntos r78','Puntos r79','Estatus r77','Estatus r78','Estatus r79','Rúbrica reevaluada r79','Hallazgos resueltos r79','Motivo REVISAR r79','Equivalencia de entrada'])
    for index,name in enumerate(sorted(by['r78']),1):
        items=[by[v][name] for v in VERSIONS];metas=[i.get('analytics_metadata') or {} for i in items]
        identical=len({json.dumps(i.get('result'),sort_keys=True,ensure_ascii=False) for i in items})==1
        if not identical:raise ValueError('La transcripción de entrada cambió: '+name)
        ws.append([f'AUDIO_{index:03d}',*[i.get('classification',{}).get('clasificacion') for i in items],
            *[i.get('compliance_score') for i in items],*[m.get('status_validation',{}).get('detected_status') for m in metas],
            metas[2].get('penalty_reconciliation',{}).get('rubric_reexecuted',False),
            json.dumps(metas[2].get('normative_change_audit',{}).get('resolved_codes',[])),
            json.dumps([f['code'] for f in items[2].get('classification',{}).get('decision_findings',[]) if f.get('severity')=='REVIEW']),identical])
    path=run/'COMPARATIVO_R77_R78_R79.xlsx';wb.save(path)
    with load_workbook(path,read_only=True) as check:assert check.active.max_row==len(by['r78'])+1
    summary={'comparison_basis':'IDENTICAL_ASR_RULE_REPLAY_NOT_NEW_AUDIO_PIPELINE',
        'audios':len(by['r78']),'asr_executed':False,'human_accuracy_validated':False,
        'false_approvals':None,'causal_improvement_accredited':False,'operational_closure':False,
        'versions':{v:{'errors':d['errors'],'specialist_not_proven':d['specialist_not_proven'],'wall_seconds':d['wall_seconds']} for v,d in data.items()}}
    write(run/'RESUMEN.json',summary)
    return summary


def main():
    p=argparse.ArgumentParser();p.add_argument('--checkpoint',type=Path);p.add_argument('--models',type=Path);p.add_argument('--settings',type=Path);p.add_argument('--authorization',type=Path);p.add_argument('--output',type=Path,default=ROOT/'EJECUCIONES');p.add_argument('--prepare-authorization',type=Path);p.add_argument('--worker',choices=VERSIONS);p.add_argument('--run',type=Path);a=p.parse_args();m=check_package()
    if a.prepare_authorization:
        from datetime import datetime,timezone
        source=resolve_focal_checkpoint(a.prepare_authorization)
        print('Autoriza SOLO reanálisis de reglas r79 sobre el checkpoint indicado. No producción ni nueva transcripción. No amplía la aprobación Whisper r78.')
        operator=input('Nombre de quien autoriza: ').strip()
        if not operator or input('Escriba AUTORIZO REANALISIS R79 para registrar su aprobación: ').strip()!='AUTORIZO REANALISIS R79':raise ValueError('No autorizado')
        record={'schema':'mrs-r79-focal-authorization-1','scope':'ISOLATED_R79_RULE_REPLAY_ONLY',
            'checkpoint_sha256':sha(source),'commit':m['versions']['r79'],'approved':True,
            'operator':operator,'approved_at':datetime.now(timezone.utc).isoformat()}
        with (ROOT/'AUTORIZACION_R79.json').open('x',encoding='utf-8') as f:json.dump(record,f,ensure_ascii=False,indent=2)
        print('Registro nuevo AUTORIZACION_R79.json. No se ejecutó el análisis.');return 0
    if a.worker:return worker(a.run,a.worker)
    if not all((a.checkpoint,a.models,a.settings,a.authorization)):p.error('Indique --checkpoint --models --settings --authorization. Lea LEEME.md; no ejecuta ASR.')
    source=resolve_focal_checkpoint(a.checkpoint);models=a.models.resolve();settings=a.settings.resolve()
    if not source.is_file() or not models.is_dir() or not settings.is_dir():raise ValueError('Seleccione checkpoint, modelos y preferencias existentes; no se sustituyen políticas por defecto')
    authorize(read(a.authorization),sha(source),m['versions']['r79'])
    run=a.output.resolve()/('focal-r79-'+uuid.uuid4().hex)
    if any(run.is_relative_to(x) for x in (models,settings,source.parent)):raise ValueError('Elija una salida fuera de originales, modelos y configuración')
    run.mkdir(parents=True);(run/'inputs').mkdir();shutil.copy2(source,run/'inputs/checkpoint.json')
    shutil.copy2(a.authorization,run/'inputs/authorization.json')
    authorize(read(run/'inputs/authorization.json'),sha(run/'inputs/checkpoint.json'),m['versions']['r79'])
    watched=[source,a.authorization,*[settings/n for n in ('app_settings.json','approval_rules.json','bradescard_policy_history.json') if (settings/n).is_file()],*[p for p in models.rglob('*') if p.is_file()]]
    before={str(p):sha(p) for p in watched};write(run/'inputs/originales.json',before)
    write(run/'config.json',{'models':str(models),'settings':str(settings),'commit':m['versions']['r79']})
    codes={v:subprocess.run([sys.executable,'-I','-B',str(Path(__file__).resolve()),'--worker',v,'--run',str(run)]).returncode for v in VERSIONS}
    unchanged=all(sha(Path(p))==h for p,h in before.items());write(run/'INTEGRIDAD.json',{'unchanged':unchanged,'exit_codes':codes})
    if not unchanged or any(codes.values()):print('BLOQUEADO: revise INTEGRIDAD.json y resultados privados en '+str(run));return 3
    comparison(run);print('Reanálisis terminado: '+str(run)+'; no acredita aceptación de producción ni velocidad ASR.');return 0


if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as exc:print(type(exc).__name__+': '+str(exc),file=sys.stderr);raise SystemExit(3)
