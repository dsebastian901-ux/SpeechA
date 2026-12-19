"""Evidence contract for incremental semantic supervision. Never imports the policy engine."""
from pathlib import Path
import hashlib
import json
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[3]/'proyecto/MRS_Speech_Analytics_v3.6.19_Revision'))
from app.conversation_core.specialized import units

from app.conversation_core.sequential.contract import FIELDS,NAMES,require,sha,digest,validate


def rows(path):
    with Path(path).open(encoding='utf8') as f:
        for line in f:
            yield json.loads(line)


def save(path,items):
    with Path(path).open('x',encoding='utf8') as f:
        for item in items:
            print(json.dumps(item,ensure_ascii=False),file=f)


def evidence(text,index):
    spans=units(text)
    require(type(index) is int and 0<=index<len(spans),'Posición fuera de fuente')
    s=spans[index]
    return dict(index=index,start=s['lo'],end=s['hi'],quote=text[s['lo']:s['hi']])


def checked(item,text):
    require(item['text_sha256']==sha(text),'Texto modificado')
    require(item['evidence']==evidence(text,item['evidence']['index']),'Cita modificada')
    validate(item['fields'])


def registry(private):
    # Model input deliberately projects out the original status, QA, Excel and IDs.
    out={}
    for row in rows(private/'train.jsonl'):
        key=row['key']
        require(row['split']=='train' and key not in out,'Grupo duplicado o de otra partición')
        out[key]=row['text']
    require(digest(sorted((k,sha(t)) for k,t in out.items()))==TRAIN_HASH,
            'El conjunto no coincide con el registro de desarrollo permitido')
    if (private/'altas.jsonl').exists():
        from altas import extra
        out.update(extra(private,list(rows(private/'altas.jsonl'))))
    return out

TRAIN_HASH = '285a417cf7f5a36d6fd0effc50ae5cca38cb8e816a8ad308e84674f494ad0a0a'
