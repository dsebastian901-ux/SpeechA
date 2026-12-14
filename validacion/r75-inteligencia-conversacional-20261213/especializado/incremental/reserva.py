"""Freeze inputs and code, then materialize blinded text separately from predictions."""
from hechos import HERE,sys,Path,sha,rows,require,json,units,digest
from control import fingerprint,verify
import hashlib
import subprocess
from app.conversation_core.datasets import normalized
ROOT=HERE.parents[3]
APP=ROOT/'proyecto/MRS_Speech_Analytics_v3.6.19_Revision/app'
IDS=['T%02d'%n for n in range(17,31)]
sys.path.insert(0,str(HERE.parent))


def cohort(private):
    records=list(rows(private/'test.jsonl'))
    require(len(records)==30 and [r['id'] for r in records[16:]]==IDS,'Partición inesperada')
    output={}
    for r in records[16:]:
        require(r['key']==sha(normalized(r['text'])) and r['split']=='test','Fuente incorrecta')
        output[r['id']]=r
    return output


def freeze(private,models,version,files):
    groups=cohort(private)
    require(not set(x['key'] for x in groups.values()).intersection(
        r['key'] for f in ['dev','train','excluded'] for r in rows(private/(f+'.jsonl'))),'Contaminación')
    require(verify(version)==json.loads((HERE/'seleccion_mrs.json').read_text())[-1]['hash'],'Se requiere v3')
    engine=json.loads(next((ROOT/'validacion').glob('r74*/MANIFEST_MOTOR.json')).read_text())
    for name,expected in engine['files_sha256'].items():
        data=(APP/name).read_bytes()
        require(expected in (hashlib.sha256(data).hexdigest(),hashlib.sha256(data.replace(b'\r\n',b'\n')).hexdigest()),name)
    code=[*HERE.glob('*.py'),HERE.parent/'datos.py',*(APP/'conversation_core').glob('*.py'),HERE/'protocolo_integral.md']
    return dict(model=verify(version),onnx=fingerprint(version/'hechos.int8.onnx'),
                encoder=fingerprint(models/'mini/model_quint8_avx2.onnx'),r74=engine['engine_fingerprint'],
                inputs={k:sha(v['text']) for k,v in groups.items()},checkpoints=sorted(map(fingerprint,files)),
                code={str(p.relative_to(ROOT)):fingerprint(p) for p in sorted(code)})


def load(private,models,version,files):
    require(freeze(private,models,version,files)==json.loads((HERE/'congelado.json').read_text()),'Cambió el protocolo')
    from datos import read
    selected={r['alias']:r for r in read(files) if r.get('alias') in IDS}
    for key,x in cohort(private).items():
        require(selected[key]['text']==x['text'] and selected[key]['key']==x['key'],'Cambió la muestra')
    return selected


if __name__=='__main__':
    private,models,version,*files=map(Path,sys.argv[1:])
    with (HERE/'congelado.json').open('x') as f:
        json.dump(freeze(private,models,version,files),f,indent=2)
