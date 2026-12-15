"""Actual reconstruction using the existing Head/Relation/export algorithms.

Every successful training stage is synchronously backed up before another
training is allowed. No legacy identity, historical human labels or independent
inspection history are claimed for reconstructed artifacts.
"""
import argparse
from collections import Counter,defaultdict
import shutil
import time
import re
from hechos import HERE,Path,json,rows,require,save,sha,digest,FIELDS,checked
from respaldo_privado import backup,fingerprint
import numpy as np


def checkpoint(root,stage):
    folder=root.parent/'mrs-r75-respaldos'
    numbers=[int(m[1]) for p in folder.glob('MRS_R75_Continuidad_*.zip')
             if (m:=re.search(r'Continuidad_(\d+)_',p.name))]
    number=max(numbers,default=-1)+1
    out=folder/f'MRS_R75_Continuidad_{number:02d}_{stage}.zip'
    report=backup(root,out,stage)
    print(json.dumps(dict(backup=report)),flush=True)
    return report


def encoder(root):
    from app.conversation_core.specialized import Features
    return Features(root/'models',HERE.parents[1]/'hibrido/manifest.json',root/'vectors')


def backbone(root,annotations):
    import sys,torch
    sys.path.insert(0,str(HERE.parent))
    from entrenar import Head,train,save as export_head,SEED
    from ejemplos import examples
    from app.conversation_core.specialized import LABELS,ROLES,FLAGS
    torch.manual_seed(SEED)
    features=encoder(root)
    grouped=defaultdict(list)
    for row in rows(annotations):grouped[row['key']].append(row)
    targets={'COMPROMISO':'FIRME','TENTATIVA':'TENTATIVO','RECHAZO':'RECHAZO','PAGO_PREVIO':'REPORTADO',
             'RECADO_ACEPTADO':'RECADO','RECADO_RECHAZADO':'NORECADO','DESCONOCIMIENTO':'DESCONOCE'}
    weak=[];dataset=[];processed=0
    for r in rows(root/'corpus/DEVELOPMENT.jsonl'):
        labels={targets[a['fields']['accion']] for a in grouped[r['key']] if a['fields']['accion'] in targets}
        if len(labels)!=1:continue
        label=next(iter(labels))
        x,_=features(r['text'])
        dataset.append((x,LABELS.index(label),-1,[0]*8,-1,.35))
        weak.append(dict(key=r['key'],label=label,origin='RULE_ASSISTED_CALL_TARGET',human_verified=False))
        processed+=1
        if processed%100==0:print(json.dumps(dict(backbone_real_encoded=processed)),flush=True)
    n_real=len(dataset)
    for r in examples():
        x,spans=features(r['text'])
        lo=r['text'].rindex(r['evidence'])
        idx=next(i for i,s in enumerate(spans) if s['lo']==lo)
        dataset.append((x,LABELS.index(r['label']),ROLES.index(r['role']),r['flags'],idx,1.))
    save(root/'annotations/head_targets.jsonl',weak)
    folder=root/'models/heads'
    folder.mkdir(mode=0o700)
    model=Head();model.temporal=False
    records=[]
    for name,epochs,con in [('media',10,False),('secuencia',10,False),('contraste',6,True)]:
        model.temporal=name!='media';model.train()
        start=time.perf_counter()
        losses=train(model,dataset,epochs,con)
        # Preserve optimizer and RNG state, not just inference artifacts.
        torch.save(dict(model=model.state_dict(),training=model.training_checkpoint,
                        temporal=model.temporal,seed=SEED),folder/(name+'.pt'))
        rec=export_head(model,folder,name)
        rec.update(losses=losses,train_s=time.perf_counter()-start)
        records.append(rec)
        metadata=dict(seed=SEED,encoder=features.version,weak=n_real,verified=0,
            synthetic=len(dataset)-n_real,labels=LABELS,roles=ROLES,flags=FLAGS,models=records,
            training_origin='RECONSTRUCTED_RULE_ASSISTED_AND_INHERITED_SEEDS',original_weights_reproduced=False)
        (folder/'heads.json').write_text(json.dumps(metadata,indent=2),encoding='utf8')
        if name=='secuencia':
            spec=dict(schema='mrs-r75-reconstructed-backbone-1',architecture='MiniLM384-Sequential64-Relation192',
                      original_weights_reproduced=False,backbone_sha256=fingerprint(folder/'secuencia.onnx'),
                      encoder=features.version,privacy_sha256=None)
            (root/'models/reconstruction.json').write_text(json.dumps(spec,indent=2),encoding='utf8')
        checkpoint(root,'proyeccion_'+name)
    return metadata


def seed_readout(root):
    from actualizar import Relation,WIDTH,SIZE,target,export,torch
    features=encoder(root)
    spec=root/'models/reconstruction.json'
    base=root/'models/heads/secuencia.onnx'
    net=Relation(base,spec)
    gram=np.eye(WIDTH)*.12;rhs=np.zeros((WIDTH,SIZE));ledger={}
    seeds=[r for name in ('semillas','dialogos') for r in rows(HERE/(name+'.jsonl'))]
    for r in seeds:
        checked(r,r['text'])
        x,_=features(r['text'])
        v=net.vectors(torch.from_numpy(x))[r['evidence']['index']].numpy().astype(float)
        gram+=np.outer(v,v);rhs+=np.outer(v,target(r['fields']))
        ledger['seed:'+r['text_sha256']]=dict(fields=r['fields'],text_sha256=r['text_sha256'],weight=1.,origin='synthetic',reviewer=None)
    folder=root/'models/incremental/semillas'
    report=export(net,folder,None,digest(['reconstructed',fingerprint(spec)]),features.version,
                  gram,rhs,ledger,len(seeds),0,0)
    shutil.copyfile(spec,folder/'reconstruction.json')
    report['reconstruction_sha256']=fingerprint(folder/'reconstruction.json')
    (folder/'version.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    checkpoint(root,'lectura_semillas')
    return report


def real_readout(root,annotations,previous,name):
    from actualizar import Relation,target,export,torch
    from aprendizaje_real import admit
    data,grouped=admit(root/'corpus',annotations,allowed_origins=('RULE_ASSISTED_TEXT','BLIND_TEXT_HYPOTHESIS'))
    require(len(grouped)>=200 and sum(map(len,grouped.values()))>=1000,'Ampliación real insuficiente')
    features=encoder(root)
    spec=root/'models/reconstruction.json'
    net=Relation(root/'models/heads/secuencia.onnx',spec)
    previous=Path(previous)
    metadata=json.loads((previous/'version.json').read_text())
    for filename in ('hechos.int8.onnx','estado.npz','registro.json'):
        require(fingerprint(previous/filename)==metadata[filename],'Padre alterado')
    require(features.version==metadata['encoder'],'Codificador incompatible')
    with np.load(previous/'estado.npz',allow_pickle=False) as state:
        gram,rhs=state['gram'].copy(),state['rhs'].copy()
    ledger=json.loads((previous/'registro.json').read_text())
    added=changed=skipped=0;methods=Counter()
    for n,(key,items) in enumerate(sorted(grouped.items()),1):
        x,_=features(data[key]);vectors=net.vectors(torch.from_numpy(x)).numpy().astype(float)
        for item in items:
            token=key+':'+str(item['evidence']['index']);prior=ledger.get(token)
            if prior:
                require(prior['origin'] in {'provisional_text','rule_assisted_text'} and prior['weight']==.5,
                        'No sobrescribir aportes humanos o semillas')
                if prior['fields']==item['fields']:
                    skipped+=1;continue
            v=vectors[item['evidence']['index']]
            if prior:
                rhs-=.5*np.outer(v,target(prior['fields']));changed+=1
            else:
                gram+=.5*np.outer(v,v);added+=1
            rhs+=.5*np.outer(v,target(item['fields']))
            ledger[token]=dict(fields=item['fields'],text_sha256=sha(data[key]),weight=.5,
                origin='rule_assisted_text' if item['origin']=='RULE_ASSISTED_TEXT' else 'provisional_text',reviewer=None)
            methods[item.get('method',item['origin'])]+=1
        if n%100==0:print(json.dumps(dict(real_projected=n,added=added,changed=changed)),flush=True)
    require(added+changed>0,'Sin hechos nuevos ni corregidos')
    folder=root/'models/incremental'/name
    report=export(net,folder,previous,digest(['reconstructed-real',fingerprint(annotations)]),features.version,
                  gram,rhs,ledger,added,changed,skipped)
    rec=json.loads(spec.read_text())
    privacy=previous/'privacy/hechos.int8.onnx'
    if not privacy.exists():privacy=previous/'hechos.int8.onnx'
    (folder/'privacy').mkdir(mode=0o700)
    shutil.copyfile(privacy,folder/'privacy/hechos.int8.onnx')
    rec['privacy_sha256']=fingerprint(privacy)
    (folder/'reconstruction.json').write_text(json.dumps(rec,indent=2),encoding='utf8')
    report.update(reconstruction_sha256=fingerprint(folder/'reconstruction.json'))
    (folder/'version.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    learning=dict(conversations=len(grouped),added=added,changed=changed,skipped=skipped,methods=methods,
                  annotations_sha256=fingerprint(annotations),human_confirmations_added=0,
                  original_weights_reproduced=False,selected=False)
    (folder/'learning.json').write_text(json.dumps(learning,indent=2),encoding='utf8')
    checkpoint(root,name)
    return learning


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('phase',choices=['backbone','seeds','real'])
    p.add_argument('root',type=Path)
    p.add_argument('--annotations',type=Path)
    p.add_argument('--previous',type=Path)
    p.add_argument('--name',default='real01')
    args=p.parse_args()
    if args.phase=='backbone':result=backbone(args.root,args.annotations)
    elif args.phase=='seeds':result=seed_readout(args.root)
    else:result=real_readout(args.root,args.annotations,args.previous,args.name)
    print(json.dumps(result,indent=2),flush=True)
