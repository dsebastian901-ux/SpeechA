"""Provisional rule-assisted supervision from complete real conversations.

No historical Excel labels/quality are read. These are NOT blind annotations,
human confirmations or independent evaluation references. Source-bound legacy
extractors provide a reproducible weak teacher with known attribution limits.
"""
import argparse
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
import re
from hechos import Path,json,rows,save,sha,evidence,checked,units,FIELDS
from app.services.conversation_evidence import normalize,completed_payment,holder_confirmation
from app.services.conversation_facts import ledger
from app.services.message_contact_evidence import message_contact_evidence
from app.services.arco_context_evidence import positive_knowledge_denial
from app.services.reported_payment_amounts import MONEY
from app.services.payment_lifecycle import PAYMENT,PAST,QUOTE,CONDITION,DATE
from privacidad import _EXPLICIT_AMOUNT


def field(actor,intention,action,time='PRESENTE',condition='NINGUNA',acceptance='NO_APLICA',negation='NO'):
    return dict(zip(FIELDS,[actor,intention,action,time,condition,acceptance,negation],strict=True))


def annotate(text):
    spans=units(text)
    source=normalize(text)
    bounds=[];cursor=0
    for s in spans:
        phrase=normalize(text[s['lo']:s['hi']])
        lo=source.find(phrase,cursor)
        if lo<0:raise ValueError('Fuente desalineada')
        bounds.append((lo,lo+len(phrase)))
        cursor=lo+len(phrase)
    contacts=message_contact_evidence(text)
    holder=holder_confirmation(text)['confirmed'] and not contacts['family']
    facts=ledger(text)['facts']
    hints=defaultdict(list)
    def put(position,fields,method):
        if position is None:return
        for i,(a,b) in enumerate(bounds):
            if a<=position<b:
                hints[i].append((fields,method));break
    def locate(phrase):
        q=normalize(phrase)
        return source.find(q) if q and source.count(q)==1 else None
    for f in facts:
        role=f['speaker_role']
        actor=role if role in {'GESTOR','TITULAR','FAMILIAR','TERCERO'} else 'DESCONOCIDO'
        quote=f['text_evidence'];fold=normalize(quote)
        if f['kind'] in {'PAYMENT_DECISION','PAYMENT_RESPONSE'} and f['object']=='PAYMENT' and not f['contradictions']:
            if actor=='GESTOR':continue
            if actor=='DESCONOCIDO' and holder:actor='TITULAR'
            if f['conditional'] or f['intention']=='CONDITIONAL':
                value=field(actor,'NEGOCIAR','TENTATIVA','FUTURO','CONDICIONAL','DUDOSA','DUDOSA')
            elif f['intention']=='ACCEPTANCE':
                value=field(actor,'NEGOCIAR','COMPROMISO','FUTURO','NINGUNA','SI')
            elif f['intention']=='REJECTION':
                value=field(actor,'NEGOCIAR','RECHAZO','FUTURO','NINGUNA','NO','SI')
            else:continue
            put(f['position'],value,'MRS_'+f['kind'])
        if f['kind']!='UTTERANCE' or QUOTE.search(fold):continue
        if '?' in quote and PAYMENT.search(fold) and (DATE.search(fold) or MONEY.search(fold)):
            put(f['position'],field('GESTOR','NEGOCIAR','OFERTA','FUTURO','PREGUNTA'),'PREGUNTA_FINANCIERA_EXPLICITA')
        elif actor!='GESTOR' and PAYMENT.search(fold) and CONDITION.search(fold):
            if actor=='DESCONOCIDO' and holder:actor='TITULAR'
            put(f['position'],field(actor,'NEGOCIAR','TENTATIVA','FUTURO','CONDICIONAL','DUDOSA','DUDOSA'),'CONDICION_FINANCIERA')
        if actor=='GESTOR' and _EXPLICIT_AMOUNT.search(fold):
            put(f['position'],field(actor,'INFORMAR','IMPORTE'),'INFORMACION_FINANCIERA_DEL_GESTOR')
    for category,items in contacts.items():
        for item in items:
            at=locate(item.get('phrase') or item['text'])
            if category=='family':
                value=field('FAMILIAR','IDENTIFICAR','IDENTIDAD')
            elif category=='acceptance':
                value=field('FAMILIAR' if contacts['family'] else 'TERCERO','CONTACTAR','RECADO_ACEPTADO','FUTURO','NINGUNA','SI')
            else:value=field('TERCERO','IDENTIFICAR','IDENTIDAD')
            put(at,value,'CONTACTO_'+category.upper())
    denial=positive_knowledge_denial(text)
    if denial['confirmed']:
        put(locate(denial['evidence']),field('TERCERO','IDENTIFICAR','DESCONOCIMIENTO',negation='SI'),'DESCONOCIMIENTO_EXPLICITO')
    past=completed_payment(text)
    if past['confirmed']:
        for e in past['evidence']:
            phrase=e['text'] if isinstance(e,dict) else e
            at=locate(phrase)
            if at is not None:
                put(at,field('TITULAR' if holder else 'DESCONOCIDO','INFORMAR','PAGO_PREVIO','PASADO'),'PAGO_REALIZADO_EXPLICITO')
    # Keep at most two representatives per action in each COMPLETE conversation.
    # Disagreeing extractors on a single unit are omitted, never voted into truth.
    result=[];counts=Counter()
    for i,values in sorted(hints.items()):
        distinct={json.dumps(f,sort_keys=True) for f,_ in values}
        if len(distinct)!=1:continue
        f,method=values[0]
        if counts[f['accion']]>=2:continue
        item=dict(text_sha256=sha(text),fields=f,evidence=evidence(text,i),
                  origin='RULE_ASSISTED_TEXT',human_verified=False,method=method)
        checked(item,text)
        counts[f['accion']]+=1
        result.append(item)
    return result


def prepare(corpus,out):
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    stats=Counter();calls=0
    data=list(rows(corpus/'DEVELOPMENT.jsonl'))
    with ProcessPoolExecutor(max_workers=4) as executor, (out/'training.jsonl').open('x',encoding='utf8') as dest:
        for n,(r,labels) in enumerate(zip(data,executor.map(annotate,(r['text'] for r in data),chunksize=1),strict=True)):
            calls+=bool(labels)
            for item in labels:
                item.update(key=r['key'],part='DEVELOPMENT')
                dest.write(json.dumps(item,ensure_ascii=False)+'\n')
                stats[item['fields']['accion']]+=1
            if (n+1)%50==0:print(json.dumps(dict(processed=n+1,annotated_calls=calls,fragments=sum(stats.values()))),flush=True)
    report=dict(conversations=calls,fragments=sum(stats.values()),actions=stats,
                origin='RULE_ASSISTED_TEXT',human_verified=False,
                historical_labels_used=False,independent_ground_truth=False)
    (out/'summary.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('corpus',type=Path);p.add_argument('out',type=Path)
    print(json.dumps(prepare(**vars(p.parse_args())),indent=2))
