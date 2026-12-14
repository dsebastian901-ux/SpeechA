"""Abrir exportaciones MRS locales sin modificar el checkpoint ni su dictamen."""
import argparse
import gzip
import json
import tempfile
from pathlib import Path
from asistencia import batch,report,inspect
from hechos import HERE,rows,save,require,sha
from integral import operational,normalize
from app.models.transcriptions import TranscriptionModel


def project(source):
    opener=gzip.open if source.suffix.lower()=='.gz' else open
    with opener(source,'rt',encoding='utf-8-sig') as f:
        items=json.load(f)['items']
    entries=[]
    mapping=[]
    seen={}
    for number,item in enumerate(items,1):
        raw=item.get('result') or {}
        text=raw.get('texto') or ''
        if not text.strip():
            mapping.append(dict(fila=number,estado='SIN_TEXTO'))
            continue
        t=TranscriptionModel.from_dict(raw)
        rel=item.get('relation') or {}
        note=next((v for data in [rel,rel.get('datos_excel_original') or {},item]
                   for k,v in data.items() if normalize(k).replace('_',' ') in
                   ('nota','notas','comentarios','nota de gestion','observaciones','gestion notas')
                   and isinstance(v,str) and v.strip()),None)
        key=sha(t.text)
        if key in seen:
            mapping.append(dict(fila=number,estado='TEXTO_REPETIDO_SIN_DICTAMINAR',coincide=seen[key]))
            continue
        seen[key]=number
        entries.append(dict(text=t.text,duration=t.duration_seconds,segments=t.segments,
                            context=operational(rel),note=note))
        mapping.append(dict(fila=number,estado='ANALIZADA',llamada=len(entries)))
    return entries,mapping


def process(source,out,models,version,whisper=None):
    require(not out.exists() and HERE.parents[3] not in (out.resolve(),*out.resolve().parents),
            'Indique una carpeta privada nueva fuera del proyecto')
    mapping=None
    if source.suffix.lower()=='.jsonl':
        summary=batch(models,version,source,out,whisper)
    else:
        require(not whisper,'Usar JSONL para audio')
        entries,mapping=project(source)
        require(entries,'Archivo sin transcripciones')
        with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
            data=Path(tmp)/'entrada.jsonl'
            save(data,entries)
            summary=batch(models,version,data,out)
        save(out/'filas.jsonl',mapping)
    report(out)
    decisions=[]
    for r in rows(out/'trazas.jsonl'):
        review=inspect(r['output'])
        decisions.append(dict(llamada=r['row']+1,mrs=review['result'],
                              resolucion_experimental=r['output']['trace']['resolution'],
                              revisar_divulgacion=review['possible_disclosures'],
                              estado_nota=r['output']['notes']['state']))
    save(out/'resultados_mrs.jsonl',decisions)
    return dict(analizadas=len(decisions),priorizadas=sum(bool(r['revisar_divulgacion']) for r in decisions),
                omitidas=len(mapping)-len(decisions) if mapping else 0)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for k in ('source','out','models','version'):
        parser.add_argument(k,type=Path)
    parser.add_argument('--whisper',type=Path)
    print(json.dumps(process(**vars(parser.parse_args()))))
