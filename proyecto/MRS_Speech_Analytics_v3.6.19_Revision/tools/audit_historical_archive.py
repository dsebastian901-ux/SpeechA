"""Audit inherited automatic metadata; never inspect text or create human labels."""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile


def audit(archive):
    archive=Path(archive);records=0;history_count=0;multiple=0;changed=0;unknown=0
    statuses=Counter();revisions=Counter();sources=set();transitions=Counter();allowed=Counter()
    with ZipFile(archive) as z:
        with z.open('corpus_no_verificado.jsonl') as stream:
            for line in stream:
                row=json.loads(line);records+=1;history=row.get('history') or []
                history_count+=len(history);multiple+=len(history)>1;allowed[str(row.get('training_allowed'))]+=1
                values={str(h.get('quality_automatic') or 'SIN RESULTADO') for h in history}
                changed+=len(values)>1
                for h in history:
                    statuses[str(h.get('quality_automatic') or 'SIN RESULTADO')]+=1
                    revisions[str(h.get('revision') or 'NO DOCUMENTADA')]+=1
                    sources.add(str(h.get('source') or 'NO DOCUMENTADA'))
                    if not h.get('date'):unknown+=1
                # Do not infer chronology from list order or turn changes into improvements.
                if len(values)>1:transitions['DISCREPANCIA_AUTOMATICA_NO_ADJUDICADA']+=1
    with archive.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
    return {'schema':'mrs-r78-inherited-history-audit-1','source_archive_sha256':digest,
        'records':records,'stored_evaluations':history_count,'referenced_sources':len(sources),
        'records_with_multiple_evaluations':multiple,'records_with_quality_discrepancy':changed,
        'evaluations_without_date':unknown,'automatic_results':dict(statuses),'revisions':dict(revisions),
        'recorded_training_allowed_values':dict(allowed),'training_performed':False,
        'call_text_inspected':False,'human_ground_truth_available':False,'independent_validation_proven':False,
        'verified_improvements':0,'limits':['El archivo contiene referencias y metadatos automáticos; no los checkpoints originales completos.',
            'No permite medir falsos aprobados, sensibilidad, exactitud ni fallas graves omitidas sin audio y referencias adjudicadas.',
            'Fechas de historial no se equiparan automáticamente a fechas de evaluación; no se ordenaron mejoras.',
            'No se alteraron particiones, etiquetas reservadas, reglas ni pesos.']}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('archive',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=audit(a.archive)
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k in {'records','stored_evaluations','referenced_sources','records_with_quality_discrepancy'}}))


if __name__=='__main__':main()
