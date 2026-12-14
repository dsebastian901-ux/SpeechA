import json
from pathlib import Path
from statistics import mean,median
from collections import Counter

root=Path(__file__).resolve().parent
head,*rows=map(json.loads,(root/'lote.jsonl').read_text().splitlines())
assert len(rows)==53 and len({x['case'] for x in rows})==53
times=sorted(x['seconds'] for x in rows)
out=dict(n=len(rows),start_s=head['start_s'],total_s=round(sum(times)+head['start_s'],3),
         mean_s=round(mean(times),3),median_s=median(times),p95_s=times[50],max_s=max(times),
         peak_mib=round(max(x['peak_kib'] for x in rows)/1024,2),
         quality_deltas=sum(x['r74']!=x['candidate'] for x in rows),
         status_deltas=sum(x['status_changed'] for x in rows),
         r74=dict(Counter(x['r74'] for x in rows)),candidate=dict(Counter(x['candidate'] for x in rows)))
control=list(map(json.loads,(root/'control.jsonl').read_text().splitlines()))
for m in ('r74','mini','xlmr'):
    _,*results=map(json.loads,(root/(m+'.jsonl')).read_text().splitlines())
    assert len(results)==len(control)==24
    for key in ('status','quality'):
        out[m+'_'+key+'_vs_control']=[x['case'] for x,y in zip(results,control) if x[key]!=y[key]]
print(json.dumps(out,indent=2))
