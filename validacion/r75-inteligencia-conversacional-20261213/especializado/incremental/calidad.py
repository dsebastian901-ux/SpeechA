"""Audit provenance, eligibility and strict consistency before any promotion."""
from hechos import *
from collections import Counter

def audit(folder,private):
    records=registry(private)
    totals=Counter()
    reasons=Counter()
    seen=set()
    for item in rows(folder/'hipotesis.jsonl'):
        text=records[item['key']]
        token=item['key'],item['index']
        require(token not in seen,'Repetición')
        seen.add(token)
        require(item['training_allowed'] is False and item['origin']=='MODEL_HYPOTHESIS','Origen inválido')
        require(item['text_sha256']==sha(text) and item['evidence']==evidence(text,item['index']),'Cita incorrecta')
        totals['literal']+=1
        try:
            validate(item['fields'])
        except ValueError as exc:
            require(not item['coherent'],'Hipótesis inválida marcada válida')
            reasons[str(exc)]+=1
        else:
            require(item['coherent'],'Estado incoherente')
            totals['formal']+=1
    selected=list(rows(folder/'cola.jsonl'))
    require(len(set(r['key'] for r in selected))==len(selected),'Grupo repetido')
    for r in selected:
        require(r['text_sha256']==sha(records[r['key']]),'Cola obsoleta')
        for item in r['proposals']:
            require((r['key'],item['index']) in seen,'Falta fuente')
    return dict(counts=totals,failures=reasons,eligible_human=0,
                reviewed_required=sum(len(r['proposals']) for r in selected))


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1]),Path(sys.argv[2])),ensure_ascii=False,indent=2))
