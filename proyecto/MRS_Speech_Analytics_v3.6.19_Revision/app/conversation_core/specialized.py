"""Local, supervised MRS classifier. Text only, experimental output only."""
from pathlib import Path
import json
import hashlib
import re
import numpy as np
import onnxruntime as ort
from .hybrid_onnx import Scorer
from .contract import Source, digest, bind_evidence

LABELS=('FIRME','TENTATIVO','RECHAZO','REPORTADO','RECADO','DESCONOCE','NORECADO','INCIERTO')
ROLES=('HOLDER','FAMILY','REFERENCE','UNKNOWN_THIRD','UNIDENTIFIED')
FLAGS=('negacion','contradiccion','divulgacion','oferta','aceptacion','rechazo','pago_previo','cierre')


def units(text):
    """Keep exact sentence offsets and split long runs. No lexical decision rules."""
    start=0
    spans=[]
    for line,sentence in enumerate(re.split(r'(?<=[.!?])\s+',text)):
        pos=text.index(sentence,start)
        end=pos+len(sentence)
        while pos<end:
            hi=min(pos+120,end)
            if hi<end:
                cut=text.rfind(' ',pos+1,hi)
                if cut>pos:
                    hi=cut+1
            if text[pos:hi].strip():
                spans.append(dict(id='S'+str(len(spans)),lo=pos,hi=hi,line=line,
                                  words=[],start=None,end=None,timing='UNAVAILABLE'))
            pos=hi
        start=end
    if not spans:
        raise ValueError('Empty transcript')
    return spans


class Features:
    def __init__(self,folder,manifest,cache=None):
        spec=json.loads(Path(manifest).read_text())
        self.encoder=Scorer(folder,'mini',spec)
        self.cache=Path(cache) if cache else None
        if self.cache:
            self.cache.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.version=digest([self.encoder.identity,'sentence-120-v1'])

    def __call__(self,text):
        spans=units(text)
        key=digest([self.version,text])
        path=self.cache/(key+'.npy') if self.cache else None
        if path and path.exists():
            x=np.load(path,allow_pickle=False)
        else:
            x=self.encoder.score([text[s['lo']:s['hi']] for s in spans])
            if path:
                import tempfile,os
                with tempfile.NamedTemporaryFile(dir=self.cache,delete=False) as tmp:
                    np.save(tmp,x,allow_pickle=False)
                os.replace(tmp.name,path)
        if x.shape!=(len(spans),384) or not np.isfinite(x).all():
            raise ValueError('Invalid feature cache')
        return x,spans


def session(path):
    config=ort.SessionOptions()
    config.intra_op_num_threads=2
    config.inter_op_num_threads=1
    return ort.InferenceSession(str(path),config,providers=['CPUExecutionProvider'])


def scores(model,x):
    logits,attention,_=model.run(None,dict(x=x[None],mask=np.ones((1,len(x)),dtype=np.float32)))
    if not np.isfinite(logits).all() or not np.isfinite(attention).all():
        raise ValueError('Nonfinite scores')
    return logits[0],attention[0]


def softmax(x):
    p=np.exp(x-x.max())
    return p/p.sum()


class Specialist:
    """The model only proposes a role and a segment for review, never policy decisions."""
    def __init__(self,models,manifest,heads,name='secuencia',cache=None):
        self.features=Features(models,manifest,cache)
        meta=json.loads((Path(heads)/'heads.json').read_text())
        if meta['encoder']!=self.features.version or tuple(meta['labels'])!=LABELS or tuple(meta['roles'])!=ROLES or tuple(meta['flags'])!=FLAGS:
            raise ValueError('Incompatible representation')
        if name not in ('media','secuencia','contraste'):
            raise ValueError('Unknown head')
        path=Path(heads)/(name+'.int8.onnx')
        spec=next(m for m in meta['models'] if m['name']==name)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=spec['sha256']:
            raise ValueError('Unverified model')
        self.name=name
        self.model=session(path)

    def predict(self,text):
        x,spans=self.features(text)
        z,att=scores(self.model,x)
        p=softmax(z[:8])
        role=softmax(z[8:13])
        top=int(att.argmax())
        source=Source(text,tuple(spans),None)
        anchor=spans[top]
        quote=text[anchor['lo']:anchor['hi']]
        evidence=bind_evidence(source,[dict(span=anchor['id'],quote=quote)])[0]
        return dict(label=LABELS[int(p.argmax())],probabilities=dict(zip(LABELS,map(float,p))),
                    role=ROLES[int(role.argmax())],role_score=float(role.max()),
                    flags=dict(zip(FLAGS,map(float,1/(1+np.exp(-z[13:]))))),
                    segment=top,line=anchor['line'],evidence=evidence,quote=quote,
                    attention=float(att[top]),classification_authority=False)

    def shadow(self,t,context,prediction):
        from copy import deepcopy
        from dataclasses import replace
        from app.services.analytics_service import AnalyticsService
        from .compliance import ROLE_LABEL
        ev=prediction['evidence']
        lo,hi=ev['lo'],ev['hi']
        if not (0<=lo<hi<=len(t.text)) or t.text[lo:hi]!=prediction['quote']:
            raise ValueError('Unbound text')
        role=prediction['role']
        label=prediction['label']
        compatible={'DESCONOCE':('UNKNOWN_THIRD',),'RECADO':('FAMILY','REFERENCE'),
                    'NORECADO':('FAMILY','REFERENCE'),'REPORTADO':('HOLDER',),
                    'RECHAZO':('HOLDER',),'FIRME':('HOLDER',),'TENTATIVO':('HOLDER',)}
        annotate=(self.name!='media' and role in compatible.get(label,()) and
                  prediction['role_score']>=.8 and prediction['probabilities'][label]>=.7
                  and prediction['flags']['contradiccion']<.5)
        original=AnalyticsService.analyze_transcription(deepcopy(t),deepcopy(context))
        if annotate:
            view=t.text[:lo]+'\n'+ROLE_LABEL[role]+': '+t.text[lo:hi]+'\n'+t.text[hi:]
            candidate=AnalyticsService.analyze_transcription(
                replace(deepcopy(t),text=view,segments=[]),deepcopy(context))
        else:
            candidate=original
        def brief(result):
            return dict(quality=result.metadata['shared_classification']['clasificacion'],
                        status=(result.metadata.get('status_validation') or {}).get('detected_status') or '',
                        score=result.compliance_score)
        return dict(r74=brief(original),shadow=brief(candidate),role_injected=annotate,
                    promotion_allowed=False,requires_human_review=True)
