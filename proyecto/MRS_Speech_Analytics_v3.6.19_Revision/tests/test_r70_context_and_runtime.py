"""Rule-scoped evidence and portable startup regressions, no customer data."""
from copy import deepcopy
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest
from app.services import context_audio_recovery as C
from app.services.context_fact_consensus import consensus, VALIDATOR_REVISION
from app.services.context_evidence_policy import confirmed_fact
from app.services.local_io import decode_text, read_text, extended_windows_path
from test_r66_listening_and_deadlines import collect, analysis, PLAN, REL


def test_absent_reference_does_not_make_a_receipt_fragment_a_bad_reference():
    reads=[{'text':'Gestor: Envíe el comprobante por WhatsApp.','start':10,'end':25}]*2
    rules={r['rule']:r for r in consensus('financial',reads,REL)['rules']}
    assert rules['RECEIPT_REQUEST']['state']=='CONFIRMADO'
    assert rules['REFERENCE']['state']=='NO_APLICA'


def test_an_unknown_fragment_is_not_declared_irrelevant():
    reads=[{'text':'No se entiende lo que está diciendo.'}]*2
    assert all(r['state']=='EVIDENCIA_INSUFICIENTE'for r in consensus('financial',reads,REL)['rules'])


def test_distinct_offenses_and_speakers_are_accumulated_without_erasing_actor():
    text='Gestor: Pinche. Titular: Mierda.'
    rule=next(r for r in consensus('safety',[{'text':text}]*2,REL)['rules']if r['rule']=='OFFENSE')
    assert rule['state']=='CONFIRMADO'
    assert {e['speaker_role']for e in rule['matching_evidence']}=={'GESTOR','TITULAR'}


def test_an_independent_risk_keeps_final_review_without_erasing_a_valid_plan(tmp_path):
    path,data,record,_=collect(tmp_path,[PLAN]*3)
    # A separate window is a real unresolved offense; this is decoder-boundary
    # test data, not a claim to have listened to a customer recording.
    text='Se oyó pinche y no se atribuye la voz.'
    record['groups'].append({'purpose':'safety','primary_text':'','attempts':[
        {'text':text,'segments':[],'start':80,'end':90,'beam_size':5},
        {'text':text,'segments':[],'start':78,'end':92,'beam_size':10}]})
    record['record_sha256']=C.record_digest(record)
    a=analysis(data['texto'],path=path,record=record,segments=data['segmentos'])
    assert a.metadata['negotiation_validation']['reviewed_payment_plan']
    assert not a.metadata['shared_classification']['aprobado']
    assert a.metadata['context_audio_validation']['risks']


def test_intact_saved_text_can_be_diagnosed_but_not_used_without_audio(tmp_path):
    path,data,record,_=collect(tmp_path,[PLAN]*3)
    before=deepcopy(record);path.unlink()
    result=C.validate(record,data,REL,path)
    assert not result['valid']and result['invalid_reason_codes']==['AUDIO_LOCAL_NO_DISPONIBLE']
    assert any(r['state']=='CONFIRMADO'for g in result['diagnostic_fact_validations']for r in g['rules'])
    assert confirmed_fact(result,'PAYMENT_PLAN')is None
    assert record==before


def test_modified_saved_evidence_does_not_even_gain_diagnostic_authority(tmp_path):
    path,data,record,_=collect(tmp_path,[PLAN]*3)
    path.unlink();record['groups'][0]['attempts'][0]['text']='falso'
    result=C.validate(record,data,REL,path)
    assert not result.get('diagnostic_fact_validations')and not result['valid']


@pytest.mark.parametrize('raw', ['acción, € y “pago”'.encode('cp1252'), '\ufeffacción, € y “pago”'.encode('utf-8')])
def test_utf8_bom_and_cp1252_preserve_characters(raw):
    assert decode_text(raw)=='acción, € y “pago”'


def test_extended_windows_paths_preserve_unc_and_already_prefixed_names():
    assert extended_windows_path(r'\\servidor\carpeta\archivo.json')==r'\\?\UNC\servidor\carpeta\archivo.json'
    assert extended_windows_path(r'C:\carpeta\archivo.json')==r'\\?\C:\carpeta\archivo.json'
    assert extended_windows_path(r'\\?\C:\carpeta\archivo.json')==r'\\?\C:\carpeta\archivo.json'


def test_tcl_stale_environment_uses_matching_local_interpreter_libraries(tmp_path,monkeypatch):
    from mrs_runtime import prepare_tk_environment
    monkeypatch.setitem(sys.modules,'_tkinter',SimpleNamespace(TCL_VERSION='8.6',TK_VERSION='8.6'))
    for folder,name in [('tcl8.6','init.tcl'),('tk8.6','tk.tcl')]:
        path=tmp_path/'tcl'/folder;path.mkdir(parents=True);(path/name).touch()
    env={'TCL_LIBRARY':str(tmp_path/'vanished-venv')}
    prepare_tk_environment(env,tmp_path)
    assert env['TCL_LIBRARY']==str(tmp_path/'tcl/tcl8.6')
    assert env['TK_LIBRARY']==str(tmp_path/'tcl/tk8.6')


def test_broken_tcl_is_reported_as_missing_not_ready():
    from tools.check_startup_environment import missing_components
    def broken():raise RuntimeError('Tcl library missing')
    def importer(name):return SimpleNamespace(Tcl=broken)if name=='tkinter'else None
    assert missing_components(importer)[0][0]=='Tkinter incluido con Python'


def test_repeated_date_reminders_do_not_replace_a_confirmed_promise():
    text=('Habla MRS. Soy yo. Confirma su pago de 900 pesos mañana. Sí. '
          'Mañana que realice su pago, envíe el comprobante. '
          'Sí, voy a cubrir la cantidad.')
    a=analysis(text)
    assert a.metadata['negotiation_validation']['promise_date']=='2026-11-21'
    assert a.metadata['status_validation']['detected_status']=='CONVENIO'


def test_accepted_total_settlement_retains_restricted_mora_policy():
    text=('Habla MRS. Soy yo. Quiero cancelar mi tarjeta. ¿Va a saldar el total? Sí, voy a saldar el total. '
          'Confirma su pago de 2000 pesos mañana. Sí. '
          'Puede pagar en Chedraui y Farmacias del Ahorro. Envíe su comprobante por WhatsApp.')
    a=analysis(text)
    assert a.metadata['shared_classification']['clasificacion']=='FALLA_GRAVE'
    assert any(p['id']=='PEN004'for p in a.metadata['penalties'])


def test_total_question_without_customer_cancellation_is_not_a_new_prohibited_offer():
    from app.services.payment_lifecycle import accepted_total_settlement
    assert not accepted_total_settlement('¿Va a saldar el total? Sí, voy a saldar el total.')


@pytest.mark.parametrize('text', [
    'No quiero cancelar mi tarjeta. ¿Va a saldar el total? Sí, voy a saldar el total.',
    'Quiero cancelar mi tarjeta. Ya no quiero cancelar mi tarjeta. ¿Va a saldar el total? Sí, voy a saldar el total.',
    'Quiero cancelar mi tarjeta. Le voy a pasar al departamento de convenios. ¿Va a saldar el total? Sí, voy a saldar el total.',
    '¿Va a saldar el total? Sí, voy a saldar el total. Quiero cancelar mi tarjeta.',
])
def test_cancellation_intent_is_current_and_scoped_to_the_same_negotiation(text):
    from app.services.payment_lifecycle import accepted_total_settlement
    assert not accepted_total_settlement(text)


def split_record(tmp_path,route=False,decline=False):
    parts=['Habla MRS. Soy yo.','¿Me indica el monto de su pago?',
        'No se entiende.','¿Me confirma la fecha de su pago?','No se entiende.',
        'Puede pagar en Chedraui y Farmacias del Ahorro. Envíe su comprobante por WhatsApp.']
    if decline:parts[2]='No.'
    if route:parts.append('Creo que lo voy a realizar por transferencia.')
    segments=[{'texto':v,'inicio':a,'fin':b}for v,a,b in zip(parts,[0,10,15,30,34,45,65],[8,14,18,33,38,60,70])]
    data={'archivo':'sample.wav','ruta_audio':str(tmp_path/'sample.wav'),'texto':' '.join(parts),
        'duracion_segundos':120,'segmentos':segments,'modelo':'small'}
    path,data,record,_=collect(tmp_path,[PLAN]*3,data=data)
    record['groups']=[{'purpose':'financial','primary_text':'No se entiende.','attempts':[
        {'text':value,'segments':[],'start':start,'end':end,'beam_size':beam}
        for start,end,beam in [(lo,hi,5),(lo-1,hi+1,10)]]}
        for value,lo,hi in [('900 pesos',15,21),('Mañana.',34,40)]]
    record['record_sha256']=C.record_digest(record)
    return path,data,record


@pytest.mark.parametrize('route',[False,True])
def test_distinct_windows_can_confirm_different_fields_of_one_exchange(tmp_path,route):
    path,data,record=split_record(tmp_path,route)
    original=deepcopy(record)
    a=analysis(data['texto'],path=path,record=record,segments=data['segmentos'])
    n=a.metadata['negotiation_validation']
    assert n['reviewed_payment_plan']['amount']==900
    assert n['promise_date']=='2026-11-21'
    if not route:
        assert a.metadata['shared_classification']['aprobado']
    else:
        assert not a.metadata['shared_classification']['aprobado']  # transfer destination is still unverified
    assert record==original


def test_one_uncorroborated_field_never_completes_the_plan(tmp_path):
    path,data,record=split_record(tmp_path)
    record['groups'][1]['attempts'][1]['text']='No se entiende.'
    record['record_sha256']=C.record_digest(record)
    a=analysis(data['texto'],path=path,record=record,segments=data['segmentos'])
    assert not a.metadata['negotiation_validation']['reviewed_payment_plan']
    assert not a.metadata['shared_classification']['aprobado']


def test_final_compliance_follows_decision_without_changing_rubric():
    from app.services.quality_decision import compliance_status_for
    assert compliance_status_for({'clasificacion':'FALLA_MINIMA','aprobado':False})=='no_cumple'
    assert compliance_status_for({'clasificacion':'FALLA_GRAVE','aprobado':False})=='no_cumple'
    assert compliance_status_for({'clasificacion':'SIN_RELACION_EXCEL','aprobado':False})=='pendiente'


def test_planner_covers_both_questions_and_answers_of_split_fields(tmp_path):
    from app.services.medium_review_plan import plan_for_item
    _,data,_=split_record(tmp_path)
    plans=plan_for_item({'result':data,'classification':{'clasificacion':'REVISAR',
        'decision_findings':[{'code':'CONVENIO_OUTCOME_CONFLICT','severity':'REVIEW'}]}})
    assert any(p['start']<=10 and p['end']>=18 for p in plans)
    assert any(p['start']<=30 and p['end']>=38 for p in plans)


def test_field_answers_do_not_vote_away_an_original_explicit_no(tmp_path):
    path,data,record=split_record(tmp_path,decline=True)
    a=analysis(data['texto'],path=path,record=record,segments=data['segmentos'])
    assert not a.metadata['negotiation_validation']['reviewed_payment_plan']
    assert not a.metadata['shared_classification']['aprobado']
