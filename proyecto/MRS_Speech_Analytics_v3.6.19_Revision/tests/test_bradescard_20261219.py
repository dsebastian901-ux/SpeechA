"""Official policy contracts on synthetic text, never acoustic/model accuracy."""
from copy import deepcopy
import hashlib,json
import pytest
from app.models.transcriptions import TranscriptionModel
from app.services import bradescard_policy as P
from app.services.analytics_service import AnalyticsService as A

@pytest.fixture
def policy(tmp_path,monkeypatch):
    path=tmp_path/'history.json'
    revision={'version':'BRADESCARD-2026-12-19-CCC-1','effective_from':'2026-12-19','ccc_activated_on':'2026-12-19',
        'ccc_confirmed_active':True,'ccc_active_statuses':sorted(P.NEW|P.REQUIRED),'confirmed_by':'SYNTHETIC_TEST_ONLY',
        'activation_reference':'CONTRACT_NOT_ACTUAL_CCC_CONFIRMATION','omission_points':None}
    path.write_text(json.dumps({'schema':'mrs-bradescard-policy-history-1','revisions':[revision]}))
    monkeypatch.setattr(P,'history_path',lambda:path)
    monkeypatch.delenv('MRS_CONVERSATIONAL_MODELS',raising=False);monkeypatch.delenv('MRS_R76_PRIVADO',raising=False)
    return path,revision

def t(text):return TranscriptionModel('synthetic.wav','',text,duration_seconds=180)
def meta(status='NEGATIVA DE PAGO'):
    return {'quality_contact_type':'TITULAR','contact_validation':{'confirmed':True},
        'status_validation':{'detected_status':status,'valid':True,'reasons':[]},
        'call_end_validation':{'result':'CIERRE NORMAL'},'negotiation_validation':{}}
def context(reason=None,status='NEGATIVA DE PAGO',day='2026-12-19'):
    c={'fecha':day,'estatus_grabacion':status}
    if reason is not None:c['motivo_no_pago']=reason
    return c

EXAMPLES=['Me bajaron el sueldo.','Me quedé sin trabajo.','Estoy incapacitado.','No me alcanza.',
 'Yo nunca saqué esa tarjeta.','La saqué para mi hermano.','Estoy en trámite con la aseguradora.',
 'Tengo muchas deudas.','No me interesa pagar.','Me robaron lo que compré.','Me están cobrando de más.',
 'Pago si me hacen descuento.','No sé.']

@pytest.mark.parametrize('index',range(13))
def test_all_thirteen_official_labels_question_and_evidence(policy,index):
    r=P.evaluate(t('Gestor: ¿Me podría comentar qué le ha impedido realizar su pago? Titular: '+EXAMPLES[index]),meta(),context(P.LABELS[index]))
    assert r['question_asked']=='SI' and P.LABELS[index] in r['client_reasons']
    assert r['reason_registered']==P.LABELS[index] and r['reason_matches'] is True
    assert r['reason_origin']=='OBTENIDO_MEDIANTE_PREGUNTA' and r['reason_evidence'] and r['omission_points'] is None

@pytest.mark.parametrize('day',['2026-12-18','2025-12-20'])
def test_historical_calls_keep_legacy(policy,day):
    r=P.evaluate(t('Titular: Ya pagué.'),meta(),context(day=day))
    assert r['state']=='BEFORE_POLICY_DATE' and r['policy_version']=='LEGACY_MRS'
    assert r['status_detected']=='NEGATIVA DE PAGO' and not r['review_required']

def test_later_ccc_activation_uses_call_date(policy):
    path,r=policy;r['ccc_activated_on']='2026-12-23';path.write_text(json.dumps({'schema':'mrs-bradescard-policy-history-1','revisions':[r]}))
    old=P.evaluate(t('Titular: Ya pagué.'),meta(),context(day='2026-12-22'))
    new=P.evaluate(t('Titular: Ya pagué.'),meta(),context(day='2026-12-23'))
    assert old['state']=='CCC_NOT_ACTIVE' and old['status_detected']=='NEGATIVA DE PAGO'
    assert new['status_detected']=='ALEGA PAGO'

@pytest.mark.parametrize('status',['CONVENIO','ACLARACION','ALEGA PAGO','CUELGAN','TITULAR CUELGA'])
def test_capture_not_expanded(policy,status):
    assert not P.evaluate(t('Titular: Soy yo.'),meta(status),context(status=status))['capture_required']

@pytest.mark.parametrize('status',sorted(P.REQUIRED))
def test_capture_only_three_statuses(policy,status):
    r=P.evaluate(t('Titular: Soy yo.'),meta(status),context(status=status))
    assert r['capture_required'] and r['reason_registered'] is None and r['review_required']
    assert not r['normative_noncompliance'] # absent column is unavailable, not proven blank CCC

def test_spontaneous_is_not_question(policy):
    r=P.evaluate(t('Titular: Me quedé sin trabajo. Gestor: Puede realizar un pago. Titular: No puedo. Gestor: ¿Qué día podría pagar?'),meta(),context('DESEMPLEO'))
    assert r['reason_origin']=='ESPONTANEO' and r['question_asked']=='NO'
    assert r['normative_noncompliance'] and r['scoring_state']=='SANCTION_POINTS_PENDING_AUTHORIZATION' and r['omission_points'] is None

def test_no_lo_informo_requires_question_and_no_concrete_answer(policy):
    r=P.evaluate(t('Titular: No sé.'),meta(),context('NO LO INFORMÓ'))
    assert not r['client_reasons'] and r['reason_matches'] is None and r['review_required']
    r=P.evaluate(t('Gestor: ¿Qué le ha impedido realizar su pago? Titular: Me despidieron.'),meta(),context('NO LO INFORMÓ'))
    assert r['reason_matches'] is False and r['client_reasons']==['DESEMPLEO']

def observation(tx):
    tx.metadata['call_termination_observation']={'audio_verified':True,'answered':True,
        'source_sha256':hashlib.sha256(tx.text.encode()).hexdigest(),'terminated_by':'INTERLOCUTOR','timestamp_seconds':10}

def test_interruption_before_opportunity_no_omission(policy):
    tx=t('Gestor: Buenos días. Titular: Soy yo, voy a colgar.');observation(tx)
    r=P.evaluate(tx,meta(),context())
    assert r['status_detected']=='TITULAR CUELGA' and r['question_asked']=='NO EVALUABLE' and r['opportunity']=='NO'
    assert not r['inquiry_omission'] and r['omission_points'] is None

@pytest.mark.parametrize('identified,expected',[(True,'TITULAR CUELGA'),(False,'CUELGAN')])
def test_hangup_identity_distinction(policy,identified,expected):
    tx=t('Interlocutor: Bueno. Gestor: Hola.');observation(tx)
    m=meta();m['contact_validation']['confirmed']=identified
    if not identified:m['quality_contact_type']='CONTACTO NO DETERMINADO'
    r=P.evaluate(tx,m,context(status=expected))
    assert r['status_detected']==expected and r['dictamination_matches'] is True

@pytest.mark.parametrize('text,expected',[('Titular: Ya pagué.','ALEGA PAGO'),
 ('Titular: Mi pago no se ha aplicado.','ALEGA PAGO'),('Titular: Tengo una duda sobre el adeudo.','ACLARACION'),
 ('Titular: Ya pagué. Tengo una duda sobre el adeudo.','ALEGA PAGO')])
def test_payment_claim_not_other_clarification(policy,text,expected):
    assert P.evaluate(t(text),meta(),context())['status_detected']==expected

def test_reference_unknown_preserves_arco(policy):
    m=meta('NO CONOCEN A DEUDOR');m.update(quality_contact_type='NO CONOCEN A DEUDOR',contact_validation={'confirmed':False})
    c=context(status='NO CONOCEN A REF');c['datos_excel_original']={'Tipo teléfono':'REFERENCIA'}
    assert P.evaluate(t('Tercero: No lo conozco.'),m,c)['status_detected']=='NO CONOCEN A REF'
    a=A.analyze_transcription(t('Tercero: No lo conozco.'),c)
    assert a.metadata['arco_validation']['applies'] and not a.metadata['shared_classification']['aprobado']

def test_note_reason_not_audio_truth_and_discrepancy(policy):
    c=context();c['datos_excel_original']={'Nota de gestión':'Motivo de no pago: DESEMPLEO'}
    r=P.evaluate(t('Gestor: ¿Qué le ha impedido realizar su pago? Titular: Me bajaron el sueldo.'),meta(),c)
    assert r['reason_registered']=='DESEMPLEO' and r['reason_matches'] is False
    assert r['normative_noncompliance'] and r['review_required']

def test_contradictions_and_agent_only_causes(policy):
    r=P.evaluate(t('Gestor: ¿Está desempleado? Titular: Estoy desempleado. Titular: No estoy desempleado.'),meta(),context('DESEMPLEO'))
    assert any('contradictorias' in x for x in r['review_reasons'])
    assert not P.evaluate(t('Gestor: Usted no tiene dinero y está desempleado.'),meta(),context('DESEMPLEO'))['client_reasons']

def test_timestamps_are_never_invented(policy):
    tx=t('¿Qué le ha impedido realizar su pago? Me despidieron.')
    tx.segments=[{'text':'¿Qué le ha impedido realizar su pago?','start':0,'end':5,'speaker_role':'GESTOR'},
                 {'text':'Me despidieron.','start':5,'end':9,'speaker_role':'TITULAR'}]
    r=P.evaluate(tx,meta(),context('DESEMPLEO'))
    assert r['reason_evidence'][0]['timestamp_available'] and r['reason_evidence'][0]['start_seconds']==5
    r=P.evaluate(t('Gestor: ¿Qué le ha impedido realizar su pago? Titular: Me despidieron.'),meta(),context('DESEMPLEO'))
    assert r['reason_evidence'][0]['start_seconds'] is None

def test_unauthorized_points_rejected(policy):
    path,r=policy;r['omission_points']=15;path.write_text(json.dumps({'schema':'mrs-bradescard-policy-history-1','revisions':[r]}))
    value=P.evaluate(t('Titular: Soy yo.'),meta(),context())
    assert value['state']=='CONFIGURATION_ERROR' and value['review_required'] and value['omission_points'] is None

def test_product_preserves_score_penalties_and_critical_priority(policy):
    tx=t('Gestor: ¿Qué le ha impedido realizar su pago? Titular: Me despidieron.')
    old=A.analyze_transcription(tx,context('DESEMPLEO'),_apply_status_policy=False)
    new=A.analyze_transcription(tx,context('DESEMPLEO'))
    assert new.metadata['bradescard_policy_validation']['state']=='ACTIVE'
    assert new.compliance_score==old.compliance_score and new.metadata['penalties']==old.metadata['penalties']
    new.metadata['privacy_validation']={'confirmed_disclosure':True}
    assert A.shared_quality_decision(new.metadata,new.compliance_score,duration_seconds=180)['clasificacion']=='FALLA_GRAVE'


def test_future_revision_does_not_rewrite_historical_selection(policy):
    path,revision=policy
    first=P.evaluate(t('Titular: Ya pagué.'),meta(),context())
    future=deepcopy(revision);future.update(version='BRADESCARD-FUTURE',effective_from='2027-01-01',ccc_activated_on='2027-01-01')
    path.write_text(json.dumps({'schema':'mrs-bradescard-policy-history-1','revisions':[revision,future]}))
    again=P.evaluate(t('Titular: Ya pagué.'),meta(),context())
    assert first['policy_snapshot']==again['policy_snapshot'] and first['configured_revision_sha256']==again['configured_revision_sha256']
    assert P.evaluate(t('Titular: Ya pagué.'),meta(),context(day='2027-01-01'))['policy_version']=='BRADESCARD-FUTURE'


def test_inactive_ccc_does_not_activate_new_rules(policy):
    path,r=policy;r['ccc_confirmed_active']=False
    path.write_text(json.dumps({'schema':'mrs-bradescard-policy-history-1','revisions':[r]}))
    value=P.evaluate(t('Titular: Ya pagué.'),meta(),context())
    assert value['state']=='CCC_NOT_ACTIVE' and value['policy_version']=='LEGACY_MRS' and not value['review_required']


def test_historical_policy_ignores_invalid_future_points(policy):
    path,r=policy;r['omission_points']=100
    path.write_text(json.dumps({'schema':'mrs-bradescard-policy-history-1','revisions':[r]}))
    assert P.evaluate(t('Titular: Soy yo.'),meta(),context(day='2026-12-18'))['state']=='BEFORE_POLICY_DATE'


def test_paid_history_is_not_automatically_a_current_claim(policy):
    assert P.evaluate(t('Titular: El año pasado ya pagué.'),meta(),context())['status_detected']=='NEGATIVA DE PAGO'
    assert P.evaluate(t('Titular: Voy a pagar mañana.'),meta(),context())['status_detected']=='NEGATIVA DE PAGO'


def test_no_reference_phone_inferred_from_excel_label_alone(policy):
    m=meta('NO CONOCEN A DEUDOR');m.update(quality_contact_type='NO CONOCEN A DEUDOR',contact_validation={'confirmed':False})
    assert P.evaluate(t('Tercero: No lo conozco.'),m,context(status='NO CONOCEN A REF'))['status_detected']=='NO CONOCEN A DEUDOR'


def test_no_cause_inferred_from_a_silent_interruption_after_question(policy):
    r=P.evaluate(t('Gestor: ¿Qué le ha impedido realizar su pago?'),meta(),context('NO LO INFORMÓ'))
    assert not r['client_reasons'] and r['question_asked']=='SI' and r['review_required']


def test_conflicting_excel_and_note_reason_is_visible(policy):
    c=context('DESEMPLEO');c['nota_gestion']='Motivo de no pago: CAMBIO EN INGRESOS'
    r=P.evaluate(t('Titular: Me despidieron.'),meta(),c)
    assert r['reason_registered'] is None and any('contradictorios' in x for x in r['review_reasons'])


def test_blank_required_field_is_detected_without_deduction(policy):
    r=P.evaluate(t('Gestor: ¿Qué le ha impedido realizar su pago? Titular: Me despidieron.'),meta(),context(''))
    assert r['capture_required'] and r['normative_noncompliance'] and r['omission_points'] is None


def test_batch_checkpoint_and_quality_and_manager_supervisor_reports(policy,tmp_path,monkeypatch):
    from app.services.batch_service import BatchService
    from app.services.whisper_service import whisper_service
    from openpyxl import Workbook,load_workbook
    source=tmp_path/'policy.wav';source.write_bytes(b'EXPLICIT_POLICY_ROUTING_FIXTURE_NOT_REAL_AUDIO')
    output=tmp_path/'project/02_Audios/Transcripciones';output.mkdir(parents=True)
    text='Gestor: Habla MRS. Titular: Soy el titular. Gestor: ¿Me podría comentar qué le ha impedido realizar su pago? Titular: Me despidieron y no voy a pagar.'
    payload={'archivo':source.name,'ruta_audio':str(source),'texto':text,'duracion_segundos':180,'segmentos':[]}
    sidecar=output/'policy.json';sidecar.write_text(json.dumps(payload))
    monkeypatch.setattr(whisper_service,'transcribe_audio',lambda **kwargs:pytest.fail('No new ASR in this routing test'))
    wb=Workbook();ws=wb.active;ws.title='Relacion_Audios'
    ws.append(['archivo_original','gestor','supervisor','fecha','estatus_grabacion','nombre_final','motivo_no_pago'])
    ws.append(['policy.wav','TEST_MANAGER','TEST_SUPERVISOR','2026-12-19','NEGATIVA DE PAGO','safe.wav','DESEMPLEO'])
    excel=tmp_path/'relation.xlsx';wb.save(excel)
    batch=BatchService();batch.set_files([source]);batch.set_relation_excel(excel);batch.process_all(str(output))
    item=batch.items[0];assert item['status']=='completado',item.get('message')
    data=item['analytics_metadata']['bradescard_policy_validation']
    assert data['policy_version']=='BRADESCARD-2026-12-19-CCC-1'
    assert data['client_reasons']==['DESEMPLEO'] and data['reason_matches'] is True and data['question_asked']=='SI'
    ck=json.loads(__import__('pathlib').Path(batch.checkpoint_path).read_text())
    assert ck['items'][0]['analytics_metadata']['bradescard_policy_validation']==data
    for report in (batch.last_report_path,batch.last_nonpayment_report_path):
        book=load_workbook(report,read_only=True,data_only=True)
        assert {'CCC_DETALLE','CCC_POR_GESTOR','CCC_POR_SUPERVISOR'}<=set(book.sheetnames)
        rows=list(book['CCC_DETALLE'].values);assert 'TEST_MANAGER' in rows[1] and 'TEST_SUPERVISOR' in rows[1]
        assert 'DESEMPLEO' in str(rows[1]);book.close()
    assert json.loads(sidecar.read_text())==payload
    assert source.read_bytes()==__import__('pathlib').Path(item['classified_audio_path']).read_bytes()


@pytest.mark.parametrize('tamper',[False,True])
def test_existing_source_bound_specialist_roles_are_used_without_changing_model(policy,tamper):
    tx=t('¿Qué le ha impedido realizar su pago? Me despidieron.')
    question='¿Qué le ha impedido realizar su pago?';answer='Me despidieron.'
    events=[]
    for i,(q,role) in enumerate([(question,'GESTOR'),(answer,'TITULAR')]):
        at=tx.text.index(q);events.append({'index':i,'coherent':True,'fields':{'actor':role},
            'evidence':{'start':at,'end':at+len(q),'quote':q}})
    m=meta();m['learned_conversation']={'trace':{'source':hashlib.sha256(tx.text.encode()).hexdigest(),'events':events}}
    if tamper:events[1]['evidence']['quote']='FABRICATED'
    r=P.evaluate(tx,m,context('DESEMPLEO'))
    if tamper:assert r['client_reasons']==[]
    else:
        assert r['client_reasons']==['DESEMPLEO'] and r['question_asked']=='SI'
        assert r['reason_evidence'][0]['role_source']=='EXISTING_SOURCE_BOUND_SPECIALIST_ESTIMATE'


def test_identity_after_observed_ending_cannot_justify_titular_cuelga(policy):
    tx=t('Titular: Soy el titular.')
    tx.segments=[{'text':tx.text,'start':20,'end':25,'speaker_role':'TITULAR'}];observation(tx)
    value=P.evaluate(tx,meta(),context(status='TITULAR CUELGA'))
    assert value['status_detected']!='TITULAR CUELGA' and value['review_required']


def test_final_third_party_does_not_inherit_previous_holder_identity(policy):
    tx=t('Titular: Soy yo. Gestor: Páseme a su hermano. Tercero: Voy a colgar.');observation(tx)
    value=P.evaluate(tx,meta(),context(status='TITULAR CUELGA'))
    assert value['status_detected']!='TITULAR CUELGA' and value['review_required']


@pytest.mark.parametrize('flag',['prior_payment_with_current_decline','prior_payment_with_current_condition'])
def test_current_management_not_replaced_by_previous_payment_claim(policy,flag):
    m=meta();m['negotiation_validation'][flag]=True
    value=P.evaluate(t('Titular: Ya pagué. Pero no quiero hacer otro pago.'),m,context())
    assert value['status_detected']=='NEGATIVA DE PAGO'


def test_two_adjacent_agent_sentences_before_interruption_do_not_prove_opportunity(policy):
    tx=t('Titular: Soy yo. Gestor: Su adeudo requiere un pago. Gestor: Su pago está atrasado. Titular: Tengo que colgar.')
    observation(tx)
    value=P.evaluate(tx,meta(),context(status='TITULAR CUELGA'))
    assert value['opportunity']=='NO' and value['question_asked']=='NO EVALUABLE'
    assert not value['inquiry_omission'] and value['omission_points'] is None

@pytest.mark.parametrize('status',['CONVENIO','ACLARACION','ALEGA PAGO'])
def test_new_instruction_no_inquiry_obligation_outside_three_statuses(policy,status):
    tx=t('Gestor: Puede realizar un pago. Titular: Lo entiendo. Gestor: ¿Qué día podría pagar?')
    r=P.evaluate(tx,meta(status),context(status=status))
    assert r['opportunity']=='SI' and not r['capture_required'] and not r['inquiry_required']
    assert not r['inquiry_omission'] and r['omission_points'] is None
