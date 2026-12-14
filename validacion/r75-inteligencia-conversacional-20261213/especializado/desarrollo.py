"""Compare stages and export fidelity, without reading the sealed test partition."""
from datos import HERE,Path,sys,json,MAP
from app.conversation_core.specialized import Features,session,scores,LABELS,ROLES,FLAGS
import numpy as np

private=Path(sys.argv[1])
folder=private/'heads'
features=Features(sys.argv[2],HERE.parent/'hibrido/manifest.json',private/'vectors')
dev=list(map(json.loads,(private/'dev.jsonl').read_text(encoding='utf-8').splitlines()))
ref=json.loads((HERE.parent/'comparacion/protocolo.json').read_text())['validation']
vectors=[features(r['text']) for r in dev]
for m in ('media','secuencia','contraste'):
    fp=session(folder/(m+'.onnx'))
    q=session(folder/(m+'.int8.onnx'))
    exact=agreement=0
    output=[]
    for row,(x,spans) in zip(dev,vectors):
        p,_=scores(fp,x)
        z,a=scores(q,x)
        exact+=int(p[:8].argmax()==z[:8].argmax())
        pred=LABELS[z[:8].argmax()]
        agreement+=int(pred==MAP.get(row['operational_unverified']))
        output.append((pred,spans[a.argmax()]['line'] if m!='media' else None))
    print(json.dumps(dict(model=m,dev=len(dev),int8_same_class=exact,weak_agreement=agreement,
        v_class=sum(output[i][0]==lab for _,i,lab,idx in ref),
        v_anchor=sum(output[i][0]==lab and output[i][1] in idx for _,i,lab,idx in ref),
        v_false_firm=sum(output[i][0]=='FIRME' and lab!='FIRME' for _,i,lab,idx in ref))))
