"""Optional future calls. Deduplication only: no label or evaluation of protected rows."""
from pathlib import Path
import json
from collections import Counter
from hechos import require,rows,sha,save,sys
from app.conversation_core.datasets import split_groups,normalized


def eligible(history,new):
    require(all(set(r)=={'call_id','text'} and all(isinstance(v,str) and v.strip() for v in r.values())
                for r in new),'Solo se admiten call_id y text no vacíos')
    groups=split_groups(history+new)
    counts=Counter(g['group_sha256'] for g in groups)
    return {g['group_sha256']:new[g['record']-len(history)]['text'] for g in groups
            if g['record']>=len(history) and counts[g['group_sha256']]==1 and g['partition']=='DEVELOPMENT'}


def extra(private,new):
    old=[]
    for phase,n in [('train',311),('test',30),('dev',86),('excluded',69)]:
        subset=list(rows(private/(phase+'.jsonl')))
        require(len(subset)==n,'Falta una partición para deduplicar')
        for row in subset:
            require(row['split']==phase and row['key']==sha(normalized(row['text'])),'Partición alterada')
            old.append({'text':row['text']})
    require(len({sha(r['text']) for r in old})==496,'Historial inconsistente')
    allowed=eligible(old,new)
    require(len(allowed)==len(new),'Hay duplicados, variantes cercanas o grupos fuera de desarrollo')
    return allowed


if __name__=='__main__':
    private,source=map(Path,sys.argv[1:])
    entries=list(rows(source))
    extra(private,entries)
    save(private/'altas.jsonl',entries)
    print(json.dumps(dict(incorporadas=len(entries))))
