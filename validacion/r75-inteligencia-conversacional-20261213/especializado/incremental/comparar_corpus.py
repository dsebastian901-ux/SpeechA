"""Same test texts, separate sequential processes, immutable calls and spans."""
from lectura_corpus import *
from lote_integral import batch
from app.services.conversation_evidence import normalize


def fingerprint(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def freeze(folder,versions):
    data=load(folder,'RESERVED_TEST')
    labels=[]
    roles=dict(T='TERCERO',F='FAMILIAR',H='TITULAR')
    intents=dict(D='DESCONOCE',R='RECADO',P='REPORTADO',T='TENTATIVO',N='RECHAZO',C='FIRME')
    for line in (folder/'calls.txt').read_text().splitlines():
        num,role,intent,*flags=line.split()
        text=data[int(num)]['text']
        status=dict(D='NO CONOCEN A DEUDOR',R='MENSAJE CON '+roles[role],T='NO DEFINE FECHA DE PAGO',
                    N='NEGATIVA DE PAGO',C='CONVENIO').get(intent)
        labels.append(dict(key=sha(text),role=roles[role],intent=intents[intent],firm=intent=='C',
                           status=status,grave='grave' in flags))
    require(len(set(r['key'] for r in labels))==len(labels),'Duplicados')
    save(folder/'gold_text.jsonl',labels)
    save(folder/'batch.jsonl',[dict(text=data[int(line.split()[0])]['text'])
                               for line in (folder/'calls.txt').read_text().splitlines()])
    paths=[folder/name for name in ('gold_text.jsonl','batch.jsonl','RESERVED_TEST.refs','training.jsonl')]
    paths.extend(HERE/name for name in ('integral.py','indice_hechos.py','memoria.py','comparar_corpus.py','lote_integral.py'))
    paths.extend(v/'hechos.int8.onnx' for v in versions)
    save(folder/'frozen.jsonl',[dict(path=str(p),sha=fingerprint(p)) for p in paths])


def check(folder):
    require(all(fingerprint(Path(r['path']))==r['sha'] for r in rows(folder/'frozen.jsonl')),'Cambios tras congelar')


def evaluate(folder,models,v3,candidate,arm):
    versions=[v3,candidate]
    if arm=='freeze':
        return freeze(folder,versions)
    check(folder)
    require(arm in ('r74','v3','candidate'),'Brazo inválido')
    version=candidate if arm=='candidate' else v3
    require(str(version/'hechos.int8.onnx') in [r['path'] for r in rows(folder/'frozen.jsonl')],'Modelo distinto')
    report=batch(models,version,folder/'batch.jsonl',folder/arm,baseline=arm=='r74')
    check(folder)
    print(json.dumps(report))


if __name__=='__main__':
    evaluate(*map(Path,sys.argv[1:5]),sys.argv[5])
