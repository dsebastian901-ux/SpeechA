"""Private throughput benchmark. Never infer reference labels from prior reports."""
import sys
import json
import gzip
import resource
from time import perf_counter
from pathlib import Path
from cohort import ROOT,split_groups,transcription_with_saved_reviews
from app.conversation_core.hybrid import Hybrid
from tools.run_hybrid import compare


def select(files):
    items, records = [], []
    for path in files:
        with gzip.open(path) as f:
            for i in json.load(f)['items']:
                if (i.get('result') or {}).get('texto','').strip():
                    records.append(dict(text=transcription_with_saved_reviews(i).text,call_id=i['file_name']))
                    items.append(i)
    pool=sorted((g['group_sha256'],g['record']) for g in split_groups(records)
                if g['partition']=='RESERVED_TEST')
    previous=json.loads((ROOT.parent/'comparacion/protocolo.json').read_text())['reserved_test']
    excluded={row[1] for row in previous}
    holdout=[k for k,(_,i) in enumerate(pool) if k not in excluded and len(records[i]['text'])<=4500][:12]
    excluded.update(holdout)
    assert len(pool)==99 and len(excluded)==16
    return [items[i] for k,(_,i) in enumerate(pool) if k not in excluded][:53]


if __name__=='__main__':
    start=perf_counter()
    items=select(sys.argv[2:])
    engine=Hybrid(sys.argv[1],ROOT/'manifest.json','mini')
    print(json.dumps(dict(start_s=round(perf_counter()-start,3))),flush=True)
    for i,item in enumerate(items):
        tick=perf_counter()
        result=compare(engine,item)
        shadow=result['experiment']
        candidate=shadow['mrs']['candidate_result']
        assert not result['promotion_allowed'] and not shadow['reused']
        print(json.dumps(dict(case='L%02d'%(i+1),r74=result['r74_quality'],
                    candidate=candidate['classification'],status_changed=result['status_changed'],
                    seconds=round(perf_counter()-tick,4),peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)),flush=True)
