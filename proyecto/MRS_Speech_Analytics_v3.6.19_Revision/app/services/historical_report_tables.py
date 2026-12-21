"""Human-readable audit tables from saved report rows; no adjudication authority."""
from collections import Counter
from app.services.historical_report_audit import ND,CONFIRMED
from app.services.historical_report_service import metrics


def rows_for_reports(dataset,rows):
    review=[];graves=[];dictamination=[];inference=[];exclusions=[];strengths=[]
    recurrence=Counter((r['gestor'],f) for r in rows for f in {x['code'] for x in r['grave_findings']})
    for r in rows:
        if r['classification']=='REVISAR':
            for f in r['review_findings']:
                review.append([r['file'],r['gestor'],r['supervisor'],' | '.join(f['categories']),f['code'],f['reason'],f['review_route'],
                    ' | '.join(e['quote'] for e in f['evidence']) or ND,
                    ' | '.join(f"{e['start']}–{e['end']}" for e in f['evidence'] if e['start'] is not None and e['end'] is not None) or ND])
        for f in r['grave_findings']:
            graves.append([r['file'],r['gestor'],r['supervisor'],r['mora'],r['classification'],f['code'],f['rule'],f['reason'],f['evidence'],f['window'],r['score'],f['state'],f['confirmation_basis'],recurrence[(r['gestor'],f['code'])],f['priority']])
        d=r['dictamination'];dictamination.append([r['file'],r['gestor'],r['supervisor'],d['registered'],d['detected'],d['final_label'],d['proposed_correction'],d['applied_correction'],d['human_state'],d['attribution'],d['reason'],' | '.join(e['quote'] for e in d['evidence']) or ND])
        a=r['specialist_audit'];inference.append([r['file'],a['state'],a['execution_recorded'],a['model_id'],a['proposal_generated'],a['proposal_consumed'],a['evidence_consumed'],a['normative_decision'],a['score_changed'],a['classification_changed'],a['accredited'],a['source_lineage_verified'],a['trace_input_matches'],a['failed_checks'],a['scope']])
        for reason in r['exclusions']:exclusions.append([r['file'],r['gestor'],r['classification'],r['score'],reason])
        for f in r['strengths']:strengths.append([r['file'],r['gestor'],r['supervisor'],f['criterion'],' | '.join(e['quote'] for e in f['evidence']),'ACIERTO REGISTRADO CON EVIDENCIA; NO AUDITORÍA NUEVA'])
    return {'review':review,'graves':graves,'dictamination':dictamination,'inference':inference,'exclusions':exclusions,'strengths':strengths}


def recommendations(rows):
    grouped={}
    for r in rows:
        for finding in r['grave_findings']:
            key=(r['supervisor'],r['gestor'],finding['code'],'ATENCIÓN INMEDIATA')
            value=grouped.setdefault(key,{'calls':set(),'confirmed':0,'evidence':False})
            value['calls'].add(r['call_key']);value['confirmed']+=finding['state']==CONFIRMED
            value['evidence']|=finding['evidence']!=ND
        for error in r['errors']:
            code=error['code'];urgent=error['grave'] or any(k in code for k in ('PEN003','PEN005','ARCO','FECHA','PRIV','AMENAZA'))
            cadence='ATENCIÓN INMEDIATA' if urgent else 'MEJORA SEMANAL'
            key=(r['supervisor'],r['gestor'],code,cadence)
            value=grouped.setdefault(key,{'calls':set(),'confirmed':0,'evidence':False});value['calls'].add(r['call_key']);value['evidence']|=bool(error['evidence'])
    result=[]
    for (supervisor,gestor,code,cadence),value in sorted(grouped.items()):
        action=('Revisar el hallazgo y su evidencia registrada; confirmar atribución y regla antes de imputar una falta.' if value['evidence'] else
            'Recuperar evidencia y auditar el hallazgo; el registro disponible no basta para atribuir una falta al gestor.')
        if cadence=='MEJORA SEMANAL':action+=' Retroalimentar el criterio únicamente cuando esté confirmado.'
        result.append([supervisor,gestor,code,len(value['calls']),cadence,action,value['confirmed']])
    return result


def person_metrics(name,rows):
    m=metrics(rows);a=m['percentages']['approval']
    return [name,m['calls'],m['conclusive'],m['quality_average'],m['average_denominator'],m['approved_conclusive'],a['value'],a['numerator'],a['denominator'],m['not_approved'],m['review'],m['severe'],m['minor'],m['corrected_labels'],m['human_confirmed_corrections'],m['excluded_calls'],m['dictamination_discrepancies'],m['dictamination_not_available'],m['evidenced_strength_calls']]
