import json
from pathlib import Path
from collections import Counter
from statistics import mean,median

here=Path(__file__).resolve().parent
def report():
    head,*rows=map(json.loads,(here/'prueba.jsonl').read_text().splitlines())
    refs=json.loads((here/'hipotesis.json').read_text())
    protocol=json.loads((here/'protocolo.json').read_text())
    assert [r['id'] for r in rows]==list(refs)==protocol['blind_test']
    assert not any(r['promotion_allowed'] for r in rows)
    flags=json.loads((here/'heads.json').read_text())['flags']
    result={}
    for stage in protocol['stages']:
        pairs=[(r['predictions'][stage],refs[r['id']]) for r in rows]
        result[stage]=dict(correct=sum(p['label']==y[0] for p,y in pairs),
            with_line=sum(p['label']==y[0] and p['line'] in y[1] for p,y in pairs) if stage!='media' else None,
            role=sum(p['role']==y[2] for p,y in pairs if y[2]),
            role_n=sum(bool(y[2]) for p,y in pairs),
            firm_tp=sum(p['label']==y[0]=='FIRME' for p,y in pairs),
            firm_fp=sum(p['label']=='FIRME' and y[0]!='FIRME' for p,y in pairs),
            predicted=Counter(p['label'] for p,y in pairs),
            flags={f:dict(Counter(('tp' if p['flags'][i]=='1' else 'fn') if y[3][i]=='1'
                    else ('fp' if p['flags'][i]=='1' else 'tn') for p,y in pairs if y[3][i]!='?'))
                   for i,f in enumerate(flags)})
    for engine in ('r74','shadow'):
        result[engine]=dict(quality=Counter(r[engine]['quality'] for r in rows),
            status_n=sum(bool(y[4]) for y in refs.values()),
            status_match=sum(r[engine]['status']==refs[r['id']][4] for r in rows),
            convenio_tp=sum(r[engine]['status']=='CONVENIO' and refs[r['id']][0]=='FIRME' for r in rows),
            convenio_fp=sum(r[engine]['status']=='CONVENIO' and refs[r['id']][0]!='FIRME' for r in rows))
    result.update(n=len(rows),reference=Counter(y[0] for y in refs.values()),
        role_injected=sum(r['role_injected'] for r in rows),
        changes=[r['id'] for r in rows if r['r74']!=r['shadow']],
        peak_mib=round(max(r['peak_kib'] for r in rows)/1024,2),load_s=head['load_s'])
    for field in ('semantic_s','total_s'):
        times=[r[field] for r in rows]
        result[field]=dict(mean=round(mean(times),4),median=round(median(times),4),max=max(times))
    return result

if __name__=='__main__':
    print(json.dumps(report(),indent=2))
