"""Isolated offline Windows pilot; real services only, no simulation mode."""
from pathlib import Path
import argparse
import functools
import hashlib
import importlib.metadata
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import time
import traceback
import uuid

ROOT=Path(__file__).resolve().parent
EXTENSIONS={'.wav','.mp3','.m4a','.ogg','.flac','.aac','.wma'}
FIELDS=('audio_dir','relation_excel','small','medium','specialist','settings_dir')


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def write(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def files_snapshot(root):
    root=Path(root).resolve()
    if not root.is_dir():raise FileNotFoundError(str(root))
    result={}
    for p in sorted(root.rglob('*')):
        if p.is_symlink() or getattr(p,'is_junction',lambda:False)():
            raise ValueError('No se admiten enlaces/junctions en modelos: '+str(p))
        if p.is_file():result[p.relative_to(root).as_posix()]=sha(p)
    return result


def disjoint(a,b):
    a,b=Path(a).resolve(),Path(b).resolve()
    return a!=b and a not in b.parents and b not in a.parents


def package_integrity():
    manifest=read(ROOT/'PAQUETE.json')
    for rel,expected in manifest['files'].items():
        path=ROOT/rel
        if Path(rel).is_absolute() or '..' in Path(rel).parts or not path.is_file() or sha(path)!=expected:
            raise ValueError('Paquete modificado/incompleto: '+rel)
    return manifest


def isolate(run,version):
    home=Path(run)/version/'profile';home.mkdir(parents=True,exist_ok=True)
    temporary=home/'tmp';temporary.mkdir()
    os.environ.update(MRS_DATA_DIR=str(home/'data'),LOCALAPPDATA=str(home),
        APPDATA=str(home),HF_HOME=str(home/'hf'),HUGGINGFACE_HUB_CACHE=str(home/'hf/hub'),
        HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',
        TOKENIZERS_PARALLELISM='false',PYTHONDONTWRITEBYTECODE='1',
        XDG_CACHE_HOME=str(home/'cache'),HOME=str(home),USERPROFILE=str(home),
        TEMP=str(temporary),TMP=str(temporary),TMPDIR=str(temporary))
    import tempfile
    tempfile.tempdir=str(temporary)
    # No migration, previous checkpoint, user-site module or inherited model route.
    for key in ('MRS_LEGACY_DIR','MRS_CONVERSATIONAL_MODELS','MRS_R76_PRIVADO'):
        os.environ.pop(key,None)
    sys.dont_write_bytecode=True
    def denied(*args,**kwargs):raise RuntimeError('RED_BLOQUEADA: validación exclusivamente local')
    socket.create_connection=denied
    socket.socket.connect=denied
    socket.socket.connect_ex=denied
    # Prevent Python services writing outside this disposable execution.
    allowed=Path(run).resolve()
    def writable(path):
        if isinstance(path,int):return
        p=Path(os.fsdecode(path)).resolve()
        inputs=allowed/'inputs'
        if p==inputs or inputs in p.parents:
            raise PermissionError('Las copias de entrada son solo lectura: '+str(p))
        if p!=allowed and allowed not in p.parents:
            raise PermissionError('Escritura fuera de ejecución aislada: '+str(p))
    def audit(event,args):
        if event=='open':
            mode,flags=args[1],args[2]
            if (isinstance(mode,str) and any(c in mode for c in 'wax+')) or (isinstance(flags,int) and flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND)):
                writable(args[0])
        elif event in ('os.remove','os.rmdir','os.mkdir','os.chmod','os.utime'):
            writable(args[0])
        elif event in ('os.rename','os.replace'):
            writable(args[0]);writable(args[1])
        elif event in ('os.link','os.symlink'):
            raise PermissionError('No se crean enlaces en la validación')
    sys.addaudithook(audit)
    return home


def configure_imports(version):
    sys.path.insert(0,str(ROOT/'engines'/version))
    import onnxruntime as ort
    ort.disable_telemetry_events()


def verify_models(config):
    """Existing model validators plus real technical forward probes, no audio evidence."""
    from app.services.local_model_catalog import inspect_model,imported_model_info
    from faster_whisper import WhisperModel
    import numpy as np
    from app.conversation_core.sequential.detector import Detector
    result={'components':{},'errors':[],'downloads':False,'training':False,
            'probe_scope':'TECHNICAL_COMPATIBILITY_NOT_CUSTOMER_AUDIO_OR_ACCURACY'}
    trusted=read(config['trusted_hashes']) if config.get('trusted_hashes') else {}
    for name in ('small','medium'):
        try:
            folder=Path(config[name]).resolve();before=files_snapshot(folder)
            architecture=inspect_model(folder,name)
            receipt=imported_model_info(folder,verify=True)
            expected=(receipt or {}).get('files_sha256') or trusted.get(name)
            if not isinstance(expected,dict) or not {'model.bin','config.json','tokenizer.json'}<=expected.keys():
                raise ValueError('Falta manifiesto SHA-256 previo de '+name+'. No se generará una identidad supuestamente confiable con los archivos recién medidos.')
            if receipt and receipt.get('model_name')!=name:raise ValueError('Identidad del manifiesto Whisper discordante')
            if receipt and receipt.get('architecture') is not None and receipt['architecture']!=architecture:
                raise ValueError('Arquitectura discordante con su manifiesto local')
            for rel,digest in expected.items():
                if before.get(rel)!=digest:raise ValueError('SHA-256 discordante: '+name+'/'+rel)
            model=WhisperModel(str(folder),device='cpu',compute_type='int8',local_files_only=True,cpu_threads=2)
            if 'es' not in model.supported_languages:raise ValueError('Se requiere Whisper multilingüe compatible con español')
            # Actual forward on public technical silence, explicitly not an audio pilot.
            segments,_=model.transcribe(np.zeros(16000,dtype=np.float32),language='es',vad_filter=False,beam_size=1)
            list(segments);del model
            if before!=files_snapshot(folder):raise ValueError('El modelo cambió durante su comprobación')
            result['components'][name]={'state':'VERIFIED_AND_PROBED','architecture':architecture,
                'files_sha256':before,'integrity_basis':'EXISTING_LOCAL_RECEIPT_OR_SUPPLIED_HASHES',
                'independent_origin_authenticity_proven':False,'real_forward_probe':True}
        except Exception as error:
            result['components'][name]={'state':'ERROR','error':str(error)}
            result['errors'].append(name+': '+str(error))
    try:
        root=Path(config['specialist']).resolve()
        if (root/'models').is_dir():root=root/'models'
        before=files_snapshot(root)
        required=['mini/config.json','mini/tokenizer.json','mini/model_quint8_avx2.onnx',
                  'incremental/real01/version.json','incremental/real01/hechos.int8.onnx']
        missing=[name for name in required if name not in before]
        if missing:raise ValueError('Faltan archivos: '+', '.join(missing))
        reconstruction=root/'incremental/real01/reconstruction.json'
        if reconstruction.is_file() and read(reconstruction).get('privacy_sha256') and not (root/'incremental/real01/privacy/hechos.int8.onnx').is_file():
            raise ValueError('Falta el head de privacidad declarado: incremental/real01/privacy/hechos.int8.onnx')
        detector=Detector(root,root/'incremental/real01',None)
        x,pred=detector.infer('Comprobación técnica local del codificador y especialista.')
        if x.ndim!=2 or x.shape[1]!=384 or not pred:raise ValueError('Dimensiones de inferencia incompatibles')
        if detector.privacy is not None:
            raw=detector.privacy.runtime.run(None,{'x':x})[0]
            if not np.isfinite(raw).all():raise ValueError('Salida de privacidad no finita')
        if before!=files_snapshot(root):raise ValueError('El especialista cambió durante la comprobación')
        result['specialist_root']=str(root)
        result['components']['minilm']={'state':'VERIFIED_AND_PROBED','features_shape':list(x.shape),
            'repository':'sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2',
            'revision':'e8f8c211226b894fcb81acc59f3b34ba3efd5f42','license':'Apache-2.0',
            'identity_checked_against_bundled_manifest':True}
        result['components']['incremental']={'state':'VERIFIED_AND_PROBED','model_id':detector.model_id,
            'files_sha256':before,'privacy_head_present':detector.privacy is not None,
            'incremental_npz_required_for_inference':False,'independent_training_provenance_proven':False}
    except Exception as error:
        for name in ('minilm','incremental'):
            result['components'][name]={'state':'ERROR','error':str(error)}
        result['errors'].append('minilm/incremental: '+str(error))
    result['status']='READY' if not result['errors'] else 'BLOCKED_MODELS'
    return result


def specialist_proof(item,events,model_id):
    meta=item.get('analytics_metadata') or {};runtime=meta.get('local_learned_runtime') or {}
    learned=meta.get('learned_conversation') or {};trace=learned.get('trace') or {}
    text=(item.get('result') or {}).get('texto','')
    head=sum(e.get('calls',0) for e in events if e['stage']=='specialist_head' and e.get('ok') is True)
    encoder=sum(e.get('calls',0) for e in events if e['stage']=='minilm' and e.get('ok') is True)
    checked=bool(runtime.get('status')=='EXECUTED' and runtime.get('model_id')==model_id
        and learned.get('model_id')==model_id and trace.get('source')==hashlib.sha256(text.encode()).hexdigest()
        and head>0 and encoder>0)
    return {'executed_and_source_bound':checked,'head_calls':head,'encoder_calls':encoder,
        'source_sha256':trace.get('source'),'model_id':runtime.get('model_id'),
        'proposal_consumed':bool(learned.get('source_proposal_consumed')),
        'quality_changed_by_adapter':bool((trace.get('integration') or {}).get('quality_changed')),
        'score_reconciled':bool((meta.get('penalty_reconciliation') or {}).get('score_changed'))}


def install_timers(version,model_id):
    """Transparent timing proxies delegate to the real functions/sessions unchanged."""
    from app.services.whisper_service import WhisperService
    from app.services.analytics_service import AnalyticsService as A
    from app.services.batch_report_service import BatchReportService as B
    from app.services import quality_decision as Q
    events=[];current={'audio':None}
    def wrap(fn,stage):
        @functools.wraps(fn)
        def timed(*args,**kwargs):
            start=time.perf_counter();ok=False
            try:
                value=fn(*args,**kwargs);ok=True;return value
            finally:events.append({'audio':current['audio'],'stage':stage,'seconds':time.perf_counter()-start,'ok':ok,'calls':1})
        return timed
    WhisperService.transcribe_audio=wrap(WhisperService.transcribe_audio,'small_total')
    WhisperService.recover_medium_context=wrap(WhisperService.recover_medium_context,'medium_total')
    A.calculate_basic_compliance=classmethod(wrap(A.calculate_basic_compliance.__func__,'normative_rubric'))
    Q.evaluate_quality=wrap(Q.evaluate_quality,'normative_gate')
    B.generate_report=classmethod(wrap(B.generate_report.__func__,'batch_export'))
    if version=='r78':
        from app.services import local_learned_runtime as R
        import onnxruntime as ort
        original=R.load_detector;installed=set()
        class TimedSession:
            def __init__(self,inner,stage='specialist_head'):
                if not isinstance(inner,ort.InferenceSession):raise TypeError('No es una sesión ONNX Runtime real')
                self.inner=inner;self.stage=stage
            def run(self,*args,**kwargs):return wrap(self.inner.run,self.stage)(*args,**kwargs)
            def __getattr__(self,key):return getattr(self.inner,key)
        def load(root):
            detector=wrap(original,'specialist_load_or_reuse')(root)
            if detector.model_id!=model_id:raise ValueError('Identidad de especialista cambió tras preflight')
            if id(detector) not in installed:
                detector.runtime=TimedSession(detector.runtime)
                if detector.privacy is not None:
                    detector.privacy.runtime=TimedSession(detector.privacy.runtime,'privacy_head')
                detector.features=wrap(detector.features,'minilm')
                installed.add(id(detector))
            return detector
        R.load_detector=load
        from app.conversation_core.sequential import interpreter as I
        I.run=wrap(I.run,'interpretation_total')
    return events,current


def worker(version,run):
    config=read(Path(run)/'config.json');isolate(run,version);configure_imports('r78' if version=='preflight' else version)
    if version=='preflight':
        value=verify_models(config);write(Path(run)/'modelos.json',value)
        return 0 if value['status']=='READY' else 2
    verified=read(Path(run)/'modelos.json')
    if verified['status']!='READY':raise ValueError('No se ejecuta lote sin preflight satisfactorio')
    from app.services import offline_model_service as O
    source,identity=O.local_model_source,O.local_model_identity
    mapping={key:str(Path(config[key]).resolve()) for key in ('small','medium')}
    # Resolve by explicit local folder; keep the original loader and model code.
    O.local_model_source=lambda name:source(mapping.get(str(name),name))
    O.local_model_identity=lambda name:identity(mapping.get(str(name),name))
    profile=Path(os.environ['MRS_DATA_DIR']);profile.mkdir(parents=True,exist_ok=True)
    for name in ('app_settings.json','approval_rules.json'):
        old=Path(run)/'inputs/preferences'/name
        if old.is_file():shutil.copy2(old,profile/name)
    settings=read(profile/'app_settings.json') if (profile/'app_settings.json').is_file() else {}
    settings.update(whisper_model='small',whisper_device='cpu',whisper_compute_type='int8')
    write(profile/'app_settings.json',settings)
    os.environ['MRS_CONVERSATIONAL_MODELS']=verified['specialist_root']
    model_id=verified['components']['incremental']['model_id']
    events,current=install_timers(version,model_id)
    from app.services.batch_service import BatchService
    batch=BatchService();audios=sorted((Path(run)/'inputs/audios').iterdir())
    batch.set_files(audios);batch.set_relation_excel(Path(run)/'inputs/relacion.xlsx')
    def progress(index,total,item):
        current['audio']=Path(item['path']).name
        print(f'{version} {index}/{total}: {current["audio"]}',flush=True)
    began=time.perf_counter()
    batch.process_all(str(Path(run)/version/'project/02_Audios/Transcripciones'),progress_callback=progress)
    rows=[]
    for item in batch.items:
        name=Path(item['path']).name;sample=[e for e in events if e['audio']==name]
        proof=specialist_proof(item,sample,model_id) if version=='r78' else {'executed_and_source_bound':False,'baseline':'ORIGINAL_R77_NO_FORCED_INTEGRATION'}
        rows.append({'audio':name,'item':item,'specialist_proof':proof,
            'timing':{stage:sum(e['seconds'] for e in sample if e['stage']==stage) for stage in
                ('small_total','medium_total','minilm','specialist_head','privacy_head','interpretation_total','specialist_load_or_reuse','normative_rubric','normative_gate')},
            'medium_state':('NOT_REQUESTED_BY_PRODUCT' if not any(e['stage']=='medium_total' for e in sample)
                else 'ATTEMPT_FAILED' if any(e['stage']=='medium_total' and not e['ok'] for e in sample)
                or item.get('context_asr_recovery_error') else 'EXECUTED')})
    result={'version':version,'rows':rows,'wall_seconds':time.perf_counter()-began,
        'events':events,'export_calls':sum(e['calls'] for e in events if e['stage']=='batch_export'),'export_seconds':sum(e['seconds'] for e in events if e['stage']=='batch_export'),
        'checkpoint':str(batch.checkpoint_path),'excel':str(batch.last_report_path),
        'dependency_versions':{name:importlib.metadata.version(name) for name in
            ('faster-whisper','ctranslate2','onnxruntime','tokenizers','openpyxl','numpy')},
        'input_cache':'FRESH_INDEPENDENT_ASR_EACH_VERSION','production_code_modified':False,
        'instrumentation':'TRANSPARENT_TIMING_PROXIES_NO_PREDICTIONS_REPLACED'}
    write(Path(run)/version/'resultado.json',result)
    errors=[r['audio'] for r in rows if r['item'].get('status')!='completado' or r['item'].get('report_error') or r['medium_state']=='ATTEMPT_FAILED' or r['item'].get('context_asr_recovery_error')]
    missing=[r['audio'] for r in rows if version=='r78' and not r['specialist_proof']['executed_and_source_bound']]
    result.update(errors=errors,specialist_not_proven=missing,status='VERIFIED_RUN' if not errors and not missing and batch.last_report_path else 'INCOMPLETE_OR_ERROR')
    write(Path(run)/version/'resultado.json',result)
    return 0 if result['status']=='VERIFIED_RUN' else 3


def comparison(run):
    from openpyxl import Workbook,load_workbook
    left=read(Path(run)/'r77/resultado.json');right=read(Path(run)/'r78/resultado.json')
    before={r['audio']:r for r in left['rows']};after={r['audio']:r for r in right['rows']}
    wb=Workbook();ws=wb.active;ws.title='Comparativo'
    headers=['Audio','Calidad r77','Calidad r78','Score r77','Score r78','Etiqueta r77','Etiqueta r78',
        'Cambio calidad','Cambio etiqueta','ASR diferente','Especialista r78 probado','Propuesta consumida',
        'Score conciliado','Errores r77','Errores r78','Motivo REVISAR r78','Penalizaciones r77','Penalizaciones r78',
        'Small r77 s','Small r78 s','Medium r77 s','Medium r78 s','Estado Medium r78',
        'MiniLM r78 s','Head r78 s','Privacidad r78 s','Intérprete r78 s inclusivo','Carga especialista r78 s','Especialista productivo r78 s inclusivo','Rúbrica r78 s','Puerta normativa r78 s','JSON completo r78']
    ws.append(headers)
    for name in sorted(set(before)|set(after)):
        a,b=before.get(name,{}),after.get(name,{})
        ia,ib=a.get('item',{}),b.get('item',{})
        ma,mb=ia.get('analytics_metadata',{}),ib.get('analytics_metadata',{})
        ca,cb=ia.get('classification',{}),ib.get('classification',{})
        sa=(ma.get('status_validation') or {}).get('detected_status');sb=(mb.get('status_validation') or {}).get('detected_status')
        texta=(ia.get('result') or {}).get('texto');textb=(ib.get('result') or {}).get('texto')
        t=a.get('timing',{});u=b.get('timing',{});p=b.get('specialist_proof',{})
        per=Path(run)/'r78/por_audio'/f'{Path(name).stem}.json';write(per,b)
        ws.append([name,ca.get('clasificacion'),cb.get('clasificacion'),ia.get('compliance_score'),ib.get('compliance_score'),sa,sb,
            ca.get('clasificacion')!=cb.get('clasificacion'),sa!=sb,texta!=textb,p.get('executed_and_source_bound'),p.get('proposal_consumed'),p.get('score_reconciled'),
            str(ia.get('message','')) if ia.get('status')=='error' else ia.get('report_error',''),
            str(ib.get('message','')) if ib.get('status')=='error' else ib.get('report_error',''),
            str(cb.get('motivo',''))[:32000],json.dumps(ma.get('penalties',[]),ensure_ascii=False)[:32000],json.dumps(mb.get('penalties',[]),ensure_ascii=False)[:32000],
            t.get('small_total'),u.get('small_total'),t.get('medium_total'),u.get('medium_total'),b.get('medium_state'),
            u.get('minilm'),u.get('specialist_head'),u.get('privacy_head'),u.get('interpretation_total'),u.get('specialist_load_or_reuse'),
            (mb.get('local_learned_runtime') or {}).get('seconds'),u.get('normative_rubric'),u.get('normative_gate'),str(per)])
    ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
    summary=wb.create_sheet('Alcance');summary.append(['Propiedad','Valor'])
    for row in [('Estado r77',left['status']),('Estado r78',right['status']),('Audios',len(after)),
        ('Exportación r77 s',left['export_seconds']),('Exportación r78 s',right['export_seconds']),
        ('Orden','r77 y después r78; caché de OS no controlada'),
        ('Atribución','Si el ASR difiere, el cambio no puede atribuirse solo al aprendizaje'),
        ('Tiempos','Small/Medium incluyen carga e IO; rúbrica y puerta separadas; no sumar medidas inclusivas'),
        ('Precisión humana','NO MEDIDA: sin adjudicación'),('Objetivo 500/8 h','NO VALIDADO')]:summary.append(row)
    wb.save(Path(run)/'COMPARATIVO_R77_R78.xlsx')
    check=load_workbook(Path(run)/'COMPARATIVO_R77_R78.xlsx',read_only=True);assert check['Comparativo'].max_row==len(after)+1;check.close()
    return (left['status']=='VERIFIED_RUN' and right['status']=='VERIFIED_RUN'
        and len(after)==20 and set(before)==set(after)
        and all(row.get('specialist_proof',{}).get('executed_and_source_bound') is True for row in after.values()))


def sample(config,run):
    folder=Path(config['audio_dir']).resolve();relation=Path(config['relation_excel']).resolve()
    if not folder.is_dir() or not relation.is_file():raise ValueError('Seleccione carpeta de audios y Excel existentes')
    if not Path(config['settings_dir']).is_dir():raise ValueError('Seleccione la carpeta data existente para conservar preferencias')
    for key in ('audio_dir','small','medium','specialist','settings_dir'):
        if not disjoint(run,config[key]):raise ValueError('La ejecución debe estar fuera de '+key)
    audios=sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in EXTENSIONS)[:20]
    if len(audios)!=20:raise ValueError('Se requieren al menos 20 audios; no se rellenará con ejemplos')
    if len({p.stem.casefold() for p in audios})!=20:raise ValueError('Nombres base duplicados: sus JSON colisionarían')
    target=Path(run)/'inputs/audios';target.mkdir(parents=True)
    inventory=[]
    for p in audios:
        digest=sha(p);shutil.copy2(p,target/p.name)
        if sha(target/p.name)!=digest:raise ValueError('Copia incompleta: '+p.name)
        inventory.append({'name':p.name,'source':str(p),'sha256':digest})
    shutil.copy2(relation,Path(run)/'inputs/relacion.xlsx')
    inventory.append({'name':'relacion.xlsx','source':str(relation),'sha256':sha(relation)})
    for name in ('app_settings.json','approval_rules.json'):
        p=Path(config['settings_dir'])/name
        if p.exists():
            digest=sha(p);dest=Path(run)/'inputs/preferences'/name;dest.parent.mkdir(exist_ok=True)
            shutil.copy2(p,dest)
            if sha(dest)!=digest:raise ValueError('Preferencias cambiaron al copiarlas')
            inventory.append({'name':name,'source':str(p),'sha256':digest})
    write(Path(run)/'originales.json',inventory)
    return inventory


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker',choices=['preflight','r77','r78']);parser.add_argument('--run',type=Path)
    parser.add_argument('--config',type=Path,default=ROOT/'config.local.json')
    args=parser.parse_args()
    if args.worker:
        try:return worker(args.worker,args.run)
        except Exception as error:
            write(args.run/args.worker/'ERROR.json',{'error':str(error),'traceback':traceback.format_exc(),'python':sys.version,'platform':platform.platform()})
            print('ERROR:',error,flush=True);return 2
    if sys.version_info<(3,11):raise ValueError('Se requiere Python 3.11 o superior compatible con sus pesos (hashlib.file_digest)')
    if sys.maxsize<=2**32:raise ValueError('Se requiere Python x64')
    if sys.platform=='win32' and sys.getwindowsversion().build<22000:
        raise ValueError('Este paquete está destinado a Windows 11 (build >= 22000)')
    manifest=package_integrity()
    if args.config.exists():config=read(args.config)
    else:
        print('Rutas existentes. No copie modelos ni modifique la instalación. Enter confirma cada ruta.')
        titles={'audio_dir':'Carpeta con 20 audios (si hay más, primeros 20 por nombre)',
            'relation_excel':'Excel de relación','small':'Carpeta Whisper Small CT2',
            'medium':'Carpeta Whisper Medium CT2','specialist':'Carpeta models de MiniLM/incremental',
            'settings_dir':'Carpeta data de su instalación actual (solo lectura)'}
        config={k:input(titles[k]+': ').strip().strip('"') for k in FIELDS}
        write(args.config,config)
    run=ROOT/'EJECUCIONES'/('piloto-'+time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]);run.mkdir(parents=True,exist_ok=False)
    print('Resultados privados:',run,flush=True);write(run/'config.json',config);write(run/'paquete.json',manifest)
    inventory=sample(config,run)
    def child(version):
        return subprocess.run([sys.executable,'-I','-B',str(ROOT/'validar.py'),'--worker',version,'--run',str(run)],cwd=run).returncode
    status=child('preflight')
    if status:
        print('BLOQUEADO. Consulte modelos.json o preflight/ERROR.json. No se ejecutaron llamadas.');return status
    codes={v:child(v) for v in ('r77','r78')}
    changed=[r['source'] for r in inventory if sha(r['source'])!=r['sha256']]
    models=read(run/'modelos.json');model_changes=[]
    for name in ('small','medium','incremental'):
        folder=config[name] if name!='incremental' else models['specialist_root']
        if files_snapshot(folder)!=models['components'][name]['files_sha256']:model_changes.append(name)
    ok=comparison(run) if all((run/v/'resultado.json').exists() for v in ('r77','r78')) else False
    result={'status':'VALIDATION_EXECUTED' if ok and all(c==0 for c in codes.values()) and not changed and not model_changes else 'INCOMPLETE_OR_ERROR',
        'worker_exit_codes':codes,'originals_changed':changed,'models_changed':model_changes,
        'windows11_executed':sys.platform=='win32' and sys.getwindowsversion().build>=22000,
        'platform':platform.platform(),'python':sys.version,'customer_audio_results_sent_externally':False,
        'human_accuracy_validated':False,'installer_generated':False,'versions':manifest['versions']}
    write(run/'RESUMEN.json',result)
    print(result['status'],'— resultados en',run)
    if (run/'COMPARATIVO_R77_R78.xlsx').exists():
        print('Abra COMPARATIVO_R77_R78.xlsx y RESUMEN.json')
    else:print('Sin comparativo completo: consulte RESUMEN.json y los ERROR.json de cada motor')
    return 0 if result['status']=='VALIDATION_EXECUTED' else 3


if __name__=='__main__':
    try:sys.exit(main())
    except Exception as error:
        print('ERROR:',error,file=sys.stderr);sys.exit(2)
