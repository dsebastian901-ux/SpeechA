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
from respaldo_privado import backup,fingerprint,verify as verify_backup,recover_parts
import numpy as np


def checkpoint(root,stage):
    folder=root.parent/'mrs-r75-respaldos'
    folder.mkdir(parents=True,exist_ok=True)
    # .part de una corrida interrumpida: promover si verifica, apartar si no.
    for action in recover_parts(folder):
        print(json.dumps(dict(part_recovery=action)),flush=True)
    for existing in sorted(folder.glob(f'MRS_R75_Continuidad_*_{stage}.zip')):
        try:
            spec=verify_backup(existing)
        except Exception:
            continue  # backup() lo apartará si se reutiliza su nombre
        if spec.get('stage')==stage:
            report=dict(stage=stage,file=existing.name,reused=True,
                        bytes=existing.stat().st_size,sha256=fingerprint(existing),
                        files=len(spec['files']),zip_and_hashes_verified=True)
            print(json.dumps(dict(backup=report)),flush=True)
            return report
    numbers=[int(m[1]) for p in folder.glob('MRS_R75_Continuidad_*')
             if (m:=re.search(r'Continuidad_(\d+)_',p.name))]
    number=max(numbers,default=-1)+1
    out=folder/f'MRS_R75_Continuidad_{number:02d}_{stage}.zip'
    report=backup(root,out,stage)
    print(json.dumps(dict(backup=report)),flush=True)
    return report


def apart_incomplete(folder):
    """Aparta una etapa incompleta tras intentar verificarla; nunca borra."""
    folder=Path(folder)
    if not folder.exists():
        return None
    import datetime
    stamp=datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    target=folder.with_name(folder.name+f'-parcial-{stamp}')
    counter=1
    while target.exists():
        counter+=1
        target=folder.with_name(folder.name+f'-parcial-{stamp}-{counter}')
    shutil.move(str(folder),str(target))
    print(json.dumps(dict(incomplete_stage_aparted=str(target))),flush=True)
    return target


def completed_export(folder):
    """version.json presente y hashes de estado/registro/int8 íntegros."""
    folder=Path(folder)
    version=folder/'version.json'
    if not version.is_file():
        return None
    try:
        metadata=json.loads(version.read_text(encoding='utf8'))
        for filename in ('estado.npz','registro.json','hechos.int8.onnx'):
            if fingerprint(folder/filename)!=metadata[filename]:
                return None
        if not (folder/'hechos.onnx').is_file():
            return None
    except Exception:
        return None
    return metadata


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
    targets_path=root/'annotations/head_targets.jsonl'
    if targets_path.is_file():
        existing=[json.loads(line) for line in targets_path.read_text(encoding='utf8').splitlines() if line.strip()]
        require(existing==weak,'head_targets existente no coincide con el corpus/anotaciones actuales')
    else:
        save(targets_path,weak)
    folder=root/'models/heads'
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    model=Head();model.temporal=False
    records=[]
    heads_meta=folder/'heads.json'
    if heads_meta.is_file():
        try:
            records=json.loads(heads_meta.read_text(encoding='utf8')).get('models',[])
        except Exception:
            records=[]
    done={rec.get('name'):rec for rec in records if isinstance(rec,dict)}
    metadata=None
    resume_optimizer=None
    for name,epochs,con in [('media',10,False),('secuencia',10,False),('contraste',6,True)]:
        pt=folder/(name+'.pt');onnx_file=folder/(name+'.onnx')
        if name not in done and pt.is_file() and onnx_file.is_file() and (folder/(name+'.int8.onnx')).is_file():
            # Interrupción tras exportar y antes de heads.json: recuperar el
            # registro desde los pesos verificables en vez de reentrenar.
            try:
                probe=torch.load(pt,map_location='cpu',weights_only=True)
                if 'model' in probe and 'training' in probe:
                    rec=dict(name=name,sha256=fingerprint(folder/(name+'.int8.onnx')),
                             fp_bytes=onnx_file.stat().st_size,
                             int8_bytes=(folder/(name+'.int8.onnx')).stat().st_size,
                             recovered=True)
                    records.append(rec);done[name]=rec
            except Exception:
                pass
        if name in done and pt.is_file() and onnx_file.is_file():
            # Sub-etapa ya generada antes de la interrupción: verificar y
            # cargar pesos + optimizador + RNG para continuar la siguiente
            # sin reentrenar esta.
            ckpt=torch.load(pt,map_location='cpu',weights_only=True)
            require('model' in ckpt and 'training' in ckpt,'Checkpoint sin estado: '+name)
            model.load_state_dict(ckpt['model']);model.temporal=ckpt['temporal']
            resume_optimizer=ckpt['training'].get('optimizer')
            if ckpt['training'].get('torch_rng') is not None:
                torch.set_rng_state(ckpt['training']['torch_rng'])
            print(json.dumps(dict(backbone_stage_reused=name,
                optimizer_state=resume_optimizer is not None)),flush=True)
            if name=='secuencia' and not (root/'models/reconstruction.json').is_file():
                spec=dict(schema='mrs-r75-reconstructed-backbone-1',architecture='MiniLM384-Sequential64-Relation192',
                          original_weights_reproduced=False,backbone_sha256=fingerprint(folder/'secuencia.onnx'),
                          encoder=features.version,privacy_sha256=None)
                (root/'models/reconstruction.json').write_text(json.dumps(spec,indent=2),encoding='utf8')
            checkpoint(root,'proyeccion_'+name)
            continue
        if pt.exists() or onnx_file.exists():
            # Parcial no verificable como completa: apartar solo sus archivos
            # (no borrar) y reentrenar esta sub-etapa desde el estado previo.
            for partial in (pt,onnx_file,folder/(name+'.int8.onnx')):
                if partial.exists():
                    apart_incomplete(partial)
            records=[r for r in records if r.get('name')!=name]
        model.temporal=name!='media';model.train()
        start=time.perf_counter()
        losses=train(model,dataset,epochs,con,resume_optimizer=resume_optimizer)
        resume_optimizer=None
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
    folder=root/'models/incremental/semillas'
    existing=completed_export(folder)
    if existing is not None and (folder/'reconstruction.json').is_file():
        print(json.dumps(dict(seeds_stage_reused=True)),flush=True)
        checkpoint(root,'lectura_semillas')
        return existing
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
    if folder.exists():
        apart_incomplete(folder)
    report=export(net,folder,None,digest(['reconstructed',fingerprint(spec)]),features.version,
                  gram,rhs,ledger,len(seeds),0,0)
    shutil.copyfile(spec,folder/'reconstruction.json')
    report['reconstruction_sha256']=fingerprint(folder/'reconstruction.json')
    (folder/'version.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    checkpoint(root,'lectura_semillas')
    return report


def real_readout(root,annotations,previous,name):
    folder=root/'models/incremental'/name
    existing=completed_export(folder)
    if existing is not None and (folder/'learning.json').is_file() and (folder/'reconstruction.json').is_file():
        print(json.dumps(dict(real_stage_reused=name)),flush=True)
        checkpoint(root,name)
        return json.loads((folder/'learning.json').read_text(encoding='utf8'))
    if folder.exists():
        apart_incomplete(folder)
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
    report=export(net,folder,previous,digest(['reconstructed-real',fingerprint(annotations)]),features.version,
                  gram,rhs,ledger,added,changed,skipped)
    rec=json.loads(spec.read_text())
    privacy=previous/'privacy/hechos.int8.onnx'
    if not privacy.exists():privacy=previous/'hechos.int8.onnx'
    (folder/'privacy').mkdir(mode=0o700,exist_ok=True)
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
