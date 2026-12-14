"""Paired blinded text references. No expected values are passed to the engines."""
from lectura_corpus import *
from collections import Counter
from asistencia import inspect
from app.services.conversation_evidence import normalize


def fingerprint(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def directory(h):
    return h/'resolucion'/'cuarta'


def files(h):
    r=directory(h)
    return [r/'lecturas.txt',r/'test.jsonl',r/'model/hechos.int8.onnx',h/'privacy/hechos.int8.onnx',
            r/'model/privacy/hechos.int8.onnx',h/'resolucion/nuevos.jsonl']+[HERE/(s+'.py') for s in
            ('integral','priorizar','memoria','asistencia','auditar_lote_mrs','lote_integral','contraste_resolucion')]


def freeze(h):
    r=directory(h)
    protected={sha(row['text']) for name in ['DEVELOPMENT','VALIDATION','batch','second','third']
               for row in rows(h/(name+'.jsonl'))}
    for path in [h/'resolucion/test.jsonl',h/'resolucion/check.jsonl',h/'resolucion/segunda/test.jsonl',h/'resolucion/tercera/test.jsonl']:
        protected.update(sha(row['text']) for row in rows(path))
    data=load(h,'RESERVED_TEST')
    inputs=[]
    for line in (r/'lecturas.txt').read_text().splitlines():
        i,role,decision,privacy=line.split()
        text=data[int(i)]['text']
        require(sha(text) not in protected,'Contaminación')
        protected.add(sha(text))
        inputs.append(dict(text=text))
    save(r/'test.jsonl',inputs)
    save(r/'freeze.jsonl',[dict(name=f.name,sha=fingerprint(f)) for f in files(h)])


def summarize(h):
    r=directory(h)
    require(list(rows(r/'freeze.jsonl'))==[dict(name=f.name,sha=fingerprint(f)) for f in files(h)],'Congelación inválida')
    refs=(r/'lecturas.txt').read_text().splitlines()
    inputs=list(rows(r/'test.jsonl'))
    roles={'H':'TITULAR','T':'TERCERO','F':'FAMILIAR'}
    intents={'T':'TENTATIVO','N':'RECHAZO','R':'RECADO','D':'DESCONOCE','P':'REPORTADO','C':'FIRME'}
    statuses={'T':'NO DEFINE FECHA DE PAGO','N':'NEGATIVA DE PAGO','D':'NO CONOCEN A DEUDOR','C':'CONVENIO'}
    report={}
    for arm in ['r74','anterior','actual']:
        records=list(rows(r/arm/'trazas.jsonl'))
        if arm=='r74':
            baseline=records
        stats=Counter()
        by_intent={}
        for example,ref,pred,base in zip(inputs,refs,records,baseline,strict=True):
            require(sha(example['text'])==pred['source']==base['source'],'Fuentes distintas')
            _,who,code,privacy=ref.split()
            out=pred['output']
            if arm!='r74':
                require(base['output']==out['r74'] and not out['result']['promotion'],'Alteración del control')
                for e in out['trace']['events']:
                    q=e['evidence']
                    require(example['text'][q['start']:q['end']]==q['quote'],'Cita incorrecta')
                flagged=bool(inspect(out)['possible_disclosures'])
                if privacy!='-':
                    stats['positive_privacy']+=privacy=='1'
                    stats['negative_privacy']+=privacy=='0'
                    stats['true_alert']+=flagged and privacy=='1'
                    stats['false_alert']+=flagged and privacy=='0'
            x=out['result']
            role=roles.get(who)
            intent=intents.get(code)
            status='MENSAJE CON '+role if code=='R' else statuses.get(code)
            for k,truth in [('role',role),('intent',intent),('status',status)]:
                if truth:
                    stats[k+'_n']+=1
                    stats[k]+=normalize(x[k])==normalize(truth)
            if intent:
                stats['joint']+=x['role']==role and x['intent']==intent
                stats['firm_n']+=code=='C'
                stats['firm_correct']+=code=='C' and x['firm']
                stats['false_firm']+=code!='C' and x['firm']
                by_intent.setdefault(intent,[0,0])
                by_intent[intent][0]+=intent==x['intent']
                by_intent[intent][1]+=1
            if arm=='actual':
                resolution=out['trace']['resolution']
                assert all(0<=i<len(out['trace']['events']) for i in resolution['evidence'])
                assert all(j<e['index'] for e in out['trace']['memory']['events'] for j in e['links'])
        report[arm]=dict(stats=stats,by_intent=by_intent,performance=json.loads((r/arm/'resumen.json').read_text()))
    return report


if __name__=='__main__':
    if sys.argv[2]=='freeze':
        freeze(Path(sys.argv[1]))
    else:
        print(json.dumps(summarize(Path(sys.argv[1])),indent=2))
