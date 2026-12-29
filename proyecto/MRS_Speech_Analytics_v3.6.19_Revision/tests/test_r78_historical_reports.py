"""Synthetic saved evaluations exercise reporting, never real model accuracy."""
import json
from threading import Event
from pathlib import Path
import pytest
from openpyxl import load_workbook
from app.services.historical_report_service import HistoricalReportService as H,metrics,CheckpointStream
from app.services.historical_report_exports import generate


def call(status='APROBADO',score=90,name='20261220120000_1.wav',**relation):
    return {'relation':{'archivo_original':name,'gestor':'Gestor de prueba','supervisor':'Lucía','fecha':'2026-12-20','mora':'2 PV',**relation},
        'result':{'texto':'Texto sintético de prueba, no audio real.'},'classification':{'clasificacion':status,'motivo':'Prueba'},
        'compliance_score':score,'status':'completed'}


def checkpoint(tmp_path,name,items,day='2026-12-21T12:00:00Z',version='r77'):
    # Complete fixture clocks are per evaluation, not inferred from checkpoint save time.
    for item in items:
        if day is not None:item.setdefault('analytics',{})['analysis_date']=day
    p=tmp_path/name;p.write_text(json.dumps({'items':items,'updated_at':day,'version':version},ensure_ascii=False),encoding='utf-8');return p


def test_unique_calls_preserve_history_and_exclude_review(tmp_path):
    a=checkpoint(tmp_path,'batch_checkpoint.json',[call(),call('REVISAR',100,name='20261220120001_2.wav')])
    b=checkpoint(tmp_path,'checkpoint_reanalizado.json',[call('APROBADO_ETIQUETA_CORREGIDA',80)],'2026-12-22T12:00:00Z','r78')
    d=H.load([a,b,a]);assert len(d['calls'])==2 and len(d['evaluations'])==3 and len(d['sources'])==2
    assert len(d['history'])==1 and not d['history'][0]['verified_improvement']
    assert metrics(d['calls'])['quality_average']==80 and metrics(d['calls'])['review']==1
    assert metrics(d['calls'])['corrected_labels']==1
    assert all(not r['training_eligible'] and r['inspection_history']=='UNKNOWN_NOT_INDEPENDENT' for r in d['evaluations'])


def test_ambiguous_dates_are_not_conclusive_or_improvements(tmp_path):
    a=checkpoint(tmp_path,'a.json',[call()],None)
    b=checkpoint(tmp_path,'b.json',[call('NO_APROBADO',40)],None)
    d=H.load([a,b]);assert metrics(d['calls'])['quality_average'] is None
    assert d['calls'][0]['ambiguous_history'] and not d['history'][0]['chronology_verified']


def test_generic_filename_is_not_identity_and_unknown_date_not_processing_date(tmp_path):
    a=checkpoint(tmp_path,'a.json',[call(name='audio.wav',fecha='')])
    b=checkpoint(tmp_path,'b.json',[call(name='audio.wav',fecha='',gestor='Otra persona')])
    d=H.load([a,b]);assert len(d['calls'])==2 and all(r['date'] is None for r in d['calls'])


def test_filters_and_configurable_groups(tmp_path):
    p=checkpoint(tmp_path,'a.json',[call(),call(name='20261220120001_2.wav',supervisor='Daniela'),call(name='20261220120002_3.wav',supervisor='Isabel')])
    d=H.load([p]);assert len(H.groups(d['calls'])['Lucía y Daniela'])==2
    assert len(H.select(d,supervisor='Isabel',mora='2 PV',date_from='20/12/2026'))==1
    with pytest.raises(ValueError):H.select(d,date_from='invalid')
    with pytest.raises(ValueError):H.groups(d['calls'],{'A':['Lucía'],'B':['Lucía']})


def test_stream_large_multichunk_item_and_duplicate_keys_rejected(tmp_path):
    c=call();c['result']['texto']='Descripción. '*30000
    p=checkpoint(tmp_path,'large.json',[c]);assert H.load([p])['calls'][0]['context'].startswith('Descripción.')
    p.write_text('{"items":[],"items":[]}')
    with pytest.raises(ValueError):H.load([p])
    p.write_text('{"items":[{"relation":{"a":1,"a":2}}]}')
    with pytest.raises(ValueError):H.load([p])
    p.write_text('{"items":[]} garbage')
    with pytest.raises(ValueError):H.load([p])


def test_cancel_no_partial_dataset(tmp_path):
    p=checkpoint(tmp_path,'a.json',[call()]);e=Event();e.set()
    with pytest.raises(InterruptedError):H.load([p],cancel=e)


def test_critical_approval_conflict_visible_not_regraded(tmp_path):
    c=call();c['analytics_metadata']={'critical_failures':[{'id':'PEN003','invalidates':True,'reason':'Synthetic protected information'}]}
    d=H.load([checkpoint(tmp_path,'a.json',[c])]);m=metrics(d['calls'])
    assert m['approved_with_critical_conflict']==1 and m['approved']==0
    assert d['calls'][0]['classification']=='APROBADO' and m['severe']==1


def test_all_exports_readable_and_no_training_truth_fabricated(tmp_path):
    from pptx import Presentation
    from docx import Document
    d=H.load([checkpoint(tmp_path,'a.json',[call(gestor='=FORMULA')])])
    out=generate(d,tmp_path/'exports');paths=[Path(p) for p in out['files']]
    wb=load_workbook(next(p for p in paths if p.suffix=='.xlsx'))
    assert wb['Llamadas únicas'].max_row==2 and wb['Todas las evaluaciones'].max_row==2
    assert wb['Llamadas únicas']['D2'].data_type=='s'
    prs=Presentation(next(p for p in paths if p.suffix=='.pptx'));assert len(prs.slides)==4
    assert any('Aciertos y prioridades' in sh.text for slide in prs.slides for sh in slide.shapes if sh.has_text_frame)
    assert not any('Whisper' in sh.text for s in prs.slides for sh in s.shapes if sh.has_text_frame)
    doc=Document(next(p for p in paths if p.suffix=='.docx'));assert any('Reporte individual' in p.text for p in doc.paragraphs)
    pdf=next(p for p in paths if p.suffix=='.pdf');assert pdf.read_bytes().startswith(b'%PDF')
    candidates=next(p for p in paths if p.suffix=='.jsonl');assert json.loads(candidates.read_text())['ground_truth'] is None
    manifest=json.loads(next(p for p in paths if p.name=='MANIFIESTO.json').read_text());assert manifest['metrics']['calls']==1
    assert manifest['scope']=='SAVED_EVALUATIONS_NOT_ACOUSTIC_VALIDATION'


def test_saved_official_policy_is_exported_without_reinterpreting_text(tmp_path,monkeypatch):
    import app.services.consolidated_report_service as C
    monkeypatch.setattr(C,'detect_nonpayment',lambda *a:(_ for _ in ()).throw(AssertionError('Historical view must not reanalyze text')))
    c=call();c['analytics_metadata']={'bradescard_policy_validation':{
        'policy_version':'SYNTHETIC_POLICY','status_detected':'NEGATIVA DE PAGO','status_registered':'CONVENIO',
        'client_reasons':['DESEMPLEO'],'reason_evidence':[{'quote':'Me quedé sin trabajo.','start':10}],
        'question_asked':'SI','reason_registered':'DESEMPLEO'}}
    d=H.load([checkpoint(tmp_path,'a.json',[c])]);r=d['calls'][0]
    assert r['motive']=='DESEMPLEO' and r['motive_basis']=='EVALUACION_CCC_GUARDADA'
    assert r['detected_status']=='NEGATIVA DE PAGO' and r['ccc_policy']['policy_version']=='SYNTHETIC_POLICY'
    out=generate(d,tmp_path/'exports',formats=('xlsx',))
    book=load_workbook(next(Path(p) for p in out['files'] if p.endswith('.xlsx')))
    assert book['CCC oficial']['D2'].value=='SYNTHETIC_POLICY'


def test_saved_pending_processing_and_review_flag_are_not_conclusive(tmp_path):
    one=call();one['status']='pendiente'
    two=call(name='20261220120002_2.wav');two['classification']['review_required']=True
    d=H.load([checkpoint(tmp_path,'a.json',[one,two])])
    assert metrics(d['calls'])['quality_average'] is None


@pytest.mark.parametrize('status',['APROBADO','APROBADO_CON_EXCEPCION','APROBADO_SIN_ETIQUETAR'])
def test_any_saved_approval_with_critical_failure_is_a_conflict_not_conclusive(tmp_path,status):
    c=call(status=status);c['analytics_metadata']={'critical_failures':[{'id':'PEN003','invalidates':True}]}
    d=H.load([checkpoint(tmp_path,'a.json',[c])]);m=metrics(d['calls'])
    assert m['approved_with_critical_conflict']==1 and m['quality_average'] is None
    assert d['calls'][0]['classification']==status


def test_snapshot_trend_counts_unique_calls_per_source(tmp_path):
    from app.services.historical_report_service import historical_metrics
    a=checkpoint(tmp_path,'a.json',[call(),call()],version='r77')
    b=checkpoint(tmp_path,'b.json',[call('REVISAR',100)],'2026-12-22T12:00:00Z','r78')
    d=H.load([a,b]);ts=historical_metrics(d,{r['call_key'] for r in d['calls']})
    assert [t['metrics']['calls'] for t in ts]==[1,1]
    assert ts[0]['metrics']['quality_average']==90 and ts[1]['metrics']['quality_average'] is None


def test_management_priorities_and_word_preserve_reported_normative_evidence(tmp_path):
    from docx import Document
    c=call('FALLA_GRAVE',90)
    c['analytics_metadata']={'critical_failures':[{'id':'PEN003','invalidates':True,'category':'Privacidad','reason':'Falla reportada sintética'}],
        'privacy_validation':{'evidence':[{'text':'EVIDENCIA SINTÉTICA GUARDADA','start':12,'end':15}]}}
    d=H.load([checkpoint(tmp_path,'a.json',[c])]);out=generate(d,tmp_path/'out',formats=('xlsx','docx'))
    paths=[Path(p) for p in out['files']];book=load_workbook(next(p for p in paths if p.suffix=='.xlsx'))
    assert book['Errores recurrentes'].max_row==2 and book['Prioridades'].max_row==2
    doc=Document(next(p for p in paths if p.suffix=='.docx'));text='\n'.join(p.text for p in doc.paragraphs)
    assert 'EVIDENCIA SINTÉTICA GUARDADA' in text and '12–15' in text
    assert 'Incrementos de puntaje automáticos' in text and 'descensos' in text


def test_export_without_pptx_generates_xlsx_and_reports_unavailable(tmp_path,monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules,'pptx',None)
    d=H.load([checkpoint(tmp_path,'a.json',[call()])])
    out=generate(d,tmp_path/'exports',formats=('xlsx','pptx','docx'))
    paths=[Path(p) for p in out['files']]
    assert any(p.suffix=='.xlsx' for p in paths)
    assert any(p.suffix=='.docx' for p in paths)
    assert not any(p.suffix=='.pptx' for p in paths)
    assert out['unavailable_formats'][0]['format']=='pptx'
    assert 'PowerPoint no disponible' in out['unavailable_formats'][0]['message']
    manifest=json.loads(next(p for p in paths if p.name=='MANIFIESTO.json').read_text())
    assert manifest['unavailable_formats'][0]['package']=='python-pptx'
