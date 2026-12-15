"""Measured real local inference on reconstruction holdouts, never called independent.

References are provisional assistant readings sealed before model predictions.
No source label, saved score or expected outcome is passed to either engine.
"""
import argparse
from collections import Counter,defaultdict
import resource
import time
from hechos import Path,json,rows,require,sha,units
from respaldo_privado import fingerprint
from integral import run,Detector
from app.models.transcriptions import TranscriptionModel
from validacion_independiente import confusion


def evaluate(root,round_name,arm,version=None):
    folder=root/'evaluation'/round_name
    reference=folder/'references.jsonl'
    require(fingerprint(reference)==(folder/'references.sha256').read_text().strip(),'Referencias cambiadas')
    refs={r['key']:r for r in rows(reference)}
    dest=folder/arm
    dest.mkdir(mode=0o700)
    start=time.perf_counter()
    model=Detector(root/'models',version,root/'vectors') if version else None
    setup=time.perf_counter()-start
    counts=Counter();by_intent=defaultdict(lambda:[0,0]);records=[]
    with (dest/'trazas.jsonl').open('x',encoding='utf8') as f:
        for row in rows(folder/'inputs.jsonl'):
            text=row['text'];ref=refs[row['key']]
            require(sha(text)==ref['text_sha256'],'Texto distinto del fijado')
            t=TranscriptionModel('audio.wav','',text,duration_seconds=0,segments=[])
            tick=time.perf_counter()
            output=run(t,{},model,paired=bool(model))
            elapsed=time.perf_counter()-tick
            result=output['result']
            counts['calls']+=1
            for field in ('role','intent'):
                if ref[field] is not None:
                    counts[field+'_n']+=1;counts[field+'_correct']+=result[field]==ref[field]
            if ref['intent'] is not None:
                by_intent[ref['intent']][0]+=result['intent']==ref['intent']
                by_intent[ref['intent']][1]+=1
            flag=(bool(output.get('trace',{}).get('privacy',{}).get('possible_disclosures')) if model else
                  bool(output['privacy'].get('confirmed_disclosure') or output['privacy'].get('review_required')))
            records.append(dict(alias=row['alias'],key=row['key'],role=result['role'],intent=result['intent'],
                                firm=result['firm'],possible_disclosure=flag,seconds=elapsed,
                                quality=result['quality']))
            f.write(json.dumps(dict(source=sha(text),key=row['key'],output=output,seconds=elapsed),ensure_ascii=False,default=str)+'\n')
            f.flush()
    truth=[refs[r['key']]['intent']=='FIRME' if refs[r['key']]['intent'] is not None else None for r in records]
    report=dict(arm=arm,model=model.model_id if model else None,calls=len(records),counts=counts,
        by_intent=dict(by_intent),commitments=confusion(truth,[r['firm'] for r in records]),
        privacy=confusion([refs[r['key']]['possible_disclosure'] for r in records],[r['possible_disclosure'] for r in records]),
        setup_s=setup,total_s=time.perf_counter()-start,median_s=sorted(r['seconds'] for r in records)[len(records)//2],
        peak_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,
        references_sha256=fingerprint(reference),inputs_sha256=fingerprint(folder/'inputs.jsonl'),
        source='REAL_TRANSCRIPTS_PREVIOUS_ASR',human_reference=False,historical_independence=False,
        original_weights_reproduced=False,audio_processed=False)
    (dest/'resumen.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    with (dest/'predicciones.jsonl').open('x') as f:
        for r in records:f.write(json.dumps(r)+'\n')
    require(fingerprint(reference)==(folder/'references.sha256').read_text().strip(),'Referencia alterada durante evaluación')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path);p.add_argument('round_name');p.add_argument('arm')
    p.add_argument('--version',type=Path)
    print(json.dumps(evaluate(**vars(p.parse_args())),indent=2))
