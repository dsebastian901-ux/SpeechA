"""Paired CPU timing on development queue. Reuse the same model process."""
from hechos import *
from inferir import Detector,timeline
from memoria import reconstruct
from time import perf_counter
from statistics import median
import resource


def run(base,version,private,queue):
    texts=registry(private)
    d=Detector(base,version)
    elapsed=[]
    memory=[]
    total=0
    for row in rows(queue):
        text=texts[row['key']]
        t=perf_counter()
        result=timeline(d,text)
        elapsed.append(perf_counter()-t)
        total+=len(result['events'])
        t=perf_counter()
        for _ in range(10):
            reconstruct(result['events'])
        memory.append((perf_counter()-t)/10)
    return dict(calls=len(elapsed),segments=total,median_s=median(elapsed),mean_s=sum(elapsed)/len(elapsed),
                memory_ms=1000*sum(memory)/len(memory),peak_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024)


if __name__=='__main__':
    print(json.dumps(run(*map(Path,sys.argv[1:])),indent=2))
