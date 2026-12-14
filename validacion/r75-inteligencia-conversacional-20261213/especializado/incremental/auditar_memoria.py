"""Replay a review through the same ledger. No writes to the source, trainer or quality engine."""
from hechos import Path,sys,json,sha,registry,checked,require
from inferir import Detector,timeline
from memoria import reconstruct
from control import selected


def replay(model,text,key,review):
    require(review.get('version')=='mrs-facts-1' and isinstance(review.get('reviewer'),str)
            and review['reviewer'].strip(),'Revisión sin identificar')
    output=timeline(model,text)
    seen=set()
    for row in review['rows']:
        if row['key']!=key or row['state'] in ['PENDIENTE_AUDIO','OMITIDO']:
            continue
        require(row['state'] in ['CONFIRMADO','CORREGIDO'],'Se requiere revisión')
        checked(row,text)
        index=row['evidence']['index']
        require(index not in seen,'Fragmento duplicado')
        seen.add(index)
        event=output['events'][index]
        event.update(prediction=event['fields'],fields=row['fields'],coherent=True,source='human_text_attested')
    require(seen,'No hay hechos adjudicados para este grupo')
    output['memory']=reconstruct(output['events'])
    output['reviewed_indices']=sorted(seen)
    return output


if __name__=='__main__':
    base,private,file,key,target=sys.argv[1:]
    records=registry(Path(private))
    review=json.loads(Path(file).read_text(encoding='utf8'))
    model=Detector(Path(base),selected(Path(private)/'modelos'))
    data=replay(model,records[key],key,review)
    with Path(target).open('x',encoding='utf8') as f:
        json.dump(data,f,ensure_ascii=False,indent=2)
