"""Rebuild provenance and grouped splits from the explicitly uploaded archive.

Only explicit data members are read. Embedded executable files are never run.
Inspection before this reconstruction is UNKNOWN for every historical call.
"""
import argparse
from collections import Counter,defaultdict
import hashlib
import shutil
import zipfile
from hechos import HERE,Path,json,require,save,sha
from app.conversation_core.datasets import split_groups,normalized


def stage(archive,root):
    require(HERE.parents[3] not in (root.resolve(),*root.resolve().parents),
            'El corpus privado debe quedar fuera del repositorio')
    require(not (root/'corpus').exists(),'La reconstrucción ya existe')
    with zipfile.ZipFile(archive) as z:
        require(z.testzip() is None,'Archivo ZIP dañado')
        names=z.namelist()
        require(len(names)==len(set(names)),'Miembros repetidos')
        inventory=json.loads(z.read('inventario.json'))
        sources={r['sha256']:r for r in inventory}
        data=[json.loads(line) for line in z.read('corpus_no_verificado.jsonl').splitlines()]
        require(not z.read('confirmaciones_candidatas.jsonl').strip(),'Revisar confirmaciones nuevas')
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    (root/'source').mkdir(mode=0o700,exist_ok=True)
    shutil.copyfile(archive,root/'source/MRS_Corpus_Historico_Privado.zip')
    seen=set()
    texts=[]
    for row in data:
        require(row['training_allowed'] is False,'Procedencia inesperada')
        for h in row['history']:
            token=(h['source'],h['row'])
            require(token not in seen and h['source'] in sources and
                    1<=h['row']<=sources[h['source']]['rows'],'Historia inválida')
            seen.add(token)
        if row['text'].strip():
            require(sha(' '.join(row['text'].lower().split()))==row['text_hash'],'Texto modificado')
            require(any(h['source']==row['source'] and h['row']==row['row'] and
                        h['text_hash']==row['text_hash'] for h in row['history']),'Texto sin procedencia')
            texts.append(row)
    require(len(seen)==sum(r['rows'] for r in sources.values()),'Filas de origen incompletas')
    groups=split_groups([dict(text=r['text'],call_id=r['id']) for r in texts])
    counts=Counter(g['group_sha256'] for g in groups)
    parts=defaultdict(list)
    provenance=[]
    for row,g in zip(texts,groups,strict=True):
        hashes={h['text_hash'] for h in row['history'] if h['text_hash']}
        if counts[g['group_sha256']]>1:
            part='RELATED'
        elif any(sources[h['source']]['revision'] or sources[h['source']]['rows']<1000 for h in row['history']):
            part='HISTORICAL_EXCLUDED'
        elif len(hashes)>1:
            part='VARIANTS'
        else:
            part=g['partition']
        key=sha(normalized(row['text']))
        record=dict(key=key,text=row['text'],historical_inspection='UNKNOWN',
                    independent_of_previous_r75=False,part=part)
        parts[part].append(record)
        provenance.append(dict(key=key,group=g['group_sha256'],part=part,
            source=row['source'],row=row['row'],history=row['history'],
            original_id=row['id'],original_text_sha256=sha(row['text'])))
    corpus=root/'corpus'
    corpus.mkdir(mode=0o700)
    for part in ['DEVELOPMENT','VALIDATION','RESERVED_TEST','RELATED','HISTORICAL_EXCLUDED','VARIANTS']:
        save(corpus/(part+'.jsonl'),sorted(parts[part],key=lambda r:r['key']))
    save(corpus/'procedencia.jsonl',provenance)
    (corpus/'inventario_original.json').write_text(json.dumps(inventory,ensure_ascii=False),encoding='utf8')
    report=dict(archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
        source_files=len(sources),raw_rows=len(seen),groups=len(data),with_text=len(texts),
        partitions={p:len(v) for p,v in parts.items()},verified_human_targets=0,
        historical_inspection='UNKNOWN',independent_validation_claimed=False,
        original_weights_reproduced=False,partition_algorithm='split_groups:r75-independent-v1',
        exclusion='related variants, versioned sources and sources with fewer than 1000 rows')
    (corpus/'procedencia.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('archive',type=Path)
    p.add_argument('root',type=Path)
    print(json.dumps(stage(**vars(p.parse_args())),indent=2))
