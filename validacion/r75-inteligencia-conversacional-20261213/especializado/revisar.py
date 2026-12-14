"""Blind, private active review. Only adjudications of training sources can be imported."""
from datos import HERE,Path,json,sys,hashlib,Counter
from app.conversation_core.specialized import Specialist,units,LABELS,ROLES,FLAGS
from collections import defaultdict


def training(private):
    return {r['key']:r for r in map(json.loads,(private/'train.jsonl').read_text(encoding='utf-8').splitlines()) if r['split']=='train'}


def fingerprint(text):
    return hashlib.sha256(text.encode()).hexdigest()


def validated(private,path):
    records=training(private)
    out={}
    data=json.loads(path.read_text(encoding='utf-8'))
    if data.get('version')!='MRS75-review-1' or not data.get('reviewer','').strip():
        raise ValueError('Reviewer required')
    for item in data['rows']:
        key=item['key']
        if key in out or key not in records or item.get('confirmed') is not True:
            raise ValueError('Unconfirmed, unknown or duplicate source')
        text=records[key]['text']
        if fingerprint(text)!=item['sha256'] or item['label'] not in LABELS or item['role'] not in ROLES:
            raise ValueError('Invalid provenance or class')
        idx=item['index']
        spans=units(text)
        if type(idx)!=int or not 0<=idx<len(spans):
            raise ValueError('Invalid location')
        s=spans[idx]
        if item['quote']!=text[s['lo']:s['hi']]:
            raise ValueError('Citation mismatch')
        flags=item['flags']
        if len(flags)!=len(FLAGS) or any(type(i)!=int or i not in (-1,0,1) for i in flags):
            raise ValueError('Invalid flags')
        out[key]=(item['label'],item['role'],flags,idx)
    if not out:
        raise ValueError('Empty review')
    return out


def generate(private,models,heads,dest):
    model=Specialist(models,HERE.parent/'hibrido/manifest.json',heads,cache=private/'vectors')
    buckets=defaultdict(list)
    for key,row in training(private).items():
        text=row['text']
        p=model.predict(text)
        probs=sorted(p['probabilities'].values(),reverse=True)
        disagreement=p['label']!=row['weak_target']
        risk=(p['label']=='FIRME')!=(row['weak_target']=='FIRME')
        score=2*risk+disagreement+1-probs[0]+probs[1]+p['flags']['divulgacion']+p['flags']['contradiccion']
        buckets[row['weak_target']].append((score,key,row,p['segment']))
    selected=[]
    for label,group in sorted(buckets.items()):
        for _,key,row,idx in sorted(group,reverse=True)[:4]:
            text=row['text']
            selected.append(dict(key=key,sha256=fingerprint(text),focus=idx,
                                 pieces=[text[s['lo']:s['hi']] for s in units(text)]))
    # Enrich the blind queue with possible prior payments, absent from proxy labels.
    remaining=[r for group in buckets.values() for r in group if r[1] not in {s['key'] for s in selected}]
    query=model.features.encoder.score(['Ya hice el depósito y tengo mi recibo.',
                                        'El pago se realizó ayer en la tienda.'])
    def prior(record):
        x,_=model.features(record[2]['text'])
        return float((x@query.T).max())
    for _,key,row,idx in sorted(remaining,key=prior,reverse=True)[:4]:
        text=row['text']
        x,_=model.features(text)
        selected.append(dict(key=key,sha256=fingerprint(text),focus=int((x@query.T).max(axis=1).argmax()),
                             pieces=[text[s['lo']:s['hi']] for s in units(text)]))
    import random
    random.Random(7514).shuffle(selected)
    payload=json.dumps(dict(rows=selected,labels=LABELS,roles=ROLES,flags=FLAGS),
                       ensure_ascii=True).replace('<',r'\u003c')
    html=(HERE/'revision.html').read_text(encoding='utf-8').replace('/*DATA*/null',payload)
    with dest.open('x',encoding='utf-8') as f:
        f.write(html)
    dest.chmod(0o600)
    print(json.dumps(dict(selected=len(selected),groups={k:len(v) for k,v in buckets.items()})))


if __name__=='__main__':
    generate(*map(Path,sys.argv[1:]))
