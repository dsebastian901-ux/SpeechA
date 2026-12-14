"""Prueba de transporte local con un registro histórico de desarrollo."""
from auditar_lote_mrs import *
from hechos import registry
import sys


def check_adapter(private,models,version):
    text=list(registry(private).values())[30]
    row=dict(result=dict(texto=text),relation=dict(estatus_grabacion='EXCLUIR'),
             classification=dict(clasificacion='EXCLUIR'))
    with tempfile.TemporaryDirectory() as d:
        src=Path(d)/'lote.json.gz'
        with gzip.open(src,'wt',encoding='utf8') as f:
            json.dump(dict(items=[row,{},row]),f)
        entries,mapping=project(src)
        assert len(entries)==1 and entries[0]['text']==text and entries[0]['context']=={}
        assert [r['estado'] for r in mapping]==['ANALIZADA','SIN_TEXTO','TEXTO_REPETIDO_SIN_DICTAMINAR']
        out=Path(d)/'out'
        result=process(src,out,models,version)
        assert result['analizadas']==1 and result['omitidas']==2
        assert next(rows(out/'resultados_mrs.jsonl'))['mrs']==next(rows(out/'trazas.jsonl'))['output']['r74']['result']
        assert (out/'Auditoria.html').is_file()
        print('Adaptador verificado')


if __name__=='__main__':
    check_adapter(*map(Path,sys.argv[1:]))
