"""Importación privada por miembro explícito, sin extracción de rutas del ZIP."""
import argparse
import csv
import hashlib
import io
import json
import zipfile
from collections import Counter,defaultdict
from pathlib import Path
from hechos import HERE,require,rows,save,sha
from app.conversation_core.datasets import normalized,split_groups
from altas import extra


def read_table(archive,member,delimiter):
    with zipfile.ZipFile(archive) as z:
        require(z.namelist().count(member)==1,'Miembro ausente o duplicado')
        require(z.getinfo(member).file_size<=1024**3,'Miembro demasiado grande')
        with z.open(member) as raw, io.TextIOWrapper(raw,encoding='utf-8-sig',newline='') as f:
            if member.lower().endswith('.jsonl'):
                for line in f:
                    yield json.loads(line)
            elif member.lower().endswith('.csv'):
                csv.field_size_limit(8*1024**2)
                reader=csv.DictReader(f,delimiter=delimiter)
                require(len(set(reader.fieldnames))==len(reader.fieldnames),'Cabeceras repetidas')
                yield from reader
            else:
                raise ValueError('Se requiere CSV o JSONL')


def prepare(private,archive,member,out,field,identity,delimiter=','):
    require(HERE.parents[3] not in [out.resolve(),*out.resolve().parents],'Destino fuera del proyecto obligatorio')
    history=[dict(text=r['text']) for p in ('train','dev','excluded','test')
             for r in rows(private/(p+'.jsonl'))]
    require(not (private/'altas.jsonl').exists(),'Incluir las altas previas en el historial antes de continuar')
    new=[]
    positions=[]
    empty=0
    for i,r in enumerate(read_table(archive,member,delimiter)):
        text=r[field]
        if not text or not normalized(text):
            empty+=1
            continue
        key=str(r[identity] or '').strip()
        new.append(dict(call_id=key,text=text))
        positions.append(i)
    require(new,'Sin transcripciones')
    groups=defaultdict(list)
    for g in split_groups(history+new):
        groups[g['group_sha256']].append(g)
    splits={k:[] for k in ('DEVELOPMENT','VALIDATION','RESERVED_TEST')}
    manifest=[]
    for group,members in groups.items():
        linked=any(m['record']<len(history) for m in members)
        indices=[m['record']-len(history) for m in members if m['record']>=len(history)]
        if not indices:
            continue
        if linked:
            state='HISTORIAL'
        elif any(not new[i]['call_id'] for i in indices):
            state='SIN_IDENTIDAD'
        elif len(indices)>1:
            state='DUPLICADO_O_VARIANTE'
        else:
            state=members[0]['partition']
            splits[state].append(new[indices[0]])
        for i in indices:
            manifest.append(dict(row=positions[i],group=group,state=state,text_sha256=sha(new[i]['text'])))
    extra(private,splits['DEVELOPMENT'])
    out.mkdir(mode=0o700)
    with archive.open('rb') as f:
        h=hashlib.sha256()
        for block in iter(lambda:f.read(1024**2),b''):
            h.update(block)
    save(out/'origen.jsonl',[dict(sha256=h.hexdigest(),member=member,text=field,identity=identity)])
    save(out/'registro.jsonl',manifest)
    for state,records in splits.items():
        save(out/(state+'.jsonl'),records)
    return dict(empty=empty,with_text=len(new),rows=Counter(r['state'] for r in manifest))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('private','archive','member','out','field','identity'):
        p.add_argument(name,type=Path if name in ('private','archive','out') else str)
    p.add_argument('--delimiter',default=',')
    print(json.dumps(prepare(**vars(p.parse_args())),indent=2))
