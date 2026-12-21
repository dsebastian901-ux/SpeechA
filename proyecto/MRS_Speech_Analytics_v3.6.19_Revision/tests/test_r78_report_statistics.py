"""Reporting populations and evidence provenance; never model accuracy."""
from copy import deepcopy
from hashlib import sha256
import json
import pytest
from app.services.historical_report_service import HistoricalReportService as H,metrics
from app.services.historical_report_audit import ND,CONFIRMED,POSSIBLE,AUTOMATIC,INSUFFICIENT,TECHNICAL


def item(i,status='APROBADO',score=90,meta=None,**extra):
    return {'relation':{'id_llamada':str(i),'archivo_original':f'demo-{i}.wav','fecha':'2026-12-20','gestor':'Gestor DEMO','supervisor':'Lucía','mora':'2 PV','estatus_grabacion':'NO DEFINE FECHA DE PAGO'},
        'result':{'texto':'Texto sintético, no una conversación real.'},'classification':{'clasificacion':status},
        'status':'completado','compliance_score':score,'analytics_metadata':meta or {},**extra}


def checkpoint(tmp,name,items,day='2026-12-21T10:00:00Z',version='r78',individual=True):
    rows=deepcopy(items)
    for row in rows:
        if individual:row.setdefault('analytics',{})['analysis_date']=day
    path=tmp/name;path.write_text(json.dumps({'items':rows,'version':version,'updated_at':day}),encoding='utf-8');return path


def test_denominators_do_not_include_review_errors_or_contradictions(tmp_path):
    rows=[item(1,score=80),item(2,'FALLA_GRAVE',60),item(3,'REVISAR',100),item(4,'ERROR',100),
        item(5,score=100,meta={'critical_failures':[{'id':'PEN003','invalidates':True}]}),item(6,score=None),item(7,'UNRECOGNIZED',100)]
    m=metrics(H.load([checkpoint(tmp_path,'a.json',rows)])['calls'])
    assert m['calls']==7 and m['conclusive']==m['average_denominator']==2
    assert m['quality_average']==70 and m['quality_sum']==140
    assert m['percentages']['approval']=={'numerator':1,'denominator':2,'population':'LLAMADAS CON CALIDAD CONCLUYENTE Y PUNTAJE VÁLIDO','value':50.0}
    assert m['excluded_calls']==5 and m['severe']==2


def test_zero_population_has_no_percentage_or_quality_estimate():
    m=metrics([]);assert m['quality_average'] is None
    assert m['percentages']['approval']['value'] is None and m['percentages']['approval']['denominator']==0
    assert m['hostility'] is None


def test_missing_hostility_is_not_evaluated_absence(tmp_path):
    data=H.load([checkpoint(tmp_path,'a.json',[item(1),item(2,meta={'treatment_validation':{'offensive_language_detected':False}}),
        item(3,meta={'treatment_validation':{'offensive_language_detected':True,'offensive_language_evidence':[{'text':'Indicio sintético'}]}}),
        item(4,meta={'hostile_interlocutor_exception':{'audio_verified':True,'interlocutor_hostile_or_lascivious':True}})])])
    m=metrics(data['calls']);assert m['hostility_states'][ND]==1
    assert m['hostility_states']['HOSTILIDAD EVALUADA Y NO DETECTADA']==1
    assert m['hostility_states']['HOSTILIDAD PENDIENTE DE CORROBORACIÓN']==1
    assert m['hostility']==1


def test_review_multiple_findings_keep_one_call_and_preserve_quotes(tmp_path):
    f=[{'code':'PRIVACY_REVIEW','severity':'REVIEW','reasons':['Riesgo de privacidad'],'evidence':[{'quote':'Evidencia sintética','start':3,'end':4}]},
       {'code':'THIRD_REVIEW','severity':'REVIEW','reasons':['Tercera escucha sin resolución']},
       {'code':'THIRD_REVIEW','severity':'REVIEW','reasons':['Tercera escucha sin resolución']}]
    data=H.load([checkpoint(tmp_path,'a.json',[item(1,'REVISAR',85,{'shared_classification':{'clasificacion':'REVISAR','decision_findings':f}})])])
    r=data['calls'][0];m=metrics(data['calls'])
    assert m['review']==1 and m['review_categories']['Riesgos de privacidad']==1
    assert m['review_categories']['Tercera escucha sin resolución']==1
    assert len(r['review_findings'])==2 and r['review_findings'][0]['evidence'][0]['start']==3
    assert m['review_routes']['REQUIERE REVISIÓN HUMANA']==1 and m['review_routes'][TECHNICAL]==1


def test_review_without_findings_stays_insufficient(tmp_path):
    r=H.load([checkpoint(tmp_path,'a.json',[item(1,'REVISAR')])])['calls'][0]
    assert r['review_findings'][0]['review_route']==INSUFFICIENT
    assert r['review_findings'][0]['reason']==ND


def test_severe_levels_do_not_treat_automatic_invalidation_as_human_confirmation(tmp_path):
    raw=item(1,'FALLA_GRAVE',80,{'critical_failures':[{'id':'PEN003','invalidates':True,'category':'Privacidad'}],
         'privacy_validation':{'evidence':[{'text':'Evidencia sintética','start':1,'end':3}]}})
    raw['result']['texto']='Evidencia sintética'
    confirmed=deepcopy(raw);confirmed['relation']['id_llamada']='2';confirmed['relation']['archivo_original']='demo-2.wav'
    confirmed['analytics_metadata']['confirmed_critical_findings']={'PEN003':{'human_verified':True,'reviewer':'AUDITOR DEMO','reviewed_at':'2026-12-21','source_sha256':sha256(raw['result']['texto'].encode()).hexdigest()}}
    data=H.load([checkpoint(tmp_path,'a.json',[raw,confirmed])])
    assert data['calls'][0]['grave_findings'][0]['state']==AUTOMATIC
    assert data['calls'][1]['grave_findings'][0]['state']==CONFIRMED
    assert metrics(data['calls'])['quality_average']==80  # never force a grave score to zero


def test_filters_choose_version_population_before_latest_and_keep_evaluation_counts(tmp_path):
    a=checkpoint(tmp_path,'a.json',[item(1,score=70)],version='r77')
    b=checkpoint(tmp_path,'b.json',[item(1,score=90),item(2)],day='2026-12-22T10:00:00Z')
    d=H.load([a,b,a]);selected=H.selection(d,version='r77')
    assert len(d['calls'])==2 and len(d['evaluations'])==3 and d['duplicate_checkpoints']==1
    assert len(selected['calls'])==len(selected['evaluations'])==1
    assert selected['calls'][0]['score']==70 and len(selected['sources'])==1
    assert len(H.selection(d,checkpoint='b.json')['calls'])==2


def test_save_time_alone_cannot_certify_historical_improvement(tmp_path):
    a=checkpoint(tmp_path,'a.json',[item(1,score=70)],individual=False)
    b=checkpoint(tmp_path,'b.json',[item(1,score=100)],day='2026-12-22T10:00:00Z',individual=False)
    d=H.load([a,b]);assert d['history'][0]['verification']=='EVOLUCIÓN NO DETERMINABLE'
    assert metrics(d['calls'])['quality_average'] is None
    assert any('fecha individual' in w for w in d['warnings'])


def test_human_audit_bound_to_exact_source_and_prior_evaluation(tmp_path):
    a=checkpoint(tmp_path,'a.json',[item(1,'REVISAR')],version='r77')
    before=H.load([a])['calls'][0]
    new=item(1,'APROBADO_ETIQUETA_CORREGIDA',90)
    new['quality_audit']={'human_verified':True,'reviewer':'AUDITOR DEMO','reviewed_at':'2026-12-22',
        'final_classification':'APROBADO_ETIQUETA_CORREGIDA','source_sha256':sha256(new['result']['texto'].encode()).hexdigest(),
        'improvement_confirmed':True,'before_evaluation_id':before['evaluation_id'],'label_correction_confirmed':True}
    b=checkpoint(tmp_path,'b.json',[new],day='2026-12-22T10:00:00Z')
    d=H.load([a,b]);assert d['history'][0]['verified_improvement']
    assert metrics(d['calls'])['human_confirmed_corrections']==1
    # Import order cannot change an attestation's evaluation identity.
    reverse=H.load([b,a]);assert reverse['history'][0]['verified_improvement']


def test_unrelated_human_actor_confirmation_never_confirms_quality(tmp_path):
    row=item(1,'APROBADO_ETIQUETA_CORREGIDA',meta={'contact_confirmation':{'human_verified':True,'reviewer':'AUDITOR'}})
    r=H.load([checkpoint(tmp_path,'a.json',[row])])['calls'][0]
    assert r['human_audit']['verified'] is False and metrics([r])['human_confirmed_corrections'] is None


def test_synthetic_fixture_matches_saved_pilot_shape_and_legacy_stays_unaccredited(tmp_path):
    row=item(1,'REVISAR',meta={'local_learned_runtime':{'status':'EXECUTED','model_id':'MODEL_ID'},
        'learned_conversation':{'model_id':'MODEL_ID','trace':{'source':'other'}}})
    p=tmp_path/'resultado.json';p.write_text(json.dumps({'rows':[{'audio':'demo-1.wav','item':row,'specialist_proof':{
        'executed_and_source_bound':False,'failed_checks':['source_lineage_verified','trace_input_matches'],
        'conclusion':'LEGACY_SOURCE_REPRESENTATION_MISMATCH_IDENTIFIED'}}]}))
    d=H.load([p]);r=d['calls'][0]
    assert r['specialist_audit']['state']=='DISCREPANCIA DE REPRESENTACIÓN LEGACY'
    assert r['specialist_audit']['accredited'] is False
    assert r['classification']=='REVISAR'


def test_loading_and_exporting_never_modifies_sources_or_runs_models(tmp_path,monkeypatch):
    import app.services.local_learned_runtime as R
    monkeypatch.setattr(R,'load_detector',lambda *a:pytest.fail('Reporting cannot load any model'))
    p=checkpoint(tmp_path,'a.json',[item(1),item(2,'REVISAR')]);original=p.read_bytes()
    d=H.load([p]);H.selection(d,gestor='Gestor DEMO');metrics(d['calls'])
    assert p.read_bytes()==original


def test_existing_privacy_user_confirmation_is_recognized_only_for_its_bound_source(tmp_path):
    from app.services.privacy_disclosure_review import disclosure_candidates,make_disclosure_confirmation
    raw=item(1,'FALLA_GRAVE',75)
    raw['relation']['numero_de_tarjeta']='0000000000000000' # explicitly synthetic
    raw['result'].update(archivo='demo-1.wav',texto='Tercero: Soy su hermano. Gestor: Su saldo es de 5000 pesos.',duracion_segundos=90)
    candidates=disclosure_candidates(raw['result'],raw['relation']);assert candidates
    record=make_disclosure_confirmation(raw['result'],raw['relation'],candidates[0],actor_confirmed=True,third_party_confirmed=True)
    raw['privacy_disclosure_confirmation']=record
    raw['analytics_metadata']={'critical_failures':[{'id':'PEN003','invalidates':True}],
        'privacy_validation':{'evidence':[record['evidence']]}}
    other=deepcopy(raw);other['relation']['id_llamada']='2';other['relation']['archivo_original']='demo-2.wav'
    d=H.load([checkpoint(tmp_path,'a.json',[raw,other])])
    assert d['calls'][0]['grave_findings'][0]['state']==CONFIRMED
    assert d['calls'][1]['grave_findings'][0]['state']==AUTOMATIC
    assert d['calls'][0]['human_audit']['verified'] is False # privacy != whole-call adjudication


def test_data_coverage_uses_all_selected_calls_not_only_nonmissing_denominator(tmp_path):
    one=item(1);two=item(2);two['relation'].pop('gestor');two['result'].pop('texto')
    m=metrics(H.load([checkpoint(tmp_path,'a.json',[one,two])])['calls'])
    assert m['coverage']['gestor']['percentage']['value']==50
    assert m['coverage']['gestor']['percentage']['denominator']==2
    assert m['coverage']['transcription']['not_available']==1
    assert m['coverage']['transcription']['negative']==0


def test_medium_name_alone_does_not_invent_a_second_listening_result(tmp_path):
    meta={'shared_classification':{'clasificacion':'REVISAR','decision_findings':[{'code':'MODEL_MEDIUM_UNKNOWN','severity':'REVIEW','reasons':['Modelo Medium no acreditado']} ]}}
    r=H.load([checkpoint(tmp_path,'a.json',[item(1,'REVISAR',meta=meta)])])['calls'][0]
    assert not any('Segunda escucha sin resolución' in f['categories'] for f in r['review_findings'])


def test_exported_history_uses_independent_points_not_a_false_trend(tmp_path):
    from PIL import Image
    from app.services.historical_report_exports import trend_chart
    output=tmp_path/'history.png'
    trend_chart([{'version':'r77','metrics':{'quality_average':80,'calls':4}},
                 {'version':'r78','metrics':{'quality_average':80,'calls':7}}],output,'DEMO')
    image=Image.open(output)
    assert image.getpixel((600,145))!=(118,87,213) # no purple line connecting different populations


def test_missing_quality_audit_and_motive_do_not_become_personal_strengths(tmp_path):
    r=H.load([checkpoint(tmp_path,'a.json',[item(1)])])['calls'][0];m=metrics([r])
    assert m['evidenced_strength_calls'] is None and m['dictamination_not_available']==1
    assert m['coverage']['individual_evaluation_date']['available']==1
    assert m['coverage']['individual_version_provenance']['negative']==1


def test_missing_excel_validation_never_means_zero_invalid_links(tmp_path):
    data=H.load([checkpoint(tmp_path,'a.json',[item(1)])]);m=metrics(data['calls'])
    assert m['without_excel'] is None
    assert m['coverage']['excel_linked']['not_available']==1


def test_quality_audit_for_a_different_classification_cannot_confirm_current_label(tmp_path):
    raw=item(1,'REVISAR')
    raw['quality_audit']={'human_verified':True,'reviewer':'AUDITOR DEMO','reviewed_at':'2026-12-22','final_classification':'APROBADO',
        'source_sha256':sha256(raw['result']['texto'].encode()).hexdigest(),'label_correction_confirmed':True}
    row=H.load([checkpoint(tmp_path,'a.json',[raw])])['calls'][0]
    assert not row['human_audit']['verified']


def test_saved_dates_are_displayed_as_utc_without_replacing_the_original_clock():
    from app.services.historical_report_service import timestamp_label
    assert timestamp_label(1797768000)=='2026-12-20T12:00:00+00:00'
    assert timestamp_label(None)==timestamp_label('not a date')==ND


def test_historical_excel_labels_save_time_and_retains_real_evaluation_dates(tmp_path):
    from openpyxl import load_workbook
    from pathlib import Path
    from app.services.historical_report_exports import generate
    a=checkpoint(tmp_path,'a.json',[item(1)],version='r77')
    b=checkpoint(tmp_path,'b.json',[item(1)],day='2026-12-22T10:00:00Z')
    paths=generate(H.load([a,b]),tmp_path/'export',formats=('xlsx',))['files']
    wb=load_workbook(next(p for p in paths if Path(p).suffix=='.xlsx'),read_only=True)
    headers=[c.value for c in wb['Comparativo histórico'][1]]
    assert 'Fecha evaluación anterior UTC' in headers
    assert 'Guardado checkpoint UTC (no fecha de evaluación)' in [c.value for c in wb['Evolución por checkpoint'][1]]
    values=list(wb['Comparativo histórico'].values)[1]
    assert values[headers.index('Fecha evaluación anterior UTC')]=='2026-12-21T10:00:00+00:00'
    assert len(values[headers.index('Origen anterior')])==64
    wb.close()


def test_severe_recurrence_counts_distinct_calls_not_repeated_findings(tmp_path):
    from app.services.historical_report_tables import rows_for_reports
    row=item(1,'FALLA_GRAVE',80,{'critical_failures':[{'id':'PEN003','invalidates':True}]})
    d=H.load([checkpoint(tmp_path,'a.json',[row])]);r=d['calls'][0]
    r['grave_findings'].append(deepcopy(r['grave_findings'][0]))
    assert all(f[13]==1 for f in rows_for_reports(d,d['calls'])['graves'])


def test_contradictory_stored_specialist_proof_cannot_be_reaccredited(tmp_path):
    raw=item(1,'REVISAR');sha=sha256(raw['result']['texto'].encode()).hexdigest()
    raw['analytics_metadata']={'local_learned_runtime':{'status':'EXECUTED','model_id':'f'*64,'execution_receipt':{
        'model_id':'f'*64,'input_sha256':sha,'actual_neural_execution_proven':True,
        'operations':{'minilm':{'successful_calls':1},'specialist':{'successful_calls':1}}}},
        'learned_conversation':{'model_id':'f'*64,'trace':{'source':sha}}}
    raw['_saved_specialist_proof']={'executed_and_source_bound':False,'failed_checks':['runtime_model_matches']}
    r=H.load([checkpoint(tmp_path,'a.json',[raw])])['calls'][0]
    assert r['specialist_audit']['accredited'] is False
    assert 'runtime_model_matches' in r['specialist_audit']['failed_checks']


@pytest.mark.parametrize('date,quote',[('not a date','Texto sintético, no una conversación real.'),('2026-12-21','Quote absent from transcript')])
def test_human_grave_requires_a_date_and_a_quote_bound_to_saved_text(tmp_path,date,quote):
    raw=item(1,'FALLA_GRAVE',80,{'critical_failures':[{'id':'PEN003','invalidates':True}],
        'privacy_validation':{'evidence':[{'text':quote}]}})
    raw['analytics_metadata']['confirmed_critical_findings']={'PEN003':{'human_verified':True,'reviewer':'AUDITOR DEMO','reviewed_at':date,'source_sha256':sha256(raw['result']['texto'].encode()).hexdigest()}}
    row=H.load([checkpoint(tmp_path,'a.json',[raw])])['calls'][0]
    assert row['grave_findings'][0]['state']==AUTOMATIC


@pytest.mark.parametrize('state',['ERROR','failed','Fallido'])
def test_explicit_failed_processing_is_excluded_without_changing_the_saved_label(tmp_path,state):
    raw=item(1);raw['status']=state
    row=H.load([checkpoint(tmp_path,'a.json',[raw])])['calls'][0];m=metrics([row])
    assert m['technical_errors']==1 and m['conclusive']==0
    assert row['classification']=='APROBADO' and row['score']==90


def test_pending_hostility_without_an_evaluation_does_not_certify_zero(tmp_path):
    row=H.load([checkpoint(tmp_path,'a.json',[item(1,'REVISAR',meta={'treatment_validation':{'hostile_interlocutor_review_required':True}})])])['calls'][0]
    assert metrics([row])['hostility'] is None


def test_ppt_strengths_require_actual_saved_criterion_evidence(tmp_path):
    from pathlib import Path
    from pptx import Presentation
    from app.services.historical_report_exports import generate
    raw=item(1);raw['analytics']={'observations':[{'criterion':'Claridad DEMO','passed':True,'evidence':[{'quote':'Cita sintética'}]}]}
    paths=generate(H.load([checkpoint(tmp_path,'a.json',[raw])]),tmp_path/'export',formats=('pptx',))['files']
    p=next(p for p in paths if Path(p).suffix=='.pptx');texts=[shape.text for slide in Presentation(p).slides for shape in slide.shapes if shape.has_text_frame]
    assert any('Claridad DEMO' in text and 'evidencia guardada' in text for text in texts)


def test_saved_pilot_compatibility_uses_the_existing_producer_schema(tmp_path):
    import importlib.util
    from pathlib import Path
    root=Path(__file__).resolve().parents[3]
    spec=importlib.util.spec_from_file_location('pilot_schema_only',root/'validacion/r78-windows11/validar.py')
    producer=importlib.util.module_from_spec(spec);spec.loader.exec_module(producer)
    raw=item(1,'REVISAR',meta={'local_learned_runtime':{'status':'EXECUTED','model_id':'DEMO'},
        'learned_conversation':{'model_id':'DEMO','trace':{'source':'legacy-other-source'}}})
    # Synthetic saved timings exercise the formatter, not neural execution.
    proof=producer.specialist_proof(raw,[{'stage':'specialist_head','calls':1,'ok':True},{'stage':'minilm','calls':1,'ok':True}],'DEMO')
    assert proof['checks']['source_lineage_verified'] is False and proof['checks']['trace_input_matches'] is False
    proof['conclusion']='LEGACY_SOURCE_REPRESENTATION_MISMATCH_IDENTIFIED'
    p=tmp_path/'pilot.json';p.write_text(json.dumps({'rows':[{'audio':'demo.wav','item':raw,'specialist_proof':proof}]}))
    row=H.load([p])['calls'][0]
    assert row['specialist_audit']['accredited'] is False
    assert row['specialist_audit']['state']=='DISCREPANCIA DE REPRESENTACIÓN LEGACY'
