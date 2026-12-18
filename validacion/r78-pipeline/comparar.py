"""Frozen r76/r77/r78 inference in separate processes; never trains or annotates.

All detailed outputs belong outside Git. Missing models produce an explicit
blocked report, never zero-error metrics or an emulated prior version.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

SYSTEMS=('r76','r77','r78')

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def read(path):
    with path.open(encoding='utf-8-sig') as f:
        return [json.loads(line) for line in f if line.strip()]


def write(path,value):
    with path.open('x',encoding='utf-8') as f:
        json.dump(value,f,ensure_ascii=False,indent=2)


def fingerprint(root):
    return {p.relative_to(root).as_posix():digest(p)
            for p in sorted(root.rglob('*')) if p.is_file()}


def worker(args):
    root=args.root.resolve()
    sys.path.insert(0,str(root/'validacion/r76-continuidad-speech'))
    import validar as V
    # Load the actual frozen revision's Detector and run function, while
    # allowing weights to stay in a separate read-only local directory.
    inc=root/'validacion/r75-inteligencia-conversacional-20261213/especializado/incremental'
    sys.path.insert(0,str(inc))
    from integral import Detector,run
    from app.models.transcriptions import TranscriptionModel
    from types import SimpleNamespace
    models=args.models or args.private/'models'
    cache=None if args.cache=='none' else args.private/'vectors'
    engine=SimpleNamespace(_run=run,_transcription=TranscriptionModel,
        detector=Detector(models,models/'incremental/real01',cache))
    rows=read(args.private/'corpus/VALIDATION.jsonl')
    if args.cache=='none':
        engine.detector.features.cache=None
    else:
        for row in rows:engine.detector.features(row['text'])
    result=[]
    started=time.perf_counter()
    for row in rows:
        # No saved outcome, reference label, filename or Excel status is a
        # model input. Context must be provided as a separately verified link.
        t=engine._transcription('audio.wav','',row['text'],duration_seconds=0,segments=[])
        before=time.perf_counter()
        output=engine._run(t,{},engine.detector)
        p=V.project_prediction(output,'r76')
        p.update(key=row['key'],seconds=time.perf_counter()-before)
        result.append(p)
    with args.output.open('x',encoding='utf-8') as f:
        for row in result:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    write(args.output.with_suffix('.timing.json'),{
        'seconds':time.perf_counter()-started,'peak_rss_mib':V.peak_memory_mib(),
        'mode':'TEXT_ONLY','asr_measured':False,'cache':args.cache,'encoder_in_timing':args.cache=='none',
        'target_500_in_8h_verified':False})


def summarize(args):
    roots={s:getattr(args,s).resolve() for s in SYSTEMS}
    out=args.output.resolve()
    if any(out.is_relative_to(r) for r in roots.values()):
        raise ValueError('Private outputs must be outside repository checkouts')
    out.mkdir(parents=True,exist_ok=False)
    inputs=args.private/'corpus/VALIDATION.jsonl'
    rows=read(inputs)
    if len(rows)!=737 or len({r['key'] for r in rows})!=737:
        raise ValueError('Expected exactly the frozen 737 unique validation conversations')
    from modelos_locales import model_root
    models=model_root(args.models or args.private/'models')
    before=fingerprint(models)
    input_hash=digest(inputs)
    references_hash=digest(args.references) if args.references else None
    required=['mini/config.json','mini/tokenizer.json','mini/model_quint8_avx2.onnx',
              'incremental/real01/version.json','incremental/real01/hechos.int8.onnx']
    missing=[p for p in required if not (models/p).is_file()]
    from modelos_locales import inspect
    compatibility=inspect(models,probe=not missing)
    ready=not missing and compatibility['status']=='RUNTIME_COMPATIBLE'
    report={'schema':'mrs-r78-comparison-1','calls_available':len(rows),
        'inputs_sha256':input_hash,'models_before':before,
        'versions':{s:subprocess.check_output(['git','rev-parse','HEAD'],cwd=r,text=True).strip()
                    for s,r in roots.items()},
        'human_adjudicated':0,'historical_independence_verified':False,
        'training_performed':False,'reserved_set_used':False,
        'status':('BLOCKED_MISSING_MODELS' if missing else
                  'RUNNING' if ready else 'BLOCKED_MODEL_COMPATIBILITY'),
        'model_preflight':compatibility,
        'missing_model_files':missing,
        'incremental_state_available':(models/'incremental/real01/estado.npz').is_file(),
        'incremental_state_required_for_inference':False,'systems':None,'transitions':None,
        'human_metrics':None,'target_500_in_8h_verified':False,'cache':args.cache,
        'zero_false_commitments_criterion_met':None,
        'historical_references_metrics':None}
    if ready:
        predictions={}
        for system,root in roots.items():
            path=out/(system+'.jsonl')
            subprocess.run([sys.executable,str(Path(__file__).resolve()),'--worker',
                '--root',str(root),'--private',str(args.private),'--output',str(path),'--cache',args.cache,'--models',str(models)],check=True)
            predictions[system]=read(path)
        report['systems']={s:dict(Counter(r['quality'] for r in values))
                           for s,values in predictions.items()}
        keyed={s:{r['key']:r for r in values} for s,values in predictions.items()}
        report['transitions']=dict(Counter(' -> '.join(keyed[s][r['key']]['quality'] for s in SYSTEMS)
                                           for r in rows))
        if args.references:
            sys.path.insert(0,str(roots['r78']/'validacion/r76-continuidad-speech'))
            import validar as V
            refs=read(args.references)
            if len({r['key'] for r in refs})!=len(refs) or not {r['key'] for r in refs}<={r['key'] for r in rows}:
                raise ValueError('Reference keys invalid; no reference is altered or generated')
            human=[r for r in refs if r.get('human_verified') is True and r.get('origin')=='HUMAN_CONFIRMED']
            assisted=[r for r in refs if r not in human]
            if digest(args.references)!=references_hash:raise ValueError('References changed during evaluation')
            report['references_sha256']=references_hash
            report['human_adjudicated']=len(human)
            if human:report['human_metrics']={s:V.summarize_system(human,v) for s,v in predictions.items()}
            if human:
                cm=report['human_metrics']['r78']['categories']['convenios']
                report['zero_false_commitments_criterion_met']=(cm['fp']==0 and cm['tp']>0 and cm['unsupported']==0)
            if assisted:report['historical_references_metrics']={s:V.summarize_system(assisted,v) for s,v in predictions.items()}
        report['status']='EXECUTED_TEXT_ONLY'
    if digest(inputs)!=input_hash:raise ValueError('Validation partition changed during evaluation')
    report['models_unchanged']=before==fingerprint(models)
    if not report['models_unchanged']:raise ValueError('Trained model files changed during evaluation')
    write(out/'comparativo.json',report)
    from openpyxl import Workbook
    book=Workbook();sheet=book.active;sheet.title='Resumen'
    sheet.append(['estado','llamadas','adjudicadas','modelos_sin_cambios','500_en_8h_verificado'])
    sheet.append([report['status'],len(rows),report['human_adjudicated'],report['models_unchanged'],False])
    sheet=book.create_sheet('Distribucion');sheet.append(['sistema','clasificacion','cantidad'])
    for s,counts in (report['systems'] or {}).items():
        for category,count in counts.items():sheet.append([s,category,count])
    sheet=book.create_sheet('Bloqueos');sheet.append(['archivo_modelo_faltante'])
    for item in missing:sheet.append([item])
    book.save(out/'comparativo.xlsx')
    print(json.dumps({'status':report['status'],'calls':len(rows),'missing_model_files':missing,
                      'models_unchanged':report['models_unchanged']}))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--private',type=Path,required=True)
    p.add_argument('--models',type=Path,help='Existing local models directory or private root; no copy or training')
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--r76',type=Path);p.add_argument('--r77',type=Path);p.add_argument('--r78',type=Path)
    p.add_argument('--cache',choices=['none','warm'],default='none')
    p.add_argument('--references',type=Path,help='Existing sealed references; never regenerated')
    p.add_argument('--worker',action='store_true');p.add_argument('--root',type=Path)
    args=p.parse_args()
    if args.worker:worker(args)
    elif not all(getattr(args,s) for s in SYSTEMS):p.error('Provide all three frozen checkouts')
    else:summarize(args)
if __name__=='__main__':main()
