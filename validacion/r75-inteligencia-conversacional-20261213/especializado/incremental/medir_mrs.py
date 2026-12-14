"""Frozen, independent synthetic probes. Never use reserved transcripts."""
from hechos import *
from control import fingerprint,verify
from inferir import Detector,timeline
from memoria import reconstruct
from ampliar import ACTORS
import csv


def coverage(model):
    catalog=json.loads((HERE/'criterios.json').read_text())
    stats={r['id']:[0,0,0,0] for r in catalog}
    for file in ['ampliacion','refuerzo']:
        for row in rows(HERE/(file+'.jsonl')):
            n,fields=row['criterion'],row['fields']
            result=stats[n]
            if not fields:
                result[1]+=1
                continue
            pred=model.infer(row['text'])[1][-1][0]
            result[0]+=1
            result[2]+=int(pred['accion']==fields['accion'])
            result[3]+=int(pred==fields)
    with (HERE/'comparativa.csv').open('w',encoding='utf-8-sig',newline='') as f:
        out=csv.writer(f,lineterminator='\n')
        out.writerow(['ID','Anterior','Vinculados antes','Añadidos','Ambiguos excluidos','Acción en añadidos',
                      'Siete campos en añadidos','Generalización por criterio'])
        for r in catalog:
            out.writerow([r['id'],r['coverage'],r['seeds']+r['dialogs'],*stats[r['id']],'Sin verificar'])
    return list(map(sum,zip(*stats.values())))


def make_case(turns):
    parts=[]
    voices=[]
    for line in turns:
        if line=='...':
            # Neutral exchanges share no monetary terms with the test.
            for _ in range(3):
                parts.extend(['¿Sigue ahí en la línea?','Aquí sigo.'])
                voices.extend([('GESTOR','G'),('TITULAR','T')])
        else:
            role,phrase=line.split(' ',1)
            parts.append(phrase)
            voices.append((ACTORS[role],role))
    return ' '.join(parts),voices


def inspect(memory,expected,money,date):
    active=memory['active']
    plan=memory['plans'][active] if active is not None else {}
    amounts=[v['quote'] for v in plan.get('amounts',[])]
    dates=[v['quote'] for v in plan.get('dates',[])]
    return dict(state=memory['closing'],amounts=amounts,dates=dates,
                exact=memory['closing']==expected and amounts==([money] if money else []) and dates==([date] if date else []))


def evaluate(base,old,new):
    assert fingerprint(HERE/'sondas_mrs.jsonl')=='f9ea88c3e964075a7183222fce215731dbb5be0356a59dab0bd65ec5c2ca58f5'
    assert fingerprint(HERE/'distancia.jsonl')=='0de2d80e406d1557c0ceab2ea51ab7a0452b23df47dfa1e9aec5fc1383b52021'
    training={r['text'].casefold() for file in ['semillas','dialogos','ampliacion','refuerzo']
              for r in rows(HERE/(file+'.jsonl'))}
    answers={r['evidence']['quote'].casefold() for file in ['semillas','dialogos','ampliacion','refuerzo']
             for r in rows(HERE/(file+'.jsonl'))}
    models=[Detector(base,p) for p in [old,new]]
    action=[]
    for q,a,truth in rows(HERE/'sondas_mrs.jsonl'):
        text=q+' '+a
        assert text.casefold() not in training and a.casefold() not in answers
        preds=[model.infer(text)[1][-1][0]['accion'] for model in models]
        action.append([truth,*preds])
    distance=[]
    for expected,money,date,turns in rows(HERE/'distancia.jsonl'):
        text,voices=make_case(turns)
        assert text.casefold() not in training
        output=timeline(models[1],text)
        events=output['events']
        tagged=reconstruct(events,voices)
        distance.append(dict(expected=expected,estimated=inspect(output['memory'],expected,money,date),
                             supplied=inspect(tagged,expected,money,date),
                             local=events[-1]['fields']['accion'],actions=[e['fields']['accion'] for e in events]))
    return dict(parent=verify(old),candidate=verify(new),actions=action,
                hits=[sum(row[0]==row[i] for row in action) for i in [1,2]],
                counts={k:sum(r[k]['exact'] for r in distance) for k in ['estimated','supplied']},
                distance=distance,training=coverage(models[1]))


if __name__=='__main__':
    print(json.dumps(evaluate(*map(Path,sys.argv[1:])),indent=2))
