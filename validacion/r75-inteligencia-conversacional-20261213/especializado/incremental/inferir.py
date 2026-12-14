"""Local chronological proposals, no MRS classification or access to account fields."""
from priorizar import Detector
from hechos import Path,sys,json,sha,units


from memoria import reconstruct


def timeline(model,text,speakers=None):
    spans=units(text)
    _,labels=model.infer(text)
    events=[]
    for s,(fields,gaps,ok) in zip(spans,labels,strict=True):
        evidence=dict(start=s['lo'],end=s['hi'],quote=text[s['lo']:s['hi']])
        events.append(dict(index=len(events),fields=fields,evidence=evidence,
            coherent=ok,margin={k:round(v,5) for k,v in gaps.items()}))
    return dict(model=model.model_id,text_sha256=sha(text),origin='MODEL_HYPOTHESIS',
                classification_authority=False,training_allowed=False,events=events,memory=reconstruct(events,speakers))


if __name__=='__main__':
    models,version,source,target=map(Path,sys.argv[1:])
    from control import selected
    version=selected(version)
    output=timeline(Detector(models,version),source.read_text(encoding='utf-8-sig'))
    with target.open('x',encoding='utf8') as f:
        json.dump(output,f,ensure_ascii=False,indent=2)
    target.chmod(0o600)
