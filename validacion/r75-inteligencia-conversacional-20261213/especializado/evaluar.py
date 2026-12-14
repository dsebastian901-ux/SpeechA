from datos import HERE,Path,sys,json,read
from app.conversation_core.specialized import Specialist,FLAGS,scores,session,LABELS
from time import perf_counter
import resource


def evaluate(folder,models,files):
    protocol=json.loads((HERE/'protocolo.json').read_text())
    ids=protocol['blind_test']
    data={r['alias']:r for r in read(files) if r['split']=='test'}
    start=perf_counter()
    model=Specialist(models,HERE.parent/'hibrido/manifest.json',folder,protocol['primary'])
    print(json.dumps(dict(load_s=round(perf_counter()-start,4),primary=model.name)),flush=True)
    secondary={name:session(folder/(name+'.int8.onnx')) for name in protocol['stages'] if name!=model.name}
    # Share exactly one feature pass. Measure only the primary pipeline before alternate scoring.
    for alias in ids:
        row=data[alias]
        tic=perf_counter()
        original=model.features
        values=original(row['text'])
        model.features=lambda text:values
        try:
            pred=model.predict(row['text'])
        finally:
            model.features=original
        elapsed=perf_counter()-tic
        result=model.shadow(row['transcription'],row['item'].get('relation') or {},pred)
        full=perf_counter()-tic
        predictions={model.name:dict(label=pred['label'],line=pred['line'],role=pred['role'],
                                     flags=''.join(str(int(pred['flags'][f]>=.5)) for f in FLAGS))}
        x,spans=values
        for name,head in secondary.items():
            z,a=scores(head,x)
            from app.conversation_core.specialized import ROLES
            predictions[name]=dict(label=LABELS[z[:8].argmax()],role=ROLES[z[8:13].argmax()],
                                   flags=''.join(str(int(s>=0)) for s in z[13:]),
                                   line=spans[a.argmax()]['line'] if name!='media' else None)
        print(json.dumps(dict(id=alias,predictions=predictions,semantic_s=round(elapsed,4),
              total_s=round(full,4),peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
              **result)),flush=True)


if __name__=='__main__':
    evaluate(Path(sys.argv[1]),sys.argv[2],sys.argv[3:])
