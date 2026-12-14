"""Aggregate the fixed labels. No model execution or private transcripts required."""
import json
from collections import Counter
from pathlib import Path
from statistics import mean,median

root = Path(__file__).resolve().parent
old = root.parent/'comparacion'
refs = {a:(label,indices,None) for rows in json.loads((old/'protocolo.json').read_text()).values()
        for a,rank,label,indices in rows}
refs.update(json.loads((root/'reserva.json').read_text()))


def stats(rows):
    def count(test):
        return sum(bool(test(r,*refs[r['case']])) for r in rows)
    times = sorted(r['seconds'] for r in rows)
    res = dict(n=len(rows),mean_s=round(mean(times),3),median_s=round(median(times),3),
               max_s=max(times))
    if 'label' in rows[0] or 'correct' in rows[0]:
        res.update(correct=count(lambda r,y,a,s:r.get('label')==y),
                   decisive_correct=count(lambda r,y,a,s:r.get('label')==y!='INCIERTO'),
                   supported=count(lambda r,y,a,s:r.get('label')==y and r.get('line',r.get('index')) in a),
                   uncertain=count(lambda r,y,a,s:r.get('label') in (None,'INCIERTO')),
                   false_commitments=count(lambda r,y,a,s:r.get('label')=='FIRME' and y!='FIRME'),
                   true_commitments=count(lambda r,y,a,s:r.get('label')==y=='FIRME'))
    if 'retrieval' in rows[0]:
        res.update(encoder_only=count(lambda r,y,a,s:r['retrieval']==y),
                   semantic_s=round(mean(r['semantic_s'] for r in rows),3),
                   privacy_review=count(lambda r,y,a,s:'PRIVACY' in r['conflicts']))
    if 'quality' in rows[0]:
        res.update(quality=dict(Counter(r['quality'] for r in rows)),
                   status_labeled=count(lambda r,y,a,s:s is not None),
                   status_match=count(lambda r,y,a,s:s and r['status']==s),
                   status_present=count(lambda r,y,a,s:r['status']),
                   false_convenio=count(lambda r,y,a,s:r['status']=='CONVENIO' and y!='FIRME'),
                   true_convenio=count(lambda r,y,a,s:r['status']=='CONVENIO' and y=='FIRME'))
    return res


def report():
    summary = {}
    for engine in ('r74','mini','xlmr','q15-4096','q3-16384','smol-4096'):
        folder = root if engine in ('r74','mini','xlmr') else old
        head,*rows = map(json.loads,(folder/(engine+'.jsonl')).read_text().splitlines())
        assert [r['case'] for r in rows]==list(refs)[:24 if folder==root else 12]
        assert not any(r.get('cache') for r in rows)
        result = dict(load_s=head['load_s'],rss_mib=round(max(r['peak_kib'] for r in rows)/1024,1),
                      common=stats(rows[:12]))
        if folder==root:
            result['unseen'] = stats(rows[12:])
            if engine=='r74':
                baseline = rows
            else:
                for field in ('quality','status'):
                    result[field+'_differences'] = [r['case'] for r,b in zip(rows,baseline) if r[field]!=b[field]]
        summary[engine]=result
    return summary


if __name__=='__main__':
    print(json.dumps(report(),indent=2))
