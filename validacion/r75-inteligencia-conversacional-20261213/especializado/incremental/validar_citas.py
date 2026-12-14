"""Retrieval only. Known training partition, never the final calls."""
import json
import sys
from pathlib import Path
from time import perf_counter
from hechos import registry,units
from citas import index_text,locate,claims
from integral import run,Detector,notes
from app.models.transcriptions import TranscriptionModel


def check(private,models,version):
    texts=list(registry(private).values())[:311]
    metrics={}
    for name,convert in [('literal',str),('mayusculas',str.upper)]:
        old=correct=ambiguous=wrong=n=0
        for text in texts:
            index=index_text(text)
            for s in units(text):
                a,b=s['lo'],s['hi']
                while text[b-1].isspace():
                    b-=1
                q=convert(text[a:b])
                n+=1
                old+=text.count(q)==1 and text.find(q)==a
                hits=locate(index,q)
                correct+=hits==[(a,b)]
                ambiguous+=len(hits)>1
                wrong+=len(hits)==1 and hits!=[(a,b)]
        assert not wrong
        metrics[name]=dict(consultas=n,antes=old,ahora=correct,ambiguas=ambiguous,erroneas=wrong)
    detector=Detector(models,version)
    start=perf_counter()
    for text in texts[:5]:
        t=TranscriptionModel('audio.wav','',text)
        first=units(text)[0]
        note=text[first['lo']:first['hi']].upper()
        result=run(t,{},detector,note,paired=True)
        assert result['r74']==run(t,{})
        assert result['result']['promotion'] is False
        assert result['notes']['authority'] is False
        matches=result['notes']['claims'][0]['matches']
        assert matches and 0 in matches[0]['events']
        for m in matches:
            assert text[m['start']:m['end']]==m['source']
    metrics['integracion']=dict(llamadas=5,segundos_con_control_r74=round(perf_counter()-start,3))
    return metrics


if __name__=='__main__':
    print(json.dumps(check(*map(Path,sys.argv[1:])),indent=2))
