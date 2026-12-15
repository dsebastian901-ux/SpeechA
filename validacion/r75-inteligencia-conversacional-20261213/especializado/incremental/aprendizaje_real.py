"""Admission and grouped learning on COMPLETE private development conversations.

No automatic pseudo-labeling, new encoder, changed policy weights, or web UI.
The assisted readout keeps its existing 0.5 experimental weight; verified human
contributions in the parent ledger cannot be overwritten by assisted readings.
"""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import shutil
from hechos import HERE, checked, digest, FIELDS, json, require, rows, save, sha
from lectura_corpus import load
from app.conversation_core.datasets import normalized


def private_destination(out):
    require(HERE.parents[3] not in (out.resolve(), *out.resolve().parents), 'Salida privada fuera de Git obligatoria')
    require(not out.exists(), 'La salida ya existe')


def admit(folder, annotations, allowed_origins=('BLIND_TEXT_HYPOTHESIS',)):
    """Validate every source before creating a candidate or modifying any matrix."""
    development=load(folder,'DEVELOPMENT')
    data={r['key']:r['text'] for r in development}
    require(len(data)==len(development),'Conversación duplicada')
    protected={sha(normalized(r['text'])) for p in ('VALIDATION','RESERVED_TEST') for r in load(folder,p)}
    require(not protected.intersection(data), 'Contaminación de desarrollo')
    grouped=defaultdict(list)
    seen=set()
    for item in rows(annotations):
        require(item.get('origin') in allowed_origins and item.get('human_verified') is False
                and item.get('part')=='DEVELOPMENT', 'Solo anotaciones asistidas separadas')
        allowed={'key','text_sha256','fields','evidence','origin','part','human_verified'}
        if item['origin']=='RULE_ASSISTED_TEXT':
            allowed.add('method')
        require(set(item)<=allowed,
                'Campos externos o predicciones no autorizados')
        key=item['key']
        require(key in data,'Muestra ajena a desarrollo')
        checked(item,data[key])
        token=(key,item['evidence']['index'])
        require(token not in seen,'Fragmento repetido')
        seen.add(token)
        grouped[key].append(item)
    require(grouped,'Sin anotaciones')
    return data,dict(grouped)


def prepare(folder, annotations, out):
    private_destination(out)
    data,grouped=admit(folder,annotations)
    out.mkdir(mode=0o700)
    save(out/'conversaciones_completas.jsonl',[
        dict(key=k,text=data[k],text_sha256=sha(data[k]),annotations=sorted(v,key=lambda r:r['evidence']['index']))
        for k,v in sorted(grouped.items())])
    save(out/'anotaciones_asistidas.jsonl',[r for k in sorted(grouped) for r in grouped[k]])
    summary=dict(conversations=len(grouped),fragments=sum(map(len,grouped.values())),
                 actions=Counter(r['fields']['accion'] for v in grouped.values() for r in v),
                 human_confirmations_added=0,full_context=True,
                 supervision=digest(sorted((k,sha(data[k]),v) for k,v in grouped.items())))
    (out/'manifest.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
    return summary


def train(folder, annotations, models, base, previous, out, min_conversations=200, min_fragments=1000):
    private_destination(out)
    data,grouped=admit(folder,annotations)
    require(len(grouped)>=min_conversations and sum(map(len,grouped.values()))>=min_fragments,
            'Ampliación insuficiente: no entrenar con unas decenas de fragmentos')
    # Import training dependencies only after source admission. Inference remains ONNX.
    from actualizar import Relation, Features, np, torch, target, sha_file, export
    meta=json.loads((previous/'version.json').read_text())
    features=Features(models,HERE.parents[1]/'hibrido/manifest.json')
    require(meta['encoder']==features.version and meta['schema']==digest(FIELDS),'Padre incompatible')
    for name in ('estado.npz','registro.json','hechos.int8.onnx'):
        require(sha_file(previous/name)==meta[name],'Padre alterado')
    privacy=previous/'privacy'/'hechos.int8.onnx'
    expected=json.loads((HERE/'alertas.json').read_text())['third']['assisted']['model']
    require(privacy.is_file() and sha_file(privacy)==expected,'Falta el padre de privacidad conservado')
    net=Relation(base)
    ledger=json.loads((previous/'registro.json').read_text())
    with np.load(previous/'estado.npz',allow_pickle=False) as state:
        gram,rhs=state['gram'].copy(),state['rhs'].copy()
    weight=.5  # Same assisted weight as ajustar_corpus.py, never an operational weight.
    added=changed=skipped=0
    changed_conversations=set()
    for key,items in sorted(grouped.items()):
        # Encode and project ONCE per complete conversation, preserving both sides
        # and the original unit indices. Never train on detached fragments.
        x,_=features(data[key])
        vectors=net.vectors(torch.from_numpy(x)).numpy().astype(float)
        for item in items:
            token=key+':'+str(item['evidence']['index'])
            prior=ledger.get(token)
            if prior:
                require(prior['origin']=='provisional_text' and prior['weight']==weight,
                        'Una lectura asistida no sustituye confirmación humana ni semilla')
                require(prior['text_sha256']==sha(data[key]),'Fuente distinta del padre')
                if prior['fields']==item['fields']:
                    skipped+=1
                    continue
            v=vectors[item['evidence']['index']]
            if prior:
                rhs-=weight*np.outer(v,target(prior['fields']))
                changed+=1
            else:
                gram+=weight*np.outer(v,v)
                added+=1
            rhs+=weight*np.outer(v,target(item['fields']))
            changed_conversations.add(key)
            ledger[token]=dict(fields=item['fields'],text_sha256=sha(data[key]),weight=weight,
                               origin='provisional_text',reviewer=None)
    require(added+changed>=min_fragments and len(changed_conversations)>=min_conversations,
            'Ampliación insuficiente de hechos nuevos; los ya incorporados no cuentan')
    contract=digest(['complete_real_conversations',sha_file(annotations),sha_file(Path(__file__)),meta])
    report=export(net,out,previous,contract,features.version,gram,rhs,ledger,added,changed,skipped)
    (out/'privacy').mkdir(mode=0o700)
    shutil.copyfile(privacy,out/'privacy'/'hechos.int8.onnx')
    require(sha_file(out/'privacy'/'hechos.int8.onnx')==expected,'Privacidad no conservada')
    report.update(conversations=len(grouped),full_context=True,privacy=expected,
                  selected=False,human_confirmations_added=0)
    (out/'aprendizaje.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('prepare')
    b=sub.add_parser('train')
    for parser in (a,b):
        for name in ('folder','annotations','out'):
            parser.add_argument(name,type=Path)
    for name in ('models','base','previous'):
        b.add_argument('--'+name,type=Path,required=True)
    args=vars(p.parse_args())
    command=args.pop('command')
    print(json.dumps((prepare if command=='prepare' else train)(**args),indent=2))
