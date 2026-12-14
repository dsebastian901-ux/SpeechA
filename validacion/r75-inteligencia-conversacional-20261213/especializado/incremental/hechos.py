"""Evidence contract for incremental semantic supervision. Never imports the policy engine."""
from pathlib import Path
import hashlib
import json
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[3]/'proyecto/MRS_Speech_Analytics_v3.6.19_Revision'))
from app.conversation_core.specialized import units

FIELDS={
    'actor':'GESTOR TITULAR FAMILIAR TERCERO DESCONOCIDO',
    'intencion':'IDENTIFICAR NEGOCIAR INFORMAR LOCALIZAR ACLARAR CONTACTAR OTRO',
    'accion':'IDENTIDAD DESCONOCIMIENTO AUSENCIA OFERTA COMPROMISO TENTATIVA RECHAZO RETRACTACION PAGO_PREVIO PAGO_NEGADO COMPROBANTE MEDIO RECADO_PROPUESTO RECADO_ACEPTADO RECADO_RECHAZADO AVISO_GENERAL IMPORTE MORA_DETALLADA CONSENTIMIENTO TRANSFERENCIA QUEJA ARCO PRESION OTRO',
    'tiempo':'PASADO PRESENTE FUTURO INCIERTO',
    'condicion':'NINGUNA CONDICIONAL PREGUNTA INCIERTA',
    'aceptacion':'SI NO NO_APLICA DUDOSA',
    'negacion':'SI NO DUDOSA',
}
FIELDS={k:v.split() for k,v in FIELDS.items()}
NAMES=list(FIELDS)


def require(ok,why):
    if not ok:
        raise ValueError(why)


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def digest(x):
    return sha(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')))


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


def validate(fields):
    require(set(fields)==set(FIELDS),'Campos semánticos incorrectos')
    for name,values in FIELDS.items():
        require(fields[name] in values,'Valor inválido en '+name)
    a,i,k,t,c,y,n=(fields[f] for f in FIELDS)
    if k=='COMPROMISO':
        require(t=='FUTURO' and y=='SI' and n=='NO' and c=='NINGUNA' and a!='GESTOR',
                'Un compromiso requiere aceptación futura sin condición')
    if k in ('PAGO_PREVIO','PAGO_NEGADO'):
        require(t=='PASADO' and y=='NO_APLICA' and n==('SI' if k=='PAGO_NEGADO' else 'NO'),
                'Inconsistencia en pago histórico')
    if k in ('RECHAZO','RETRACTACION','RECADO_RECHAZADO'):
        require(y=='NO' and c!='PREGUNTA','Rechazo sin respuesta negativa')
    if k=='RECADO_ACEPTADO':
        require(y=='SI' and a!='GESTOR' and c!='PREGUNTA','Falta aceptación del interlocutor')
    if k in ('RECADO_PROPUESTO','OFERTA','MEDIO') or c=='PREGUNTA':
        require(y in ('NO_APLICA','DUDOSA'),'Pregunta u oferta no acredita aceptación')
    if k=='TENTATIVA':
        require(y!='SI','Una tentativa no implica aceptación firme')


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
