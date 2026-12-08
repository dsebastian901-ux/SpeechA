"""Compare independently frozen expectations with two production checkpoints.

Private inputs stay external. This tool never selects an expected result from
Excel or modifies a checkpoint, score, rule, audio, or transcription.
"""
import argparse
import hashlib
import json
from pathlib import Path
import unicodedata
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def key(value):
    return ''.join(c for c in unicodedata.normalize('NFD',str(value or'').upper())if unicodedata.category(c)!='Mn')


def quality(value):
    value=str(value or'')
    return 'APROBADO'if value.startswith('APROBADO')else value


def compare(expected,baseline,current):
    """Match by complete original transcript hash, never filename or ordinal."""
    rows=expected['rows']
    def index(checkpoint):
        result={}
        for item in checkpoint.get('items',[]):
            text=(item.get('result')or{}).get('texto','')
            stamp=hashlib.sha256(text.encode('utf-8')).hexdigest()
            if stamp in result:raise ValueError('Transcripciones duplicadas; no es posible asociar expectativas de manera unívoca.')
            result[stamp]=item
        return result
    before,after=index(baseline),index(current)
    hashes={row['source_transcript_sha256']for row in rows}
    if set(before)!=hashes or set(after)!=hashes:raise ValueError('El lote no coincide con las conversaciones de aceptación independientes.')
    result=[]
    def codes(item):return sorted({f['code']for f in(item.get('classification')or{}).get('decision_findings',[])if f.get('severity')in{'REVIEW','CRITICAL','PENDING_ALERT'}})
    for row in rows:
        a,b=before[row['source_transcript_sha256']],after[row['source_transcript_sha256']]
        ma,mb=a.get('analytics_metadata')or{},b.get('analytics_metadata')or{}
        ca,cb=a.get('classification')or{},b.get('classification')or{}
        qa,qb=quality(ca.get('clasificacion')),quality(cb.get('clasificacion'))
        sa=(ma.get('status_validation')or{}).get('detected_status');sb=(mb.get('status_validation')or{}).get('detected_status')
        score=b.get('compliance_score');approved=qb=='APROBADO'
        if approved and (not isinstance(score,(int,float))or score<80):raise ValueError('Aprobación inferior a 80 puntos en salida productiva.')
        result.append({'case':row['case'],'expected_quality':row['quality_expected'],'quality_before':ca.get('clasificacion'),
            'quality_after':cb.get('clasificacion'),'quality_matches':qb==row['quality_expected'],
            'expected_management':row['management_expected'],'management_before':sa,'management_after':sb,
            'management_matches':key(sb)==key(row['management_expected']),
            'expected_contact':row['contact_expected'],'contact_after':mb.get('quality_contact_type'),
            'score_before':a.get('compliance_score'),'score_after':score,
            'penalties_after':[{'id':p.get('id'),'points':p.get('points'),'invalidates':p.get('invalidates')}for p in mb.get('penalties',[])],
            'blocking_codes_before':codes(a),'remaining_blocking_codes':codes(b),'resolved_blocking_codes':sorted(set(codes(a))-set(codes(b))),
            'independent_evidence':row['evidence_independent'],'independent_chronology':row['chronology'],'evidence_limits':row['remaining_evidence'],
            'primary_dependency_resolution':mb.get('context_dependency_resolution')or{},
            'resolved_correctly_from_review':qa=='REVISAR'and qb!='REVISAR'and qb==row['quality_expected'],
            'approval_unexpected':approved and row['quality_expected']!='APROBADO'})
    from collections import Counter
    return {'independent_expectations_immutable':True,'matching_method':'SHA256_OF_COMPLETE_SOURCE_TRANSCRIPT',
        'calls':len(rows),'counts_before':dict(Counter(x['quality_before']for x in result)),
        'counts_after':dict(Counter(x['quality_after']for x in result)),
        'quality_matches':sum(r['quality_matches']for r in result),'management_matches':sum(r['management_matches']for r in result),
        'resolved_correctly_from_review':sum(r['resolved_correctly_from_review']for r in result),
        'unexpected_approvals':sum(r['approval_unexpected']for r in result),
        'acceptance_complete':all(r['quality_matches']and r['management_matches']for r in result),'rows':result}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['expected','baseline','current','output']:parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Seleccione un archivo de salida nuevo; no se sobrescriben entradas ni resultados.')
    from app.services.local_io import read_text
    load=lambda p:json.loads(read_text(p))
    result=compare(load(args.expected),load(args.baseline),load(args.current))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items()if k!='rows'},ensure_ascii=False))


if __name__=='__main__':
    from app.services.access_service import require_admin_tool
    require_admin_tool()
    main()
