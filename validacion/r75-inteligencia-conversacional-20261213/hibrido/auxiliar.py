"""Retrospective replay of saved predictions, without importing generative runtimes."""
from informe import root,old,stats,json


def replay():
    for encoder in ('mini','xlmr'):
        base=list(map(json.loads,(root/(encoder+'.jsonl')).read_text().splitlines()))[1:13]
        for model in ('q15-4096','q3-16384','smol-4096'):
            aux=list(map(json.loads,(old/(model+'.jsonl')).read_text().splitlines()))[1:]
            for verify in (False,True):
                joined=[]
                called=0
                seconds=0
                for r,g in zip(base,aux,strict=True):
                    assert r['case']==g['case']
                    row=dict(r)
                    if r['label']=='INCIERTO':
                        called+=1
                        seconds+=g['seconds']
                        if g.get('label') and (not verify or
                           (g['label'],g['index'])==(r['retrieval'],r['retrieval_line'])):
                            row.update(label=g['label'],line=g['index'])
                    joined.append(row)
                metrics=stats(joined)
                yield dict(engine=encoder,aux=model,require_retrieval_agreement=verify,
                           consulted=called,archived_aux_seconds=round(seconds,3),
                           **{k:metrics[k] for k in ('correct','supported','false_commitments')})


if __name__=='__main__':
    for r in replay():
        print(json.dumps(r))
