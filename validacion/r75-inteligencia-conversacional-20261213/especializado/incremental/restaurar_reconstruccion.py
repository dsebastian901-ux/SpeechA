"""Restore checks with real weights and private real-text probes. No fitting."""
import argparse
import hashlib
from pathlib import Path
import json
import numpy as np
import onnxruntime as ort
from hechos import HERE,rows,require
from app.conversation_core.specialized import Features,session
from respaldo_privado import fingerprint


def probe(root):
    ort.disable_telemetry_events()
    encoder=Features(root/'models',HERE.parents[1]/'hibrido/manifest.json')
    texts=list(rows(root/'corpus/DEVELOPMENT.jsonl'))[:3]
    vectors=[encoder(r['text'])[0] for r in texts]
    models=sorted((root/'models').rglob('*.onnx'))
    models=[p for p in models if 'mini' not in p.relative_to(root/'models').parts]
    records=[]
    for path in models:
        runtime=session(path)
        two='mask' in {i.name for i in runtime.get_inputs()}
        values=[]
        for x in vectors:
            inputs=dict(x=x[None],mask=np.ones((1,len(x)),dtype='float32')) if two else dict(x=x)
            outputs=runtime.run(None,inputs)
            require(all(np.isfinite(v).all() for v in outputs),'Salida no finita')
            values.append([hashlib.sha256(v.tobytes()).hexdigest() for v in outputs])
        records.append(dict(model=path.relative_to(root).as_posix(),sha256=fingerprint(path),outputs=values))
    return dict(models=records,probes=[dict(key=r['key'],text_sha256=hashlib.sha256(r['text'].encode()).hexdigest()) for r in texts])


def restored(root):
    expected=json.loads((root/'restoration_probe.json').read_text())
    # Sondas antiguas de Windows traen separadores invertidos en 'model'.
    for record in expected.get('models',[]):
        record['model']=record['model'].replace('\\','/')
    actual=probe(root)
    require(expected==actual,'Las inferencias restauradas no coinciden')
    import onnx
    import torch
    from onnx import numpy_helper
    import sys
    sys.path.insert(0,str(HERE.parent))
    from entrenar import Head
    state_reports=[]
    for path in sorted((root/'models/incremental').glob('*/estado.npz')):
        with np.load(path,allow_pickle=False) as state:
            weights=np.linalg.solve(state['gram'],state['rhs']).astype('float32')
        graph=onnx.load(str(path.parent/'hechos.onnx')).graph
        readout=next(numpy_helper.to_array(w) for w in graph.initializer if w.name=='readout')
        error=float(np.max(np.abs(weights-readout)))
        require(np.isfinite(weights).all() and error<1e-6,'El estado no reconstruye su lectura')
        state_reports.append(dict(model=path.parent.name,readout_max_error=error,incremental_state_restorable=True))
    optimizers=[]
    for path in sorted((root/'models/heads').glob('*.pt')):
        ckpt=torch.load(path,map_location='cpu',weights_only=True)
        model=Head();model.temporal=ckpt['temporal'];model.load_state_dict(ckpt['model'])
        optimizer=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.02)
        optimizer.load_state_dict(ckpt['training']['optimizer'])
        torch.set_rng_state(ckpt['training']['torch_rng'])
        optimizers.append(path.stem)
    report=dict(real_onnx_files=len(actual['models']),real_text_probes=len(actual['probes']),
        inference_outputs_identical=True,incremental_states=state_reports,optimizer_states_loaded=optimizers,
        original_weights_reproduced=False,training_executed=False,network_required=False,
        platform='Linux x64 / Python 3.12 / isolated environment on same host')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=['probe','verify']);p.add_argument('root',type=Path)
    a=p.parse_args()
    if a.command=='probe':
        r=probe(a.root);(a.root/'restoration_probe.json').write_text(json.dumps(r,indent=2))
        print(json.dumps(dict(models=len(r['models']),probes=len(r['probes']))))
    else:
        r=restored(a.root);(a.root/'restauracion_final.json').write_text(json.dumps(r,indent=2))
        print(json.dumps(r,indent=2))
