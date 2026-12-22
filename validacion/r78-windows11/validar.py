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
if __name__=='__main__':
    sys.dont_write_bytecode=True
    sys.pycache_prefix=str(ROOT/('.no-cache-'+uuid.uuid4().hex))
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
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


def normalize_config(config):
    from baseline import directory
    if not isinstance(config,dict):raise ValueError('La configuración debe ser un objeto JSON')
    result=dict(config)
    for key in ('audio_dir','small','medium','specialist','settings_dir'):
        result[key]=str(directory(config.get(key),key,model=key in ('small','medium')))
    value=config.get('relation_excel')
    if not isinstance(value,str) or not value.strip():raise ValueError('relation_excel: indique un archivo Excel')
    relation=Path(value.strip().strip('"')).expanduser().resolve()
    if not relation.is_file() or relation.suffix.lower() not in ('.xlsx','.xlsm'):
        raise ValueError('relation_excel: no existe el archivo Excel exacto')
    result['relation_excel']=str(relation)
    for key in ('approved_baseline','trusted_hashes','policy_history'):
        if key in result:
            value=result[key]
            if not isinstance(value,str) or not Path(value).is_file():raise ValueError(key+': archivo de referencia inexistente')
            result[key]=str(Path(value).resolve())
    if result.get('approved_baseline'):
        digest=result.get('approved_baseline_sha256')
        if not isinstance(digest,str) or sha(result['approved_baseline'])!=digest:
            raise ValueError('La aprobación no coincide con approved_baseline_sha256; no se aceptará otro contenido')
    return result


def freeze_baseline(config,run,inventory):
    if not config.get('approved_baseline'):return config
    from baseline import load_approval
    original=Path(config['approved_baseline']).resolve()
    if sha(original)!=config.get('approved_baseline_sha256'):raise ValueError('Aprobación cambió antes de congelarla')
    _,_,proposal=load_approval(original)
    target=Path(run)/'inputs/baseline';target.mkdir()
    for source in (proposal,original):
        digest=sha(source);shutil.copy2(source,target/source.name)
        if sha(target/source.name)!=digest:raise ValueError('Registro de aprobación cambió durante su copia')
        inventory.append({'name':source.name,'source':str(source),'sha256':digest})
    result=dict(config);result['approved_baseline']=str(target/original.name)
    write(Path(run)/'originales.json',inventory)
    return result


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


def guard_module():
    folder=ROOT if (ROOT/'identidad_real01.py').is_file() else ROOT.parent/'r78-validacion-portable'
    sys.path.insert(0,str(folder))
    import identidad_real01
    return identidad_real01


def verify_models(config):
    """Existing model validators plus real technical forward probes, no audio evidence."""
    # Importar dentro de cada bloque: una dependencia ausente debe producir
    # BLOCKED_MODELS con causa, no tumbar el preflight sin modelos.json.
    result={'components':{},'errors':[],'downloads':False,'training':False,
            'probe_scope':'TECHNICAL_COMPATIBILITY_NOT_CUSTOMER_AUDIO_OR_ACCURACY'}
    trusted=read(config['trusted_hashes']) if config.get('trusted_hashes') else {}
    for name in ('small','medium'):
        try:
            from app.services.local_model_catalog import inspect_model,imported_model_info
            from faster_whisper import WhisperModel
            import numpy as np
            folder=Path(config[name]).resolve();before=files_snapshot(folder)
            architecture=inspect_model(folder,name)
            receipt=imported_model_info(folder,verify=True)
            expected=(receipt or {}).get('files_sha256') or trusted.get(name)
            reference={'basis':'EXISTING_LOCAL_RECEIPT_OR_SUPPLIED_HISTORICAL_HASHES',
                'independent_origin_authenticity_proven':False}
            if expected is None and config.get('approved_baseline'):
                from baseline import approved_reference
                if sha(config['approved_baseline'])!=config.get('approved_baseline_sha256'):
                    raise ValueError('Falta o no coincide SHA-256 de la aprobación nueva')
                expected,reference=approved_reference(config['approved_baseline'],name,folder)
            if not isinstance(expected,dict) or not {'model.bin','config.json','tokenizer.json'}<=expected.keys():
                raise ValueError('Falta referencia SHA-256 de '+name+'. Use referencia histórica verificable o el procedimiento explícito de baseline NUEVA aprobada. No se acepta una propuesta sin aprobar.')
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
                'files_sha256':before,'integrity_basis':reference['basis'],'reference':reference,
                'independent_origin_authenticity_proven':False,'real_forward_probe':True}
        except Exception as error:
            result['components'][name]={'state':'ERROR','error':str(error)}
            result['errors'].append(name+': '+str(error))
    try:
        import numpy as np
        from app.conversation_core.sequential.detector import Detector
        root=Path(config['specialist']).resolve()
        if (root/'models').is_dir():root=root/'models'
        guard=guard_module();head_path=root/'incremental/real01/hechos.int8.onnx'
        result['identity_real01']={'expected_sha256':guard.REAL01_SHA256,'observed_sha256':sha(head_path) if head_path.is_file() else None,'path':str(head_path)}
        guard.archivo_real01(head_path)
        receipts=guard.instalar_guardia_onnx()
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
        if not receipts:raise ValueError('No existe recibo de ejecución real01 de la sesión cargada')
        result['specialist_root']=str(root)
        result['components']['minilm']={'state':'VERIFIED_AND_PROBED','features_shape':list(x.shape),
            'repository':'sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2',
            'revision':'e8f8c211226b894fcb81acc59f3b34ba3efd5f42','license':'Apache-2.0',
            'identity_checked_against_bundled_manifest':True}
        result['components']['incremental']={'state':'VERIFIED_AND_PROBED','model_id':detector.model_id,
            'files_sha256':before,'privacy_head_present':detector.privacy is not None,
            'loaded_real01_sessions':receipts,'authorized_real01_sha256':guard.REAL01_SHA256,'incremental_npz_required_for_inference':False,'independent_training_provenance_proven':False}
    except Exception as error:
        for name in ('minilm','incremental'):
            result['components'][name]={'state':'ERROR','error':str(error)}
        result['errors'].append('minilm/incremental: '+str(error))
    result['status']='READY' if not result['errors'] else 'BLOCKED_MODELS'
    return result


def specialist_proof(item,events,model_id):
    meta=item.get('analytics_metadata') or {};runtime=meta.get('local_learned_runtime') or {}
    learned=meta.get('learned_conversation') or {};trace=learned.get('trace') or {}
    raw=str((item.get('result') or {}).get('texto') or '')
    raw_sha=hashlib.sha256(raw.encode()).hexdigest()
    head=sum(e.get('calls',0) for e in events if e['stage']=='specialist_head' and e.get('ok') is True)
    encoder=sum(e.get('calls',0) for e in events if e['stage']=='minilm' and e.get('ok') is True)
    receipt=runtime.get('execution_receipt');lineage=runtime.get('source_lineage')
    lineage_ok=False;effective_sha=raw_sha
    if lineage:
        from app.services.specialist_execution import verify_lineage
        lineage_ok=verify_lineage(raw,lineage)
        effective_sha=lineage.get('effective_sha256')
    else:lineage_ok=trace.get('source')==raw_sha
    checks={'runtime_executed':runtime.get('status')=='EXECUTED',
        'runtime_model_matches':runtime.get('model_id')==model_id,
        'stored_model_matches':learned.get('model_id')==model_id,
        'source_lineage_verified':lineage_ok,'trace_input_matches':trace.get('source')==effective_sha}
    if receipt is not None:
        head=(receipt.get('operations',{}).get('specialist') or {}).get('successful_calls',0)
        encoder=(receipt.get('operations',{}).get('minilm') or {}).get('successful_calls',0)
        checks.update(receipt_model_matches=receipt.get('model_id')==model_id,
            receipt_input_matches=receipt.get('input_sha256')==effective_sha,
            actual_neural_execution=receipt.get('actual_neural_execution_proven') is True)
    checks.update(successful_head_calls=head>0,successful_encoder_calls=encoder>0)
    checked=all(checks.values());failures=[k for k,v in checks.items() if not v]
    status=('PROVEN' if checked else 'NO_USEFUL_ASR_TEXT' if not raw.strip()
        else 'PRODUCT_ERROR' if item.get('status')=='error' else 'NOT_PROVEN')
    return {'executed_and_source_bound':checked,'state':status,'failed_checks':failures,'checks':checks,
        'head_calls':head,'encoder_calls':encoder,'raw_source_sha256':raw_sha,
        'effective_source_sha256':effective_sha,'source_sha256':trace.get('source'),'model_id':runtime.get('model_id'),
        'receipt_basis':'PRODUCT_REAL_ONNX_OPERATIONS' if receipt is not None else 'LEGACY_EXTERNAL_TIMERS',
        'source_lineage':lineage,'proposal_generated':bool(trace.get('resolution')),
        'proposal_consumed':bool(learned.get('source_proposal_consumed')),
        'proposal_evidence':(trace.get('integration') or {}).get('evidence') or [],
        'evidence_consumed':((trace.get('integration') or {}).get('evidence') or []) if learned.get('source_proposal_consumed') else [],
        'interpretation_fields_updated':(trace.get('integration') or {}).get('fields_updated') or [],
        'privacy_alerts_propagated':(trace.get('integration') or {}).get('privacy_alerts_propagated',0),
        'attempt_evidence_indices':(meta.get('penalty_reconciliation') or {}).get('evidence_indices') or [],
        'rubric_reexecuted':(meta.get('penalty_reconciliation') or {}).get('rubric_reexecuted') is True,
        'normative_decision':trace.get('normative_decision'),
        'quality_changed_after_specialist_pass':bool((trace.get('integration') or {}).get('quality_changed')),
        'causal_improvement_proven':False,
        'quality_change_scope':'Final product gate includes context, duration and CCC; execution alone does not prove causal improvement',
        'score_reconciled':bool((meta.get('penalty_reconciliation') or {}).get('score_changed')),
        'roles_consumed_by_ccc_policy':checked and any(e.get('role_source')=='EXISTING_SOURCE_BOUND_SPECIALIST_ESTIMATE'
            for e in (meta.get('bradescard_policy_validation') or {}).get('evidence',[]))}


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
                if not isinstance(getattr(inner,'raw_session',inner),ort.InferenceSession):raise TypeError('No es una sesión ONNX Runtime real')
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
    for name in ('app_settings.json','approval_rules.json','bradescard_policy_history.json'):
        old=Path(run)/'inputs/preferences'/name
        if old.is_file():shutil.copy2(old,profile/name)
    settings=read(profile/'app_settings.json') if (profile/'app_settings.json').is_file() else {}
    settings.update(whisper_model='small',whisper_device='cpu',whisper_compute_type='int8')
    write(profile/'app_settings.json',settings)
    os.environ['MRS_CONVERSATIONAL_MODELS']=verified['specialist_root']
    model_id=verified['components']['incremental']['model_id']
    events,current=install_timers(version,model_id)
    receipts=guard_module().instalar_guardia_onnx(lambda:current['audio']) if version=='r78' else []
    if version=='r78':guard_module().archivo_real01(Path(verified['specialist_root'])/'incremental/real01/hechos.int8.onnx')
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
        if version=='r78':
            proof['loaded_real01_sessions']=[r for r in receipts if r.get('audio')==name]
            proof['loaded_real01_verified']=bool(proof['loaded_real01_sessions'])
            proof['executed_and_source_bound']=bool(proof['executed_and_source_bound'] and proof['loaded_real01_verified'])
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
    # Un audio sin texto útil no ejecuta el especialista por diseño
    # (SKIPPED_NO_TEXT): no es un fallo del piloto ni prueba de ejecución.
    # Se reporta aparte y no convierte una corrida correcta en salida 3.
    no_text=[r['audio'] for r in rows if version=='r78'
        and r['specialist_proof'].get('state')=='NO_USEFUL_ASR_TEXT'
        and ((r['item'].get('analytics_metadata') or {}).get('local_learned_runtime') or {}).get('status')=='SKIPPED_NO_TEXT']
    missing=[r['audio'] for r in rows if version=='r78' and not r['specialist_proof']['executed_and_source_bound']
        and r['audio'] not in no_text]
    result.update(errors=errors,specialist_not_proven=missing,specialist_skipped_no_text=no_text,execution_diagnostics={r['audio']:r['specialist_proof'] for r in rows},status='VERIFIED_RUN' if not errors and not missing and batch.last_report_path else 'INCOMPLETE_OR_ERROR')
    write(Path(run)/version/'resultado.json',result)
    return 0 if result['status']=='VERIFIED_RUN' else 3


def comparison(run):
    from openpyxl import Workbook,load_workbook
    left=read(Path(run)/'r77/resultado.json');right=read(Path(run)/'r78/resultado.json')
    before={r['audio']:r for r in left['rows']};after={r['audio']:r for r in right['rows']}
    wb=Workbook();ws=wb.active;ws.title='Comparativo'
    headers=['Audio','Calidad r77','Calidad r78','Score r77','Score r78','Etiqueta r77','Etiqueta r78',
        'Política r77','Política r78','Motivos CCC r78','Motivo CCC registrado','Pregunta CCC','Incumplimiento CCC',
        'Roles especialista en CCC','Cambio calidad','Cambio etiqueta','ASR diferente','Especialista r78 probado','Propuesta consumida',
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
            (ma.get('bradescard_policy_validation') or {}).get('policy_version','LEGACY_MRS'),
            (mb.get('bradescard_policy_validation') or {}).get('policy_version','LEGACY_MRS'),
            json.dumps((mb.get('bradescard_policy_validation') or {}).get('client_reasons',[]),ensure_ascii=False),
            (mb.get('bradescard_policy_validation') or {}).get('reason_registered'),
            (mb.get('bradescard_policy_validation') or {}).get('question_asked'),
            (mb.get('bradescard_policy_validation') or {}).get('normative_noncompliance'),p.get('roles_consumed_by_ccc_policy'),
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
        ('Atribución','Si difieren ASR o política, el cambio no puede atribuirse solo al aprendizaje'),
        ('Tiempos','Small/Medium incluyen carga e IO; rúbrica y puerta separadas; no sumar medidas inclusivas'),
        ('Precisión humana','NO MEDIDA: sin adjudicación'),('Objetivo 500/8 h','NO VALIDADO')]:summary.append(row)
    if (Path(run)/'modelos.json').exists():
        provenance=wb.create_sheet('Referencia Whisper')
        provenance.append(['Modelo','Base de integridad','Aprobación','Operador','UTC','Autenticidad histórica acreditada'])
        models=read(Path(run)/'modelos.json')
        for name in ('small','medium'):
            r=(models['components'].get(name) or {}).get('reference') or {}
            provenance.append([name,r.get('basis'),r.get('approval_id'),r.get('operator'),r.get('approved_utc'),False])
    wb.save(Path(run)/'COMPARATIVO_R77_R78.xlsx')
    check=load_workbook(Path(run)/'COMPARATIVO_R77_R78.xlsx',read_only=True);assert check['Comparativo'].max_row==len(after)+1;check.close()
    return (left['status']=='VERIFIED_RUN' and right['status']=='VERIFIED_RUN'
        and len(after)==(read(Path(run)/'config.json') if (Path(run)/'config.json').is_file() else {}).get('sample_size',20) and set(before)==set(after)
        and all((row.get('specialist_proof',{}).get('executed_and_source_bound') is True and row.get('specialist_proof',{}).get('loaded_real01_verified') is True and any(r.get('sha256_cargado')==guard_module().REAL01_SHA256 and r.get('ejecutada') is True for r in row.get('specialist_proof',{}).get('loaded_real01_sessions',[])))
            or row.get('specialist_proof',{}).get('state')=='NO_USEFUL_ASR_TEXT' for row in after.values()))


def sample(config,run):
    folder=Path(config['audio_dir']).resolve();relation=Path(config['relation_excel']).resolve()
    if not folder.is_dir() or not relation.is_file():raise ValueError('Seleccione carpeta de audios y Excel existentes')
    if not Path(config['settings_dir']).is_dir():raise ValueError('Seleccione la carpeta data existente para conservar preferencias')
    for key in ('audio_dir','small','medium','specialist','settings_dir'):
        if not disjoint(run,config[key]):raise ValueError('La ejecución debe estar fuera de '+key)
    size=config.get('sample_size',20)
    if size not in (20,23):raise ValueError('Muestra autorizada: 20 o 23 audios reales')
    audios=sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in EXTENSIONS)[:size]
    if len(audios)!=size:raise ValueError(f'Se requieren al menos {size} audios; no se rellenará con ejemplos')
    if len({p.stem.casefold() for p in audios})!=size:raise ValueError('Nombres base duplicados: sus JSON colisionarían')
    target=Path(run)/'inputs/audios';target.mkdir(parents=True)
    inventory=[]
    for p in audios:
        digest=sha(p);shutil.copy2(p,target/p.name)
        if sha(target/p.name)!=digest:raise ValueError('Copia incompleta: '+p.name)
        inventory.append({'name':p.name,'source':str(p),'sha256':digest})
    shutil.copy2(relation,Path(run)/'inputs/relacion.xlsx')
    inventory.append({'name':'relacion.xlsx','source':str(relation),'sha256':sha(relation)})
    for name in ('app_settings.json','approval_rules.json','bradescard_policy_history.json'):
        p=Path(config['settings_dir'])/name
        if p.exists():
            digest=sha(p);dest=Path(run)/'inputs/preferences'/name;dest.parent.mkdir(exist_ok=True)
            shutil.copy2(p,dest)
            if sha(dest)!=digest:raise ValueError('Preferencias cambiaron al copiarlas')
            inventory.append({'name':name,'source':str(p),'sha256':digest})
    if config.get('policy_history'):
        chosen=Path(config['policy_history']).resolve()
        previous=Path(config['settings_dir'])/'bradescard_policy_history.json'
        if previous.is_file():
            old=read(previous).get('revisions',[]);new=read(chosen).get('revisions',[])
            if new[:len(old)]!=old:raise ValueError('El historial nuevo debe conservar las revisiones anteriores, sin reescribirlas')
        dest=Path(run)/'inputs/preferences/bradescard_policy_history.json';dest.parent.mkdir(exist_ok=True)
        digest=sha(chosen);shutil.copy2(chosen,dest)
        if sha(dest)!=digest:raise ValueError('Historial de política cambió al congelarlo')
        inventory.append({'name':'selected_policy_history','source':str(chosen),'sha256':digest})
    write(Path(run)/'originales.json',inventory)
    return inventory


def windows11_client(platform_name=None,version=None):
    platform_name=sys.platform if platform_name is None else platform_name
    if platform_name!='win32':return False
    version=sys.getwindowsversion() if version is None else version
    return version.build>=22000 and version.product_type==1


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cantidad',type=int,choices=(20,23),default=20)
    parser.add_argument('--worker',choices=['preflight','r77','r78']);parser.add_argument('--run',type=Path)
    parser.add_argument('--config',type=Path,default=ROOT/'config.local.json')
    args=parser.parse_args()
    if args.worker:
        package_integrity()
        try:return worker(args.worker,args.run)
        except Exception as error:
            write(args.run/args.worker/'ERROR.json',{'error':str(error),'traceback':traceback.format_exc(),'python':sys.version,'platform':platform.platform()})
            print('ERROR:',error,flush=True);return 2
    if sys.version_info<(3,11):raise ValueError('Se requiere Python 3.11 o superior compatible con sus pesos (hashlib.file_digest)')
    if sys.maxsize<=2**32:raise ValueError('Se requiere Python x64')
    if sys.platform=='win32' and not windows11_client():
        raise ValueError('Este paquete está destinado a Windows 11 cliente (build >= 22000); Windows Server no equivale a esa validación')
    manifest=package_integrity()
    print('MRS r78 | paquete '+str(manifest.get('package_version'))+' | commit '+manifest['versions']['r78'],flush=True)
    if args.config.exists():config=normalize_config(read(args.config))
    else:
        print('Rutas existentes. No copie modelos ni modifique la instalación. Enter confirma cada ruta.')
        titles={'audio_dir':f'Carpeta con {args.cantidad} audios reales',
            'relation_excel':'Excel de relación','small':'Carpeta Whisper Small CT2',
            'medium':'Carpeta Whisper Medium CT2','specialist':'Carpeta models de MiniLM/incremental',
            'settings_dir':'Carpeta data de su instalación actual (solo lectura)'}
        from baseline import directory
        config={}
        for key in FIELDS:
            while True:
                value=input(titles[key]+': ').strip()
                try:
                    if key=='relation_excel':
                        candidate=Path(value.strip('"')).expanduser().resolve()
                        if not candidate.is_file() or candidate.suffix.lower() not in ('.xlsx','.xlsm'):
                            raise ValueError('Seleccione únicamente la ruta de un Excel existente')
                        config[key]=str(candidate)
                    else:config[key]=str(directory(value,key,model=key in ('small','medium')))
                    break
                except ValueError as error:print('RUTA RECHAZADA:',error)
        config=normalize_config(config)
        write(args.config,config)
    if not config.get('approved_baseline'):
        # Reconocer la aprobación existente del piloto aislado (19-dic-2026)
        # sin pedir otra ni autorizar hashes nuevos. Si el registro original
        # no está en esta computadora, se documenta y se bloquea antes de
        # procesar; si está pero no coincide, también bloquea.
        from baseline import discover_known_approval
        found,detail=discover_known_approval(config['small'],config['medium'],config)
        if found is None:
            print('BLOQUEADO_BASELINE: '+detail['motivo'],file=sys.stderr)
            print('Proposal ID buscado: '+detail['proposal_id']+' | Approval ID buscado: '+detail['approval_id']+' | Scope: '+detail['scope'],file=sys.stderr)
            print('No se creó ninguna aprobación nueva. Se continúa solo al preflight para dejar modelos.json BLOCKED_MODELS; no se procesará ningún audio.',file=sys.stderr)
            config['baseline_discovery']=detail
        else:
            approval_file,approval_sha,detail=found
            config['approved_baseline']=str(approval_file)
            config['approved_baseline_sha256']=approval_sha
            config=normalize_config(config)
            write(args.config,config)
            print('Baseline aprobada reconocida (piloto aislado r78): approval_id='+detail['approval_id']+' proposal_id='+detail['proposal_id']+' scope='+detail['scope'],flush=True)
    config['sample_size']=args.cantidad
    run=ROOT/'EJECUCIONES'/('piloto-'+time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]);run.mkdir(parents=True,exist_ok=False)
    print('Resultados privados:',run,flush=True);write(run/'config.json',config);write(run/'paquete.json',manifest)
    inventory=sample(config,run)
    config=freeze_baseline(config,run,inventory);write(run/'config.json',config)
    def child(version):
        return subprocess.run([sys.executable,'-I','-X','utf8','-B',str(ROOT/'validar.py'),'--worker',version,'--run',str(run)],cwd=run).returncode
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
        'windows11_executed':windows11_client(),
        'platform':platform.platform(),'python':sys.version,'customer_audio_results_sent_externally':False,
        'cierre_operativo':False,'real_audio_count_required':args.cantidad,'human_accuracy_validated':False,'installer_generated':False,'versions':manifest['versions']}
    result['whisper_references']={name:models['components'][name].get('reference') for name in ('small','medium')}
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
