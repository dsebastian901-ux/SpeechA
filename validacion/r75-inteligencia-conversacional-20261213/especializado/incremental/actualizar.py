"""Incremental ridge readout on the frozen r75 sequential projection. Training only."""
from hechos import *
import numpy as np
import torch
from torch import nn
from onnx import load,checker,numpy_helper
from onnxruntime.quantization import quantize_dynamic,QuantType
from app.conversation_core.specialized import Features,session

BASE_SHA='a3954bac34804b321d411eb41699a52ca3a67c4358dbfcdadfe02966815c98ac'
WIDTH=384+64*3+1
SIZE=sum(map(len,FIELDS.values()))
torch.set_num_threads(1)


class Relation(nn.Module):
    def __init__(self,base,reconstruction=None):
        super().__init__()
        expected=BASE_SHA
        if reconstruction is not None:
            spec=json.loads(Path(reconstruction).read_text())
            require(spec['schema']=='mrs-r75-reconstructed-backbone-1' and
                    spec['architecture']=='MiniLM384-Sequential64-Relation192' and
                    spec['original_weights_reproduced'] is False,'Reconstrucción no declarada')
            expected=spec['backbone_sha256']
        require(sha_file(base)==expected,'Incorrect sequential backbone')
        graph=load(str(base)).graph
        weights={w.name:numpy_helper.to_array(w).copy() for w in graph.initializer}
        for name in ['project','relation']:
            node=next(n for n in graph.node if n.name=='/'+name+'/MatMul')
            self.register_buffer(name,torch.tensor(weights[node.input[1]]))
            self.register_buffer(name+'_bias',torch.tensor(weights[name+'.bias']))
        self.register_buffer('readout',torch.zeros(WIDTH,SIZE))

    def vectors(self,x):
        h=torch.tanh((x*6)@self.project+self.project_bias)
        zero=torch.zeros_like(h[:1])
        left=torch.cat((zero,h[:-1]),0)
        right=torch.cat((h[1:],zero),0)
        linked=h+torch.tanh(torch.cat([left,h,right],1)@self.relation+self.relation_bias)
        return torch.cat([x,left*.20,linked*.16,right*.08,torch.ones_like(h[:,:1])*.3],1)

    def forward(self,x):
        return self.vectors(x)@self.readout


def sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def target(fields):
    return np.array([float(fields[k]==v) for k,vals in FIELDS.items() for v in vals])


def approved(review,records):
    require(set(review)=={'version','reviewer','rows'} and review['version']=='mrs-facts-1','Formato de revisión')
    require(isinstance(review['reviewer'],str) and review['reviewer'].strip(),'Falta revisor')
    seen=set()
    for r in review['rows']:
        r={k:v for k,v in r.items() if k!='slot'}
        require(set(r)=={'key','text_sha256','evidence','fields','state'},'Esquema de hecho')
        require(r['key'] in records,'Caso externo a entrenamiento')
        require(r['state'] in ('CONFIRMADO','CORREGIDO','PENDIENTE_AUDIO','OMITIDO'),'Estado desconocido')
        if r['state'] in ('PENDIENTE_AUDIO','OMITIDO'):
            continue
        text=records[r['key']]
        checked(r,text)
        token=r['key']+':'+str(r['evidence']['index'])
        require(token not in seen,'Dos adjudicaciones para el mismo fragmento')
        seen.add(token)
        yield token,text,r


def fit(folder,models,base,cache,previous=None,review=None,private=None,seed_range=None):
    require(not folder.exists(),'Use un directorio de salida nuevo')
    features=Features(models,HERE.parents[1]/'hibrido/manifest.json',cache)
    net=Relation(base)
    contract=digest([FIELDS,features.version,BASE_SHA,sha_file(HERE/'hechos.py'),sha_file(HERE/'actualizar.py')])
    ledger={}
    gram=np.eye(WIDTH)*.12
    rhs=np.zeros((WIDTH,SIZE))
    if previous:
        meta=json.loads((previous/'version.json').read_text())
        # Original v1/v2 used the same feature transform, prior to optional registration.
        legacy=meta['contract']=='1f40aba2bc0144239bf415f7d1644d5e1abeee9a37e72c92d9b4a32f02aa2966'
        legacy |= meta['contract']=='0596bae344e468596ac7ec4bc3782406058ad13e904fd0a4e94e843a117216fc'
        legacy |= meta['contract']=='971febf16b0ceccb0126034a37526754be270f80c48ed972388f7fc0ea23febb'
        legacy |= meta['contract']=='2b4f06877ec02005a2a0841bfb24d60a8e697a0866d77c471ba80c9a33027c96'
        require((contract==meta['contract'] or legacy) and meta['encoder']==features.version
                and meta['schema']==digest(FIELDS),'Esquema o modelo incompatible')
        for f in ('estado.npz','registro.json'):
            require(sha_file(previous/f)==meta[f],'Estado previo alterado')
        with np.load(previous/'estado.npz',allow_pickle=False) as state:
            gram,rhs=state['gram'],state['rhs']
        ledger=json.loads((previous/'registro.json').read_text())
    if seed_range is not None:
        from corpus import generate
        if seed_range==(408,None):
            from ampliar import reinforcement
            seeds=list(reinforcement())
            require(previous and seeds==list(rows(HERE/'refuerzo.jsonl')),'Falta refuerzo')
            incoming=[('seed:'+r['text_sha256'],r['text'],r) for r in seeds]
        elif seed_range==(154,None):
            from ampliar import generate as expand
            seeds=list(expand())
            require(previous and seeds==list(rows(HERE/'ampliacion.jsonl')),'Corpus no reproducible')
            incoming=[('seed:'+r['text_sha256'],r['text'],r) for r in seeds if r['fields']]
        elif seed_range==(114,None):
            from dialogos import generate as dialogs
            seeds=list(dialogs())
            require(previous and seeds==list(rows(HERE/'dialogos.jsonl')),'Diálogos modificados o falta padre')
            incoming=[('seed:'+r['text_sha256'],r['text'],r) for r in seeds]
        else:
            seeds=list(generate())
            require(seeds==list(rows(HERE/'semillas.jsonl')),'Semillas modificadas')
            incoming=[('seed:'+r['text_sha256'],r['text'],r) for r in seeds[slice(*seed_range)]]
        weight=.15 if seed_range==(154,None) else 1.
    else:
        require(previous and review and private,'Falta versión padre, revisión o fuentes')
        batch=json.loads(review.read_text(encoding='utf8'))
        incoming=list(approved(batch,registry(private)))
        weight=4.
    added=changed=skipped=0
    for token,text,row in incoming:
        checked(row,text)
        y=target(row['fields'])
        prior=ledger.get(token)
        if prior and prior['fields']==row['fields']:
            skipped+=1
            continue
        x,_=features(text)
        v=net.vectors(torch.from_numpy(x))[row['evidence']['index']].numpy().astype(float)
        if prior:
            require(prior['text_sha256']==sha(text),'Fuente distinta')
            require(prior['weight']==weight,'Peso incompatible')
            rhs-=weight*np.outer(v,target(prior['fields']))
            changed+=1
        else:
            gram+=weight*np.outer(v,v)
            added+=1
        rhs+=weight*np.outer(v,y)
        ledger[token]=dict(fields=row['fields'],text_sha256=sha(text),weight=weight,
                           origin='synthetic' if seed_range else 'human_text_attested',
                           reviewer=None if seed_range else batch['reviewer'])
    require(added+changed>0,'Sin hechos nuevos o corregidos. No se entrena.')
    return export(net,folder,previous,contract,features.version,gram,rhs,ledger,added,changed,skipped)


def export(net,folder,previous,contract,encoder,gram,rhs,ledger,added,changed,skipped):
    weights=np.linalg.solve(gram,rhs)
    require(np.isfinite(weights).all(),'Modelo no finito')
    net.readout.copy_(torch.tensor(weights,dtype=torch.float32))
    folder.mkdir(mode=0o700,parents=True)
    np.savez(folder/'estado.npz',gram=gram,rhs=rhs)
    (folder/'registro.json').write_text(json.dumps(ledger,ensure_ascii=False),encoding='utf8')
    fp=folder/'hechos.onnx'
    q=folder/'hechos.int8.onnx'
    torch.onnx.export(net.eval(),torch.zeros(4,384),str(fp),input_names=['x'],output_names=['scores'],
                      dynamic_axes={'x':{0:'spans'},'scores':{0:'spans'}},opset_version=17)
    quantize_dynamic(str(fp),str(q),weight_type=QuantType.QInt8,op_types_to_quantize=['MatMul'])
    graph=load(str(q))
    checker.check_model(graph)
    count=sum(n.op_type=='MatMulInteger' for n in graph.graph.node)
    require(count>=3,'Falta cuantización')
    runtime=session(q)
    for n in [1,7]:
        test=runtime.run(None,{'x':np.zeros((n,384),dtype='float32')})[0]
        require(test.shape==(n,SIZE) and np.isfinite(test).all(),'Salida no válida')
    summary=dict(contract=contract,encoder=encoder,schema=digest(FIELDS),
                 previous=sha_file(previous/'version.json') if previous else None,
                 added=added,corrected=changed,skipped=skipped,total=len(ledger),int8_ops=count,
                 synthetic=sum(v['origin']=='synthetic' for v in ledger.values()),
                 **{f:sha_file(folder/f) for f in ('estado.npz','registro.json',q.name)})
    (folder/'version.json').write_text(json.dumps(summary,indent=2))
    return summary


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('models',type=Path)
    parser.add_argument('base',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--previous',type=Path)
    parser.add_argument('--private',type=Path)
    parser.add_argument('--cache',type=Path)
    g=parser.add_mutually_exclusive_group(required=True)
    g.add_argument('--review',type=Path)
    g.add_argument('--seed',choices=['initial','context','dialogs','mrs','refuerzo'])
    a=parser.parse_args()
    ranges={'initial':(0,102),'context':(102,None),'dialogs':(114,None),'mrs':(154,None),'refuerzo':(408,None)}
    if a.seed=='context':
        require(a.previous,'Falta la primera versión')
    print(json.dumps(fit(a.output,a.models,a.base,a.cache,a.previous,a.review,a.private,ranges.get(a.seed)),indent=2))
