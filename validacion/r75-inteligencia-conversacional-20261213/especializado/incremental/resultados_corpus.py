from comparar_corpus import check
from lectura_corpus import *
from collections import Counter
from app.services.conversation_evidence import normalize


def summarize(folder):
    check(folder)
    labels=list(rows(folder/'gold_text.jsonl'))
    refs=list(rows(folder/'RESERVED_TEST.refs'))
    result={}
    for arm in ['r74','v3','candidate']:
        traces=list(rows(folder/arm/'trazas.jsonl'))
        if arm=='r74':
            base=traces
        stats=Counter()
        initial=Counter()
        final=Counter()
        for label,entry,control in zip(labels,traces,base,strict=True):
            require(label['key']==entry['source']==control['source'],'Datos distintos')
            out=entry['output']
            pred=out['result']
            for k in ('status','intent','role'):
                if label[k]:
                    stats[k+'_n']+=1
                    stats[k]+=normalize(pred[k])==normalize(label[k])
            stats['firm_n']+=label['firm']
            stats['true_firm']+=pred['firm'] and label['firm']
            stats['false_firm']+=pred['firm'] and not label['firm']
            stats['critical_n']+=label['grave']
            stats['miss_critical']+=label['grave'] and pred['quality']!='FALLA_GRAVE'
            stats['approval_on_critical']+=label['grave'] and pred['quality']=='APROBADO'
            if arm=='r74':
                continue
            require(out['r74']==control['output'] and not pred['promotion'],'Se alteró el control')
            events=out['trace']['events']
            index=out['index']['by_action']
            for r in refs:
                if r['text_sha256']!=label['key']:
                    continue
                i=r['evidence']['index']
                event=events[i]
                require(event['evidence']['quote']==r['evidence']['quote'],'Cita incorrecta')
                f=r['fields']
                initial['n']+=1
                for k in ('actor','accion','intencion'):
                    initial[k]+=event['initial'][k]==f[k]
                initial['joint']+=all(event['initial'][k]==f[k] for k in ('actor','accion'))
                hits=[e for e in index.get(f['accion'],[]) if e['index']==i]
                final['n']+=1
                final['localized']+=bool(hits)
                final['localized_actor']+=bool(hits and hits[0]['actor']==f['actor'])
        if arm!='r74':
            require(final['n']==len(refs),'Referencias faltantes')
        result[arm]=dict(json.loads((folder/arm/'resumen.json').read_text()),call=stats,
                         head=initial,index=final)
    return result


if __name__=='__main__':
    print(json.dumps(summarize(Path(sys.argv[1])),indent=2))
