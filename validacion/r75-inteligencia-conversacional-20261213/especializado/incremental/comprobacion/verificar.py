"""Post-run integrity check. Reads sealed outputs only. Does not rerun inference."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reserva import HERE,IDS,cohort,fingerprint,load,require,json,sha
from evaluar_integral import summarize
from hechos import units
from collections import Counter
import csv


def verify_results(private,base,version,files):
    records=cohort(private)
    require(fingerprint(HERE/'lectura.json')==(HERE/'lectura.sha256').read_text().strip(),'Referencias alteradas')
    data=load(private,base,version,files)
    summary=summarize(private)
    require(summary==json.loads((HERE/'resultado_integral.json').read_text()),'Resumen alterado')
    refs=json.loads((HERE/'lectura.json').read_text())
    checks=Counter()
    table=[]
    for key in IDS:
        text=records[key]['text']
        a,b=[summary[k]['calls'][key] for k in ('r74','r75')]
        src=private/'final/r75'/(key+'.json')
        out=json.loads(src.read_text())
        trace=out['trace']
        require(trace['source']==sha(text)==sha(data[key]['text']),'Fuente distinta')
        require(trace['model']==fingerprint(version/'hechos.int8.onnx'),'Pesos distintos')
        require(all(0<=i<len(trace['events']) for i in refs[key][4]+a['indices']+b['indices']),'Índice inválido')
        for i,e in enumerate(trace['events']):
            q=e['evidence']
            require(text[q['start']:q['end']]==q['quote'] and q==trace['memory']['events'][i]['evidence'],'Cita inválida')
            require(all(x<i for x in trace['memory']['events'][i]['links']),'Enlace no cronológico')
            checks['exact_quotes']+=1
            if 'antecedent' in e:
                checks['reinterpreted']+=1
                checks['different_action_from_pair']+=int(e['context_prediction']['accion']!=e['initial']['accion'])
        updates=[v for v in trace['revisions'] if 'previous_event' in v]
        checks['linked_updates']+=len(updates)
        checks['state_changes']+=sum(v['old']!=v['new'] for v in updates)
        checks['same_quality']+=int(a['quality']==b['quality'])
        checks['same_status']+=int(a['status']==b['status'])
        checks['stored_segments']+=b['segments']
        checks['notes_present']+=int(b['note'])
        checks['typed_alerts']+=int(b['policy_alert'])
        checks['recado_predicted']+=int(b['intent']=='RECADO')
        checks['recado_correct']+=int(b['intent']=='RECADO' and refs[key][1]=='RECADO')
        table.append([key,*refs[key][:4],*[r[k] for r in [a,b] for k in
            ['role','intent','negotiation','status','quality','seconds']],len(updates),b['linked']])
    with (HERE/'comparativo_integral.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f,lineterminator='\n')
        writer.writerow(['ID','Rol de lectura','Intención de lectura','Cierre de lectura','Estatus de lectura',
                         *[version+' '+field for version in ['r74','r75'] for field in
                           ['Rol','Intención','Cierre','Estatus','Calidad','Segundos']],
                         'Enlaces entre eventos','Relecturas con antecedente'])
        writer.writerows(table)
    return checks


if __name__=='__main__':
    private,base,version,*files=map(Path,sys.argv[1:])
    print(json.dumps(verify_results(private,base,version,files),indent=2))
