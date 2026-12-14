"""One invocation per arm, no reference values provided to either predictor."""
from reserva import *
from time import perf_counter
from collections import Counter
from statistics import median
from app.services.conversation_evidence import normalize
import resource


def evaluate(arm,private,models,version,files):
    require(arm in ('r74','r75'),'Brazo inválido')
    items=load(private,models,version,files)
    require(fingerprint(HERE/'lectura.json')==(HERE/'lectura.sha256').read_text().strip(),'Lectura alterada')
    dest=private/'final'/arm
    dest.mkdir(mode=0o700,parents=True)
    start=perf_counter()
    from integral import run,Detector
    model=Detector(models,version) if arm=='r75' else None
    setup=perf_counter()-start
    results={}
    for key in IDS:
        row=items[key]
        context=row['item'].get('relation') or {}
        note=next((v for source in (context,context.get('datos_excel_original') or {},row['item'])
                   for k,v in source.items() if normalize(k).replace('_',' ') in
                   ('nota','notas','comentarios','nota de gestion','observaciones','gestion notas')
                   and isinstance(v,str) and v.strip()),None)
        tick=perf_counter()
        out=run(row['transcription'],context,model,note)
        elapsed=perf_counter()-tick
        with (dest/(key+'.json')).open('x') as f:
            json.dump(out,f,ensure_ascii=False,default=str)
        result=out['result']
        intent=result['intent']
        result['negotiation']=intent if intent in ('FIRME','RECHAZO','TENTATIVO','REPORTADO') else 'SIN_PLAN'
        result.update(seconds=round(elapsed,5),indices=out['evidence'],segments=len(row['transcription'].segments or []),
                      note=bool(note),asr='CHECKPOINT',changes=len(out.get('trace',{}).get('revisions',[])),
                      linked=sum('context_prediction' in r for r in out.get('trace',{}).get('events',[])))
        results[key]=result
    times=[r['seconds'] for r in results.values()]
    report=dict(arm=arm,setup_s=setup,total_s=setup+sum(times),median_s=median(times),
                peak_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,calls=results)
    (dest/'result.json').write_text(json.dumps(report,indent=2))


def summarize(private):
    refs=json.loads((HERE/'lectura.json').read_text())
    require(list(refs)==IDS,'Lectura incompleta')
    comparison={}
    for arm in ['r74','r75']:
        data=json.loads((private/'final'/arm/'result.json').read_text())
        results=data['calls']
        require(list(results)==IDS,'Faltan predicciones')
        stats={}
        for j,field in enumerate(['role','intent','negotiation','status']):
            pairs=[(normalize(results[k][field]),normalize(v[j])) for k,v in refs.items() if v[j] is not None]
            stats[field]=[sum(a==b for a,b in pairs),len(pairs)]
        firm=Counter()
        overlap=selected=covered=gold=0
        for key,r in results.items():
            role,intent,plan,status,indices=refs[key]
            if plan is not None:
                firm[('TP' if r['firm'] else 'FN') if plan=='FIRME' else ('FP' if r['firm'] else 'TN')]+=1
            if indices:
                hit=set(indices)&set(r['indices'])
                covered+=bool(hit)
                overlap+=len(hit)
                selected+=len(r['indices'])
                gold+=len(indices)
        data.update(matches=stats,commitments=dict(firm),quality=Counter(r['quality'] for r in results.values()),
                    evidence=dict(overlap=overlap,selected=selected,gold=gold,covered=covered,
                                  n=sum(bool(v[4]) for v in refs.values())))
        comparison[arm]=data
    return comparison


if __name__=='__main__':
    arm=sys.argv[1]
    if arm=='summary':
        print(json.dumps(summarize(Path(sys.argv[2])),indent=2))
    else:
        private,models,version,*files=map(Path,sys.argv[2:])
        evaluate(arm,private,models,version,files)
