"""Pruebas privadas con la partición conocida. No ajustan pesos."""
from pathlib import Path
import json
import sys
import tempfile
import zipfile
from hechos import registry,rows
from importar_corpus import prepare
from citas import locate,index_text


def check(private):
    data=list(registry(private).items())[:10]
    records=[dict(id=k,asr=t,estatus='IGNORAR') for k,t in data]
    records.extend([records[0],dict(id='empty',asr='')])
    with tempfile.TemporaryDirectory() as folder:
        archive=Path(folder)/'inputs.zip'
        out=Path(folder)/'result'
        with zipfile.ZipFile(archive,'w') as z:
            z.writestr('table.jsonl',''.join(json.dumps(r)+'\n' for r in records))
        counts=prepare(private,archive,'table.jsonl',out,'asr','id')
        assert counts['rows']=={'HISTORIAL':11} and counts['empty']==1
        assert all(not list(rows(out/(name+'.jsonl'))) for name in
                   ('DEVELOPMENT','VALIDATION','RESERVED_TEST'))
    for _,text in data:
        index=index_text(text)
        for word in text.split():
            if len(word)>4:
                a=text.index(word)
                assert (a,a+len(word)-1) not in locate(index,word[:-1])
    print('Exclusión histórica y límites de citas comprobados')


if __name__=='__main__':
    check(Path(sys.argv[1]))
