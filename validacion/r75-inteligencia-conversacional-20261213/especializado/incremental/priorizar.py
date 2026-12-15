"""Private proposals and diverse, uncertainty-driven review. Never authorize outcomes."""
from hechos import *
from app.conversation_core.specialized import Features,session
import numpy as np
from collections import Counter
from time import perf_counter
try:
    import resource
except ImportError:  # Windows
    resource=None

CATEGORIES={
 'pagos':['COMPROMISO','PAGO_PREVIO','PAGO_NEGADO','COMPROBANTE'],
 'negociacion':['OFERTA','TENTATIVA','RECHAZO','RETRACTACION','MEDIO'],
 'interlocutor':['IDENTIDAD','DESCONOCIMIENTO','AUSENCIA','CONSENTIMIENTO','TRANSFERENCIA'],
 'contacto':['RECADO_PROPUESTO','RECADO_ACEPTADO','RECADO_RECHAZADO'],
 'privacidad':['AVISO_GENERAL','IMPORTE','MORA_DETALLADA','ARCO','PRESION','QUEJA']}
TAGS={v:k for k,values in CATEGORIES.items() for v in values}


class Detector:
    def __init__(self,models,version,cache=None):
        self.features=Features(models,HERE.parents[1]/'hibrido/manifest.json',cache)
        meta=json.loads((version/'version.json').read_text())
        path=version/'hechos.int8.onnx'
        require(meta['encoder']==self.features.version and meta['schema']==digest(FIELDS)
                and meta[path.name]==hashlib.sha256(path.read_bytes()).hexdigest(),'Modelo incompatible')
        self.runtime=session(path)
        self.model_id=meta[path.name]
        self.privacy=None
        reconstructed=None
        if 'reconstruction_sha256' in meta:
            spec=version/'reconstruction.json'
            require(hashlib.sha256(spec.read_bytes()).hexdigest()==meta['reconstruction_sha256'],
                    'Registro de reconstrucción alterado')
            reconstructed=json.loads(spec.read_text())
            require(reconstructed['schema']=='mrs-r75-reconstructed-backbone-1' and
                    reconstructed['original_weights_reproduced'] is False,'Origen de reconstrucción inválido')
        if (version/'privacy').is_dir():
            from types import SimpleNamespace
            prior=version/'privacy'/'hechos.int8.onnx'
            digest_prior=hashlib.sha256(prior.read_bytes()).hexdigest()
            expected=(reconstructed['privacy_sha256'] if reconstructed else
                      json.loads((HERE/'alertas.json').read_text())['third']['assisted']['model'])
            require(digest_prior==expected,'Privacidad incompatible')
            self.privacy=SimpleNamespace(runtime=session(prior),model_id=digest_prior)

    def infer(self,text):
        x,spans=self.features(text)
        logits=self.runtime.run(None,{'x':x})[0]
        require(len(logits)==len(spans) and np.isfinite(logits).all(),'Invalid scores')
        return x,decode(logits)


def decode(logits):
    result=[]
    for row in logits:
        fields={}
        gaps={}
        offset=0
        for k,values in FIELDS.items():
            part=row[offset:offset+len(values)]
            offset+=len(values)
            order=np.argsort(-part)
            fields[k]=values[order[0]]
            gaps[k]=float(part[order[0]]-part[order[1]])
        try:
            validate(fields)
            coherent=True
        except ValueError:
            coherent=False
        result.append((fields,gaps,coherent))
    return result


def priority(fields,gaps,coherent,previous):
    action=fields['accion']
    if action not in TAGS:
        return -1,[]
    reasons=[]
    score=0.
    if not coherent:
        reasons.append('campos incompatibles')
        score+=1
    if gaps['accion']<.13:
        reasons.append('acción ambigua')
        score+=.65
    if gaps['actor']<.13:
        reasons.append('actor ambiguo')
        score+=.5
    if action in ('IMPORTE','MORA_DETALLADA') and previous & {'IDENTIDAD','RECADO_PROPUESTO','DESCONOCIMIENTO','AUSENCIA'}:
        reasons.append('dato financiero y contexto de tercero por confirmar')
        score+=1.4
    if action in ('COMPROMISO','TENTATIVA','RECHAZO','RETRACTACION','PAGO_PREVIO','PAGO_NEGADO') and (
        previous & {'COMPROMISO','TENTATIVA','RECHAZO','RETRACTACION','PAGO_PREVIO','PAGO_NEGADO'} - {action}):
        reasons.append('posible cambio de intención o periodo')
        score+=1.4
    if action in ('RECADO_ACEPTADO','RECADO_RECHAZADO') and 'RECADO_PROPUESTO' in previous:
        reasons.append('distinguir ofrecimiento y respuesta')
        score+=1
    if action in ('COMPROMISO','PAGO_PREVIO','RETRACTACION','IMPORTE','MORA_DETALLADA'):
        reasons.append('hecho de alto impacto')
        score+=.45
    return score+min(gaps['accion'],.6)*.3,reasons


def active(pool,limit=20):
    # Interleave under-represented themes. Maximal marginal relevance for novelty.
    chosen=[]
    visited=set()
    counts=Counter()
    actions=Counter()
    while len(chosen)<limit:
        available=[r for r in pool if r['key'] not in visited and r['reasons']]
        if not available:
            break
        def value(r):
            similarity=max((float(r['vector']@p['vector']) for p in chosen),default=0.)
            return r['score']-.95*max(0,similarity)-1.6*counts[r['theme']]-1.3*actions[r['fields']['accion']]
        item=max(available,key=value)
        chosen.append(item)
        counts[item['theme']]+=1
        visited.add(item['key'])
        actions[item['fields']['accion']]+=1
    return chosen


def prepare(private,models,version,output):
    from control import selected
    version=selected(version)
    sources=registry(private)
    output.mkdir(mode=0o700,exist_ok=False)
    detector=Detector(models,version,private/'vectors')
    ledger=json.loads((version/'registro.json').read_text())
    seen={key.split(':')[0] for key in ledger if not key.startswith('seed:')}
    exemplars=list(rows(HERE/'semillas.jsonl'))
    examples=detector.features.encoder.score([r['evidence']['quote'] for r in exemplars])
    actions=[r['fields']['accion'] for r in exemplars]
    pool=[]
    proposals=[]
    segments=0
    rejected=0
    start=perf_counter()
    for key,text in sources.items():
        if key in seen:
            continue
        x,labels=detector.infer(text)
        segments+=len(labels)
        similarities=x@examples.T
        spans=units(text)
        previous=set()
        ranked=[]
        for idx,(fields,gaps,ok) in enumerate(labels):
            score,reasons=priority(fields,gaps,ok,previous)
            previous.add(fields['accion'])
            rejected+=not ok
            if score<0:
                continue
            fragment=text[spans[idx]['lo']:spans[idx]['hi']]
            if len(fragment.split())<4:
                continue
            theme=TAGS[fields['accion']]
            affinity=max(v for v,k in zip(similarities[idx],actions) if k==fields['accion'])
            if affinity<.57:
                continue
            score+=6*float(affinity) + (1.6 if fields['accion']=='PAGO_PREVIO' else 0)
            ranked.append(dict(key=key,text_sha256=sha(text),index=idx,fields=fields,
                score=round(score,4),reasons=reasons,theme=TAGS[fields['accion']],
                coherent=ok,origin='MODEL_HYPOTHESIS',training_allowed=False,
                vector=x[idx],model=detector.model_id))
        ranked.sort(key=lambda r:-r['score'])
        pool.extend(ranked[:5])
        for r in ranked[:5]:
            props={k:v for k,v in r.items() if k!='vector'}
            props['evidence']=evidence(text,r['index'])
            proposals.append(props)
    selected=active(pool)
    queue=[]
    for r in selected:
        text=sources[r['key']]
        targets=[r]
        for other in pool:
            if other['key']==r['key'] and abs(r['index']-other['index'])>1 and other['theme']!=r['theme']:
                targets.append(other)
                break
        queue.append(dict(key=r['key'],text_sha256=sha(text),theme=r['theme'],reasons=r['reasons'],
            spans=[dict(start=p['lo'],end=p['hi'],quote=text[p['lo']:p['hi']]) for p in units(text)],
            proposals=[dict(index=t['index'],fields=t['fields'],coherent=t['coherent']) for t in targets]))
    save(output/'hipotesis.jsonl',proposals)
    save(output/'cola.jsonl',queue)
    payload=json.dumps(dict(rows=queue,fields=FIELDS,guides=json.loads((HERE/'guias.json').read_text())),ensure_ascii=True).replace('<',r'\u003c')
    template=HERE/'revision.html'
    if template.exists():
        (output/'revision.html').write_text(template.read_text().replace('/*DATA*/null',payload),encoding='utf8')
    return dict(sources=len(sources)-len(seen),segments=segments,inconsistent=rejected,
                proposals=len(proposals),coherent=sum(p['coherent'] for p in proposals),admitted_for_training=0,
                queue=len(queue),focus=sum(len(r['proposals']) for r in queue),
                themes=Counter(r['theme'] for r in queue),seconds=round(perf_counter()-start,3),
                peak_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1) if resource else None)


if __name__=='__main__':
    print(json.dumps(prepare(*map(Path,sys.argv[1:])),indent=2))
