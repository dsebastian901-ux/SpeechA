"""Staging privado. No leer dictámenes ni calificaciones como supervisión."""
from hechos import Path,sha,rows,require,save,HERE,json,sys,hashlib
from app.conversation_core.datasets import split_groups,normalized
from collections import Counter,defaultdict
from zipfile import ZipFile


def stage(private,archive,out):
    require(HERE.parents[3] not in (out.resolve(),*out.resolve().parents),'Destino privado requerido')
    old=[dict(text=r['text']) for part in ['train','dev','test','excluded'] for r in rows(private/(part+'.jsonl'))]
    require(len(old)==496,'Histórico previo incompleto')
    with ZipFile(archive) as z:
        require(z.testzip() is None,'ZIP dañado')
        inv={r['sha256']:r for r in json.loads(z.read('inventario.json'))}
        data=[json.loads(s) for s in z.open('corpus_no_verificado.jsonl') if s.strip()]
        require(not z.read('confirmaciones_candidatas.jsonl').strip(),'Revisar nuevas confirmaciones')
    seen=set()
    history=defaultdict(set)
    inputs=old.copy()
    source=[]
    for r in data:
        for h in r['history']:
            k=(h['source'],h['row'])
            require(k not in seen and 1<=k[1]<=inv[k[0]]['rows'],'Procedencia inválida')
            seen.add(k)
            if h['text_hash']:
                history[h['text_hash']].add(r['id'])
        if not r['text'].strip():
            continue
        require(not r['training_allowed'] and sha(' '.join(r['text'].lower().split()))==r['text_hash']
                and any((h['source'],h['row'],h['text_hash'])==(r['source'],r['row'],r['text_hash'])
                        for h in r['history']),'Texto sin vínculo')
        inputs.append(dict(text=r['text'],call_id=r['id']))
        source.append(r)
    require(len(seen)==sum(v['rows'] for v in inv.values()),'Faltan filas')
    groups=split_groups(inputs)
    known={g['group_sha256'] for g in groups[:len(old)]}
    count=Counter(g['group_sha256'] for g in groups)
    prior={sha(' '.join(r['text'].lower().split())) for r in old}
    records=defaultdict(list)
    manifest=[]
    for r,g in zip(source,groups[len(old):],strict=True):
        group=g['group_sha256']
        hashes={h['text_hash'] for h in r['history'] if h['text_hash']}
        part=g['partition']
        if group in known or hashes & prior:
            part='PREVIOUS'
        elif count[group]>1 or any(len(history[h])>1 for h in hashes):
            part='RELATED'
        elif any(inv[h['source']]['revision'] or inv[h['source']]['rows']<1000 for h in r['history']):
            part='OTHER_HISTORY'
        elif len(hashes)>1:
            part='VARIANTS'
        row=dict(key=group,text=r['text'])
        records[part].append(row)
        manifest.append(dict(group=group,part=part,source=r['source'],row=r['row'],id=r['id'],sha=sha(r['text'])))
    out.mkdir(mode=0o700)
    save(out/'manifest.jsonl',manifest)
    for k in ['DEVELOPMENT','VALIDATION','RESERVED_TEST']:
        save(out/(k+'.jsonl'),sorted(records[k],key=lambda r:r['key']))
    (out/'archive.sha256').write_text(hashlib.sha256(archive.read_bytes()).hexdigest())
    return dict(files=len(inv),raw=len(seen),groups=len(data),text=len(source),
                unique_normalized=len({normalized(r['text']) for r in source}),
                split={k:len(v) for k,v in records.items()})


if __name__=='__main__':
    print(json.dumps(stage(*map(Path,sys.argv[1:])),indent=2))
