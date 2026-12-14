"""Immutable snapshots and local experimental selection. Production never reads this file."""
from hechos import HERE, Path, sys, rows, json, require, sha, registry
from prueba import CASES, Detector
from hashlib import sha256
import os, tempfile, datetime


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()


def verify(folder):
    meta=json.loads((folder/'version.json').read_text())
    for name in ['registro.json','estado.npz','hechos.int8.onnx']:
        require(fingerprint(folder/name)==meta[name],'Artefacto alterado '+name)
    return fingerprint(folder/'version.json')


def compare(base,parent,child):
    previous=verify(parent)
    candidate=verify(child)
    ancestor=json.loads((child/'version.json').read_text())['previous']
    require(ancestor==previous,'Padre incorrecto')
    models=[Detector(base,path) for path in (parent,child)]
    tests=[('sondas',[(q+' '+a,-1,{'accion':y}) for q,a,y in CASES])]
    for suite in ['semillas','dialogos']:
        tests.append((suite,[(r['text'],r['evidence']['index'],r['fields'])
                             for r in rows(HERE/(suite+'.jsonl'))]))
    # Same local window, distinct distant condition. This exposes the context limit.
    middle=' ¿Desea revisar las dos fechas? Un momento, busco mi calendario. ¿Quedamos entonces en los dos pagos? Sí, de acuerdo.'
    tests.append(('distancia',[(prefix+middle,-1,{'accion':action}) for prefix,action in [
        ('Soy el titular y pagaré ambos importes sin condiciones.', 'COMPROMISO'),
        ('Soy el titular y ambos abonos siguen sujetos al depósito de mi sueldo.', 'TENTATIVA')]]))
    old,new=[json.loads((p/'registro.json').read_text()) for p in (parent,child)]
    require(old.keys()<=new.keys(),'Pérdida de registros')
    added=[r for name in ['ampliacion','refuerzo'] for r in rows(HERE/(name+'.jsonl'))
           if r['fields'] and 'seed:'+r['text_sha256'] in old]
    if added:
        tests.append(('ampliacion',[(r['text'],r['evidence']['index'],r['fields']) for r in added]))
    human=[key for key in new if not key.startswith('seed:')]
    if human:
        texts=registry(child.parent.parent)
        examples=[]
        for token in sorted(human):
            key,pos=token.split(':')
            require(sha(texts[key])==new[token]['text_sha256'],'Auditoría sin fuente')
            examples.append((texts[key],int(pos),new[token]['fields']))
        tests.append(('auditorias',examples))
    result=dict(previous=previous,candidate=candidate,suites={})
    for suite,data in tests:
        summary=dict(n=len(data),action=[0,0],exact=[0,0],losses=[],gains=[])
        for pos,(text,i,truth) in enumerate(data,1):
            pair=[m.infer(text)[1][i][0] for m in models]
            for j,p in enumerate(pair):
                summary['action'][j]+=int(p['accion']==truth['accion'])
                summary['exact'][j]+=int(all(p[k]==v for k,v in truth.items()))
            for key,value in truth.items():
                a,b=(p[key]==value for p in pair)
                if a!=b:
                    summary['losses' if a else 'gains'].append([pos,key])
        result['suites'][suite]=summary
    result['eligible']=not any(s['losses'] for s in result['suites'].values())
    return result


def selected(store):
    pointer=store/'experimental.json'
    if not pointer.exists():
        return store
    entry=json.loads(pointer.read_text())[-1]
    name=entry['version']
    require(name.isascii() and name.isalnum(),'Nombre inválido')
    target=store/name
    require(not target.is_symlink() and verify(target)==entry['hash'],'Selección alterada')
    return target


def select(base,store,name,restore=False):
    require(name.isascii() and name.isalnum(),'Versión no válida')
    target=store/name
    require(not target.is_symlink(),'Ruta indirecta')
    identity=verify(target)
    pointer=store/'experimental.json'
    history=json.loads(pointer.read_text()) if pointer.exists() else []
    if restore:
        require(any(x['version']==name and x['hash']==identity for x in history),'Versión desconocida')
    elif history:
        parent=store/history[-1]['version']
        require(verify(parent)==history[-1]['hash'],'Padre alterado')
        require(compare(base,parent,target)['eligible'],'Regresión detectada')
    else:
        require(name=='v2' and identity==json.loads((HERE/'desarrollo.json').read_text())['previous'],
                'Inicializar desde v2 original')
    Detector(base,target)
    history.append(dict(version=name,hash=identity,restore=restore,
                        utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
    with tempfile.NamedTemporaryFile('w',dir=store,delete=False) as f:
        json.dump(history,f,indent=2)
    os.replace(f.name,pointer)
    return history[-1]


if __name__=='__main__':
    action,base,store,*args=sys.argv[1:]
    base,store=Path(base),Path(store)
    require(action in ['compare','select','restore'],'Operación desconocida')
    if action=='compare':
        result=compare(base,store/args[0],store/args[1])
    else:
        result=select(base,store,args[0],action=='restore')
    print(json.dumps(result,indent=2))
