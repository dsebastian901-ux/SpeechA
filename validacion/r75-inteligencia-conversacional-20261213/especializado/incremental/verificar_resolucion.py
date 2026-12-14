"""Comprobaciones de trazabilidad sobre fragmentos reales sin generar conversación."""
from lectura_corpus import *
from collections import Counter
from contraste_resolucion import fingerprint


def audit(h):
    r=h/'resolucion'
    data=load(h,'DEVELOPMENT')
    by_key={x['key']:x['text'] for x in data}
    new=list(rows(r/'nuevos.jsonl'))
    versions=[]
    for v in (h/'privacy',r/'model'):
        spec=json.loads((v/'version.json').read_text())
        for name in ('registro.json','estado.npz','hechos.int8.onnx'):
            require(spec[name]==fingerprint(v/name),'Integridad de pesos')
        versions.append(json.loads((v/'registro.json').read_text()))
    old,current=versions
    require(all(current[k]==v for k,v in old.items()),'Registro anterior alterado')
    require(len(current)-len(old)==len(new),'Altas inconsistentes')
    for item in new:
        checked(item,by_key[item['key']])
        record=current[item['key']+':'+str(item['evidence']['index'])]
        require(record['origin']=='provisional_text' and record['fields']==item['fields'],'Referencia no provisional')
    totals=Counter()
    for row,decision in zip(rows(r/'actual/trazas.jsonl'),rows(r/'actual/resultados_mrs.jsonl'),strict=True):
        out=row['output']
        trace=out['trace']
        require(decision['mrs']==out['r74']['result'] and not out['result']['promotion'],'Control distinto')
        require(decision['resolucion_experimental']==trace['resolution'],'Salida desalineada')
        require(len(trace['events'])==len(trace['privacy_events']),'Privacidad desalineada')
        totals['calls']+=1
        totals['changes']+=out['result']['disagreement']
        for e,prior in zip(trace['events'],trace['privacy_events'],strict=True):
            require(e['evidence']==prior['evidence'],'Cita distinta')
            totals['spans']+=1
            if e.get('response_to') is not None:
                start=e['response_to']
                require(start<e['index'] and trace['events'][start]['fields']['accion']=='OFERTA','Antecedente inválido')
                totals['links']+=1
                totals['max_distance']=max(totals['max_distance'],e['index']-start)
        for p in trace['memory']['plans']:
            require(all(i<=p['last'] for i in p['conditions']),'Condición posterior al cierre')
            require(p['history']==sorted(set(p['history'])),'Orden inválido')
    return dict(development=len(data),calls_with_new_labels=len({i['key'] for i in new}),
                new_actions=Counter(i['fields']['accion'] for i in new),test=totals)


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
