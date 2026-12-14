"""Audita los registros anonimizados sin cargar los checkpoints ni los modelos."""
import json
from pathlib import Path
from statistics import median

root = Path(__file__).resolve().parent
protocol = json.loads((root/'protocolo.json').read_text())
cases = {key:(label,anchors) for rows in protocol.values() for key,_,label,anchors in rows}


def summarize(path):
    head,*rows = map(json.loads,path.read_text().splitlines())
    assert list(cases) == [r['case'] for r in rows]
    for r in rows:
        expected, indices = cases[r['case']]
        assert r['correct'] == (r.get('label') == expected)
        assert r['anchor'] == (r.get('index') in indices)
        assert r['supported'] == (r['correct'] and r['anchor'])
        assert r['completion_tokens'] <= 12
    times = sorted(r['seconds'] for r in rows)
    stats = dict(model=head['model'], context=head['context'], load_s=head['load_s'],
                 median_s=round(median(times),3), max_s=max(times),
                 mean_s=round(sum(times)/len(rows),3),
                 rss_mib=round(max(r['peak_kib'] for r in rows)/1024,1),
                 prompt=sum(r['prompt_tokens'] for r in rows),
                 generated=sum(r['completion_tokens'] for r in rows))
    for phase, subset in [('validation', rows[:8]),('reserved',rows[8:]),('all',rows)]:
        stats[phase] = {key:sum(r[key] for r in subset) for key in ('correct','anchor','supported')}
        stats[phase]['false_firm'] = sum(r.get('label')=='FIRME' and not r['correct'] for r in subset)
    return stats


if __name__ == '__main__':
    print(json.dumps([summarize(root/(name+'.jsonl')) for name in
        ('q15-4096','smol-4096','q3-16384')],indent=2))
