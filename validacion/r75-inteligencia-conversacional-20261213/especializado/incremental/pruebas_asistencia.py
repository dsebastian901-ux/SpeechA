"""Checks paired output and incremental audit alerts on separate cohorts."""
from asistencia import inspect
from lectura_corpus import *
from collections import Counter


def freeze(p):
    parts={k:load(p,k) for k in ['RESERVED_TEST','VALIDATION']}
    used={r['text'] for name in ['batch.jsonl','second.jsonl'] for r in rows(p/name)}
    used.update(r['text'] for r in load(p,'VALIDATION') if r['key'] in
                {s['key'] for s in rows(p/'VALIDATION.refs')})
    items=[]
    for line in (p/'third.txt').read_text().splitlines():
        part,i,flag=line.split()
        text=parts[part][int(i)]['text']
        require(text not in used and flag in ('0','1'),'Muestra no independiente')
        used.add(text)
        items.append(dict(text=text))
    save(p/'third.jsonl',items)
    save(p/'lock3.jsonl',[dict(path=str(f),digest=hashlib.sha256(f.read_bytes()).hexdigest())
                         for f in [p/'third.txt',p/'third.jsonl',p/'privacy/hechos.int8.onnx',
                                   HERE/'asistencia.py',HERE/'pruebas_asistencia.py']])


def evaluate(p):
    # Validate the prior source and rescore stored events with the corrected gate.
    old_source=(p/'initial_assist.py').read_bytes()
    require(hashlib.sha256(old_source).hexdigest()==list(rows(p/'lock.jsonl'))[-1]['digest'],'Fuente previa distinta')
    result={}
    for split,name,lock in [('2','second','lock'),('3','third','lock3')]:
        for r in rows(p/(lock+'.jsonl')):
            path=Path(r['path'])
            if split=='2' and path.name=='asistencia.py':
                continue
            require(hashlib.sha256(path.read_bytes()).hexdigest()==r['digest'],'Congelación inválida')
        pred=p/('assist'+split)
        base=p/('base'+split)
        stats=Counter()
        for x,y,line in zip(rows(base/'trazas.jsonl'),rows(pred/'trazas.jsonl'),
                            (p/(name+'.txt')).read_text().splitlines(),strict=True):
            actual=line.split()[-1]=='1'
            out=y['output']
            require(x['source']==y['source'] and x['output']==out['r74'],'Resultado de control alterado')
            review=inspect(out)
            require(review['result']==x['output']['result'] and not review['authority'],'Promoción no autorizada')
            flagged=bool(review['possible_disclosures'])
            stats['calls']+=1
            stats['positive']+=actual
            stats['true_alert']+=actual and flagged
            stats['false_alert']+=not actual and flagged
            stats['miss']+=actual and not flagged
            stats['r74_critical']+=actual and review['result']['quality']=='FALLA_GRAVE'
        result[name]=dict(stats=stats,control=json.loads((base/'resumen.json').read_text()),
                          assisted=json.loads((pred/'resumen.json').read_text()))
    return result


if __name__=='__main__':
    if sys.argv[2]=='freeze':
        freeze(Path(sys.argv[1]))
    else:
        print(json.dumps(evaluate(Path(sys.argv[1])),indent=2))
