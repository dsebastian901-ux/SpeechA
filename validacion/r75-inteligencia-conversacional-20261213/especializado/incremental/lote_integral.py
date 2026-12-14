"""Local paired processing. One model load per batch, one ASR per audio."""
from pathlib import Path
from time import perf_counter
import argparse
import json
import sys
from collections import Counter
from hechos import HERE,require,rows,sha
from integral import run,Detector,WhisperRecognizer,operational
from app.models.transcriptions import TranscriptionModel


def peak():
    if sys.platform=='win32':
        import ctypes
        from ctypes import wintypes
        class Counters(ctypes.Structure):
            _fields_=[('cb',wintypes.DWORD),('faults',wintypes.DWORD),('peak',ctypes.c_size_t),
                      ('rest',ctypes.c_size_t*7)]
        counters=Counters()
        counters.cb=ctypes.sizeof(counters)
        process=ctypes.windll.kernel32.GetCurrentProcess
        process.restype=wintypes.HANDLE
        ok=ctypes.windll.psapi.GetProcessMemoryInfo(wintypes.HANDLE(process()),
                                                  ctypes.byref(counters),counters.cb)
        return counters.peak/2**20 if ok else None
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(2**20 if sys.platform=='darwin' else 1024)


def batch(models,version,source,out,whisper=None,baseline=False):
    require(HERE.parents[3] not in [out.resolve(),*out.resolve().parents],'Usar destino privado')
    out.mkdir(mode=0o700)
    start=perf_counter()
    model=None if baseline else Detector(models,version)
    recognizer=WhisperRecognizer(whisper) if whisper else None
    counts=Counter()
    seen=set()
    with (out/'trazas.jsonl').open('x',encoding='utf8') as dest:
        for i,row in enumerate(rows(source)):
            tick=perf_counter()
            if recognizer:
                require('text' not in row,'Entrada acústica y textual mezcladas')
                audio=(source.parent/row['audio']).resolve()
                require(source.parent.resolve() in audio.parents,'Ruta fuera del lote')
                t,recognition=recognizer.transcribe(audio)
            else:
                require('audio' not in row and row['text'].strip(),'Se requiere texto')
                t=TranscriptionModel('audio.wav','',row['text'],duration_seconds=row.get('duration',0),
                                     segments=row.get('segments',[]))
                recognition={'mode':'ASR_PREVIO'}
            key=sha(t.text)
            require(key not in seen,'Transcripción duplicada')
            seen.add(key)
            output=run(t,operational(row.get('context') or {}),model,row.get('note'),paired=not baseline)
            result=output['result']
            counts['calls']+=1
            counts['firm']+=int(result['firm'])
            counts['review']+=int(result['quality']=='REVISAR')
            if not baseline:
                counts['status_difference']+=int(result['disagreement'])
                counts['notes']+=int(output['notes']['state']!='SIN_NOTA')
            dest.write(json.dumps(dict(row=i,source=key,recognition=recognition,output=output,
                                       seconds=perf_counter()-tick),default=str,ensure_ascii=False)+'\n')
    require(seen,'Lote vacío')
    summary=dict(mode='audio' if whisper else 'text',arm='r74' if baseline else 'paired',
                 counts=counts,seconds=round(perf_counter()-start,4),peak_mib=peak(),
                 model=model.model_id if model else None)
    (out/'resumen.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
    return summary


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('models','version','source','out'):
        p.add_argument(name,type=Path)
    p.add_argument('--whisper',type=Path)
    p.add_argument('--baseline',action='store_true')
    print(json.dumps(batch(**vars(p.parse_args()))))
