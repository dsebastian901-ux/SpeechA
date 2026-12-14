"""Measure text inference without embedding cache on the selected queue (Linux)."""
import resource
from time import perf_counter
from inferir import Detector,timeline
from hechos import Path,sys,registry,rows,json

if __name__=='__main__':
    base,version,private,queue=map(Path,sys.argv[1:])
    texts=registry(private)
    keys=[r['key'] for r in rows(queue)]
    start=perf_counter()
    model=Detector(base,version)
    ready=perf_counter()
    n=sum(len(timeline(model,texts[k])['events']) for k in keys)
    elapsed=perf_counter()-ready
    print(json.dumps(dict(calls=len(keys),segments=n,load_s=round(ready-start,3),
        seconds=round(elapsed,3),seconds_per_call=round(elapsed/len(keys),4),
        peak_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1)),indent=2))
