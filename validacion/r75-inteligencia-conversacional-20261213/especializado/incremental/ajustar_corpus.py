"""Private low-weight branch. Never registers a hypothesis as an audit."""
from actualizar import *
from lectura_corpus import load


def train(folder,models,base,previous,out,delta=False,resolution=False):
    require(HERE.parents[3] not in (out.resolve(),*out.resolve().parents),'Salida privada')
    data={r['key']:r['text'] for r in load(folder,'DEVELOPMENT')}
    require(all(not set(data).intersection(r['key'] for r in load(folder,p))
                for p in ['VALIDATION','RESERVED_TEST']),'Fuga de prueba')
    source=folder/'resolucion/nuevos.jsonl' if resolution else folder/('delta.jsonl' if delta else 'training.jsonl')
    items=list(rows(source))
    net=Relation(base)
    features=Features(models,HERE.parents[1]/'hibrido/manifest.json')
    meta=json.loads((previous/'version.json').read_text())
    if resolution:
        parent=json.loads((HERE/'alertas.json').read_text())['third']['assisted']['model']
    elif delta:
        parent=json.loads((HERE/'comparacion_corpus.json').read_text())['candidate']['model']
    else:
        parent=json.loads((HERE/'congelado.json').read_text())['onnx']
    require(meta['encoder']==features.version and meta['schema']==digest(FIELDS)
            and meta['hechos.int8.onnx']==parent,'Base incompatible')
    for f in ('estado.npz','registro.json','hechos.int8.onnx'):
        require(sha_file(previous/f)==meta[f],'Base modificada')
    with np.load(previous/'estado.npz',allow_pickle=False) as state:
        gram,rhs=state['gram'],state['rhs']
    ledger=json.loads((previous/'registro.json').read_text())
    weight=.5
    for item in items:
        require(item['part']=='DEVELOPMENT' and item['origin']=='BLIND_TEXT_HYPOTHESIS'
                and item['human_verified'] is False,'Origen incorrecto')
        text=data[item['key']]
        checked(item,text)
        i=item['evidence']['index']
        token=item['key']+':'+str(i)
        require(token not in ledger,'Objetivo repetido')
        x,_=features(text)
        v=net.vectors(torch.from_numpy(x))[i].numpy().astype(float)
        gram+=weight*np.outer(v,v)
        rhs+=weight*np.outer(v,target(item['fields']))
        ledger[token]=dict(fields=item['fields'],text_sha256=sha(text),weight=weight,
                           origin='provisional_text',reviewer=None)
    require(len(items)>0,'Sin datos')
    contract=digest(['provisional_only',sha_file(HERE/'ajustar_corpus.py'),sha_file(source)])
    report=export(net,out,previous,contract,features.version,gram,rhs,ledger,len(items),0,0)
    print(json.dumps(dict(added=len(items),int8_ops=report['int8_ops'])))


if __name__=='__main__':
    require(sys.argv[6:] in ([],['--delta'],['--resolution']),'Modo desconocido')
    train(*map(Path,sys.argv[1:6]),delta='--delta' in sys.argv,resolution='--resolution' in sys.argv)
