"""Only aggregated counts. No transcripts, hashes of calls or identifying metadata."""
from hechos import Path,sys,json,rows,require
from collections import Counter


def evidence(h):
    root=h/'resolucion'
    seen=set()
    data={}
    for phase,folder in [('primera',root),('segunda',root/'segunda'),('tercera',root/'tercera'),('cuarta',root/'cuarta')]:
        labels=(folder/'lecturas.txt').read_text().splitlines()
        counts=Counter()
        reasons=Counter()
        for row,label in zip(rows(folder/'actual/trazas.jsonl'),labels,strict=True):
            require(row['source'] not in seen,'Llamada repetida')
            seen.add(row['source'])
            o=row['output']
            t=o['trace']
            res=t['resolution']
            reasons[res['reason']]+=1
            counts['calls']+=1
            counts['events']+=len(t['events'])
            require(not o['result']['promotion'] and not res['authority'],'Promoción')
            require(len(t['events'])==len(t['privacy_events']),'Privacidad desalineada')
            for e,old in zip(t['events'],t['privacy_events'],strict=True):
                require(e['evidence']==old['evidence'],'Desalineación')
                j=e.get('response_to')
                if j is not None:
                    require(j<e['index'],'Vínculo invertido')
                    counts['linked']+=1
                    counts['nonadjacent']+=e['index']-j>1
                    counts['max_distance']=max(counts['max_distance'],e['index']-j)
            if label.split()[2]=='C':
                counts['reference_firm']+=1
                plans=t['memory']['plans']
                counts['no_amount']+=not any(p['amounts'] for p in plans)
                counts['one_amount_multiple_dates']+=any(len(p['amounts'])==1 and len(p['dates'])>1 for p in plans)
                counts['with_acceptance']+=any(e.get('payment_response')=='ACCEPTANCE' for e in t['events'])
                counts['with_both_terms']+=any(len(p['amounts'])==len(p['dates'])==1 for p in t['memory']['plans'])
                counts['with_accepted_plan']+=any(p['state']=='ACEPTADO' for p in t['memory']['plans'])
                counts['accepted_final']+=o['result']['firm']
        data[phase]=dict(metrics=counts,reasons=reasons)
    return data


if __name__=='__main__':
    print(json.dumps(evidence(Path(sys.argv[1])),indent=2))
