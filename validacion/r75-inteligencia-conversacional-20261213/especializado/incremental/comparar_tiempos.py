"""Paired latency, same inputs, alternating order, no disk cache. Linux CPU."""
from hechos import Path,sys,rows,registry,json
from inferir import timeline,Detector
from time import perf_counter
from statistics import median


def measure(base,versions,private,queue):
    models=[Detector(base,versions/name) for name in ('v2','v3')]
    texts=registry(private)
    pairs=[]
    for i,row in enumerate(rows(queue)):
        sample=[0,0]
        for j in (i%2,1-i%2):
            start=perf_counter()
            timeline(models[j],texts[row['key']])
            sample[j]=perf_counter()-start
        pairs.append(sample)
    return {name:dict(n=len(samples),mean_s=round(sum(samples)/len(samples),5),
                      median_s=round(median(samples),5)) for name,samples in zip(('v2','v3'),zip(*pairs))}


if __name__=='__main__':
    print(json.dumps(measure(*map(Path,sys.argv[1:])),indent=2))
