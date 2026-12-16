"""Train MRS heads only. No test labels, equipment names or prior verdicts enter training."""
from datos import HERE,Path,json,sys,hashlib
from ejemplos import examples
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from time import perf_counter
from app.conversation_core.specialized import Features,LABELS,ROLES,FLAGS

SEED=7514
torch.set_num_threads(2)
torch.use_deterministic_algorithms(True)


class Head(nn.Module):
    def __init__(self):
        super().__init__()
        self.project=nn.Linear(384,64)
        self.relation=nn.Linear(64*3,64)
        self.select=nn.Linear(64,1)
        self.output=nn.Linear(64,len(LABELS)+len(ROLES)+len(FLAGS))
        self.temporal=True

    def forward(self,x,mask):
        h=torch.tanh(self.project(x*6))*mask.unsqueeze(-1)
        if self.temporal:
            zero=torch.zeros_like(h[:,:1])
            prev=torch.cat((zero,h[:,:-1]),1)
            nxt=torch.cat((h[:,1:],zero),1)
            h=h+torch.tanh(self.relation(torch.cat((prev,h,nxt),2)))
            scores=self.select(h).squeeze(-1)
        else:
            scores=torch.zeros_like(mask)
        weights=torch.softmax(scores+(mask-1)*10000,dim=1)
        pooled=(h*weights.unsqueeze(-1)).sum(dim=1)
        return self.output(pooled),weights,pooled


def batch(samples):
    length=max(len(r[0]) for r in samples)
    x=np.zeros((len(samples),length,384),dtype='float32')
    mask=np.zeros(x.shape[:2],dtype='float32')
    for i,(f,*_) in enumerate(samples):
        x[i,:len(f)]=f
        mask[i,:len(f)]=1
    return (torch.from_numpy(x),torch.from_numpy(mask),
            *(torch.tensor(v) for v in list(zip(*samples))[1:]))


def contrast(z,y):
    norm=F.normalize(z)
    sim=norm@norm.T/0.15
    diag=torch.eye(len(y),dtype=torch.bool)
    positives=(y[:,None]==y[None,:])&~diag
    logs=F.log_softmax(sim.masked_fill(diag,-1e4),dim=1)
    return -(logs*positives).sum()/positives.sum().clamp(min=1)


def train(model,data,epochs,contrastive,resume_optimizer=None):
    optimizer=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.02)
    if resume_optimizer is not None:
        # Reanudación: mismo optimizador (momentos y paso) de la etapa previa.
        optimizer.load_state_dict(resume_optimizer)
    losses=[]
    for epoch in range(epochs):
        order=torch.randperm(len(data)).tolist()
        total=0.
        for j in range(0,len(order),32):
            x,mask,y,role,flags,anchor,w=batch([data[i] for i in order[j:j+32]])
            valid=role>=0
            logits,att,z=model(x,mask)
            loss=(F.cross_entropy(logits[:,:8],y,reduction='none')*w).mean()
            if valid.any():
                loss=loss+.25*F.cross_entropy(logits[valid,8:13],role[valid])
                if (flags[valid]>=0).all():
                    loss=loss+.45*F.binary_cross_entropy_with_logits(logits[valid,13:],flags[valid].float())
                else:
                    known=(flags>=0)&valid[:,None]
                    if known.any():
                        loss=loss+.45*F.binary_cross_entropy_with_logits(logits[:,13:][known],flags[known].float())
            if model.temporal and (anchor>=0).any():
                loss=loss+.25*F.nll_loss(torch.log(att.clamp(min=1e-8)),anchor,ignore_index=-1)
            if contrastive:
                loss=loss+.20*contrast(z,y)
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),1.)
            optimizer.step()
            total+=float(loss.detach())*len(x)
        losses.append(round(total/len(data),5))
    model.training_checkpoint=dict(optimizer=optimizer.state_dict(),torch_rng=torch.get_rng_state(),
                                   epochs_completed=epochs,contrastive=contrastive)
    return losses


def save(model,folder,name):
    import onnx
    from onnxruntime.quantization import quantize_dynamic,QuantType
    fp=folder/(name+'.onnx')
    q=folder/(name+'.int8.onnx')
    model.eval()
    torch.onnx.export(model,(torch.zeros(1,6,384),torch.ones(1,6)),str(fp),opset_version=17,
        input_names=['x','mask'],output_names=['logits','attention','latent'],
        dynamic_axes={'x':{0:'batch',1:'length'},'mask':{0:'batch',1:'length'},
                      'attention':{0:'batch',1:'length'},'logits':{0:'batch'},'latent':{0:'batch'}})
    quantize_dynamic(str(fp),str(q),weight_type=QuantType.QInt8,op_types_to_quantize=['MatMul'])
    graph=onnx.load(str(q))
    onnx.checker.check_model(graph)
    count=sum(node.op_type=='MatMulInteger' for node in graph.graph.node)
    assert count>0
    return dict(name=name,sha256=hashlib.sha256(q.read_bytes()).hexdigest(),fp_bytes=fp.stat().st_size,
                int8_bytes=q.stat().st_size,quantized_matmuls=count)


def main(private,models,output,review=None):
    torch.manual_seed(SEED)
    output.mkdir(exist_ok=False)
    encoder=Features(models,HERE.parent/'hibrido/manifest.json',private/'vectors')
    data=[]
    verified={}
    if review:
        from revisar import validated
        verified=validated(private,review)
    for r in map(json.loads,(private/'train.jsonl').read_text(encoding='utf-8').splitlines()):
        assert r['split']=='train'
        x,spans=encoder(r['text'])
        if r['key'] in verified:
            label,role,flags,idx=verified[r['key']]
            data.append((x,LABELS.index(label),ROLES.index(role),flags,idx,2.))
        elif r['weak_target']:
            data.append((x,LABELS.index(r['weak_target']),-1,[0]*8,-1,.35))
    history=len(data)
    for s in examples():
        x,spans=encoder(s['text'])
        lo=s['text'].rindex(s['evidence'])
        idx=next(i for i,p in enumerate(spans) if p['lo']==lo)
        data.append((x,LABELS.index(s['label']),ROLES.index(s['role']),s['flags'],idx,1.))
    model=Head()
    model.temporal=False
    records=[]
    for name,epochs,con in [('media',10,False),('secuencia',10,False),('contraste',6,True)]:
        model.train()
        model.temporal=name!='media'
        start=perf_counter()
        losses=train(model,data,epochs,con)
        elapsed=perf_counter()-start
        rec=save(model,output,name)
        rec.update(losses=losses,train_s=round(elapsed,3))
        records.append(rec)
    metadata=dict(seed=SEED,encoder=encoder.version,weak=history-len(verified),verified=len(verified),
                  synthetic=len(data)-history,labels=LABELS,roles=ROLES,flags=FLAGS,models=records)
    (output/'heads.json').write_text(json.dumps(metadata,indent=2))


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
