from lectura_corpus import *
from priorizar import Detector
from collections import Counter
from time import perf_counter


def measure(folder,models,version,part):
    model=Detector(models,version)
    data={r['key']:r['text'] for r in load(folder,part)}
    refs=list(rows(folder/(part+'.refs')))
    stats=Counter()
    start=perf_counter()
    for r in refs:
        require(r['part']==part and r['key'] in data,'Referencia fuera de muestra')
        text=data[r['key']]
        checked(r,text)
        _,results=model.infer(text)
        pred,_,ok=results[r['evidence']['index']]
        stats['n']+=1
        stats['coherent']+=ok
        for k in ('actor','accion','intencion'):
            stats[k]+=pred[k]==r['fields'][k]
        stats['joint']+=all(pred[k]==r['fields'][k] for k in ('actor','accion'))
    return dict(stats,seconds=round(perf_counter()-start,3))


if __name__=='__main__':
    folder,models,version,part=sys.argv[1:]
    print(json.dumps(measure(Path(folder),Path(models),Path(version),part)))
