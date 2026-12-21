"""Contract fixtures; never model accuracy evidence."""
from copy import deepcopy
from hashlib import sha256
from types import SimpleNamespace
import pytest
from app.services.learned_quality import integrate
from app.services.analytics_service import AnalyticsService


def case(intent='TENTATIVO'):
    text='¿Paga $500 mañana? Sí, acepto.'
    events=[]
    for i,(lo,hi,actor,action) in enumerate([(0,17,'GESTOR','OFERTA'),(18,len(text),'TITULAR','COMPROMISO')]):
        events.append({'index':i,'evidence':{'start':lo,'end':hi,'quote':text[lo:hi]},
            'fields':{'actor':actor,'accion':action},'coherent':True})
    events[1].update(payment_response='ACCEPTANCE',response_to=0)
    trace={'source':sha256(text.encode()).hexdigest(),'model':'fixture-not-inference',
           'events':events,'privacy':{'possible_disclosures':[]}}
    resolution={'evidence':[0,1],'conflict':False,'firm_blockers':[]}
    meta={'shared_classification':{'clasificacion':'REVISAR','score':90},
          'quality_contact_type':'TITULAR',
          'status_validation':{'valid':False,'evidence_method':'SIN_EVIDENCIA','reasons':['sin estatus']},
          'negotiation_validation':{'valid':True,'review_required':False}}
    t=SimpleNamespace(text=text,segments=[{'text':text,'start':0.,'end':4.}],duration_seconds=120)
    plan={'state':'ACEPTADO','actor':'TITULAR','history':[0,1],'conditions':[],
          'amounts':[{'event':0,'start':6,'end':10,'quote':text[6:10]}],
          'dates':[{'event':0,'start':11,'end':17,'quote':text[11:17]}]}
    return dict(metadata=meta,score=90,transcription=t,trace=trace,resolution=resolution,
              plan=plan,status='CONVENIO' if intent=='FIRME' else 'NO DEFINE FECHA DE PAGO',
              role='TITULAR',intent=intent,policy={'state':'EVALUATED_BY_EXISTING_MRS_POLICY'})


def test_grounded_status_resolves_only_missing_outcome():
    a=case();original=deepcopy(a['metadata']);m,d,audit=integrate(**a)
    assert audit['propagated'] and audit['quality_changed']
    assert d['clasificacion'].startswith('APROBADO')
    assert m['status_validation']['matches'] is None and d['score']==90
    assert a['metadata']==original and audit['evidence'][0]['timestamps_available']


@pytest.mark.parametrize('field,blocker',[
    ('arco_validation',{'applies':True,'valid':False}),
    ('privacy_validation',{'review_required':True}),
    ('call_end_validation',{'review_required':True}),
    ('financial_review_validation',{'review_required':True}),
    ('wait_validation',{'review_required':True}),
    ('contact_conflict_validation',{'review_required':True}),
    ('card_validation',{'result':'REVISAR - Excel crítico ausente'}),
])
def test_independent_blockers_stay(field,blocker):
    a=case();a['metadata'][field]=blocker;m,d,audit=integrate(**a)
    assert not d['aprobado'] and m[field]==blocker and audit['review_reasons']


@pytest.mark.parametrize('n',[
    {'valid':False,'review_required':True,'reasons':['fecha no validada']},
    {'valid':False,'hard_invalid':True,'reasons':['RN004']},
    {'valid':False,'date_year_rollover_review':True},
])
def test_unknown_negotiation_errors_not_reset(n):
    a=case();a['metadata']['negotiation_validation']=n
    a['policy']['negotiation_input']={'valid':True,'review_required':False,'reasons':[]}
    m,d,_=integrate(**a)
    assert m['negotiation_validation']['valid'] is False and not d['aprobado']
    assert set(n.get('reasons',[]))<=set(m['negotiation_validation'].get('reasons',[]))


@pytest.mark.parametrize('change',['sha','quote','index','disputed','incoherent','slot'])
def test_unbound_evidence_cannot_promote(change):
    a=case('FIRME')
    if change=='sha':a['trace']['source']='wrong'
    elif change=='quote':a['trace']['events'][0]['evidence']['quote']='otra llamada'
    elif change=='index':a['resolution']['evidence']=[True]
    elif change=='disputed':a['trace']['events'][0]['disputed']=True
    elif change=='incoherent':a['trace']['events'][0]['coherent']=False
    else:a['plan']['dates'][0]['quote']='viernes'
    m,d,audit=integrate(**a)
    assert not audit['propagated'] and not d['aprobado']
    assert m['status_validation']==a['metadata']['status_validation']


@pytest.mark.parametrize('change',['condition','tentative','unbound_acceptance','third_party','missing_date'])
def test_no_manufactured_firm_commitment(change):
    a=case('FIRME')
    if change=='condition':a['plan']['conditions']=[1]
    elif change=='tentative':a['plan']['state']='PROPUESTO'
    elif change=='unbound_acceptance':a['trace']['events'][1]['response_to']=99
    elif change=='third_party':a['role']='FAMILIAR'
    else:a['plan']['dates']=[]
    _,d,audit=integrate(**a)
    assert not audit['propagated'] and not d['aprobado']


def test_learned_privacy_precedes_gate_without_confirming_pen003():
    a=case();a['trace']['privacy']['possible_disclosures']=[{'event':0,'state':'POSIBLE_DIVULGACION_DEL_GESTOR'}]
    m,d,audit=integrate(**a)
    assert d['clasificacion']=='REVISAR' and not m['privacy_validation'].get('confirmed_disclosure')
    assert 'UNCERTAIN_DISCLOSURE' in audit['blocking_codes'] and audit['privacy_alerts_propagated']==1


def test_firm_without_excel_policy_stays_pending():
    a=case('FIRME');a['policy']={'state':'MRS_SOURCE_POLICY_UNAVAILABLE'}
    _,d,audit=integrate(**a)
    assert audit['propagated'] and not d['aprobado']
    assert 'FINANCIAL_CONFIRMATION' in audit['blocking_codes']


@pytest.mark.parametrize('after',['2026-12-05','2026-12-20'])
def test_accepted_date_outside_authorization_is_grave(after):
    a=case('FIRME');a['policy']['negotiation_input']={
        'financial_validation_applicable':True,'commitment_confirmed':True,
        'commitment_evidence':{'accepted':True},'amount_confirmed':True,
        'payment_date_confirmed':True,'promise_date':after,'due_date':'2026-12-10',
        'mora_payment_policy':{'window_end':'2026-12-03'}}
    _,d,_=integrate(**a)
    assert d['clasificacion']=='FALLA_GRAVE'
    assert any(f['code']=='CRITICAL_AGREED_DATE_OUTSIDE_POLICY' for f in d['decision_findings'])


def test_penalty_and_score_consistent():
    a=case();a['metadata']['penalties']=[{'id':'PEN_SIN_INTENTO_NEGOCIACION','points':20},{'id':'PEN003','invalidates':True}]
    m,d,_=integrate(**a)
    assert m['penalties']==a['metadata']['penalties']
    assert d['score']==90 and d['clasificacion']=='FALLA_GRAVE'


@pytest.mark.parametrize('duration',[float('nan'),float('inf'),-5])
def test_invalid_real_duration_not_hidden(duration):
    a=case();a['transcription'].duration_seconds=duration
    _,d,audit=integrate(**a)
    assert 'INVALID_DURATION' in audit['blocking_codes'] and not d['aprobado']


def test_product_and_evaluation_share_adapter():
    a=case();analysis=SimpleNamespace(metadata=deepcopy(a['metadata']),compliance_score=90)
    expected=integrate(**a)[1]
    AnalyticsService.integrate_learned_analysis(analysis,a['transcription'],a['trace'],
        a['resolution'],a['plan'],a['status'],a['role'],a['intent'],a['policy'])
    assert analysis.metadata['shared_classification']==expected
    assert analysis.compliance_status==analysis.metadata['compliance_status_after_decision']


def test_observations_enter_actual_product_analysis_without_model_loader():
    from app.models.transcriptions import TranscriptionModel
    a=case()
    t=TranscriptionModel('contract.wav','',a['transcription'].text,
                         duration_seconds=120,segments=a['transcription'].segments)
    bundle={k:a[k] for k in ('trace','resolution','plan','status','role','intent','policy')}
    analysis=AnalyticsService.analyze_transcription(t,{},learned_observations=bundle)
    assert analysis.metadata['learned_integration']['propagated']
    assert analysis.metadata['final_result']==analysis.metadata['shared_classification']['clasificacion']
    assert analysis.metadata['status_validation']['detected_status']==a['status']
    assert analysis.compliance_status==analysis.metadata['compliance_status_after_decision']


def test_new_unknown_third_party_cannot_reuse_holder_arco_exemption():
    a=case();a.update(role='TERCERO',intent='DESCONOCE',status='NO CONOCEN A DEUDOR')
    a['metadata']['arco_validation']={'applies':False,'valid':True}
    m,d,audit=integrate(**a)
    assert m['arco_validation']['applies'] and not m['arco_validation']['valid']
    assert not d['aprobado'] and 'ARCO_INCOMPLETE' in audit['blocking_codes']


def test_status_update_keeps_message_workflow_guard():
    a=case();a.update(role='FAMILIAR',intent='RECADO',status='MENSAJE CON FAMILIAR')
    a['metadata'].update(quality_contact_type='TERCERO / FAMILIAR',
        status_validation={'evidence_method':'TERCERO_SIN_RECADO_CONFIRMADO','valid':False})
    m,d,audit=integrate(**a)
    assert m['status_validation']['evidence_method']=='TERCERO_SIN_RECADO_CONFIRMADO'
    assert not d['aprobado'] and 'MESSAGE_RECEIPT_NOT_CONFIRMED' in audit['blocking_codes']


@pytest.mark.parametrize('field,confirmation',[
    ('financial_review_validation',{'human_verified':True,'installments_applied':True}),
    ('amount_recovery_validation',{'human_verified':True}),
    ('family_contact_validation',{'valid':True,'user_confirmed':True}),
    ('recado_acceptance_validation',{'present':True,'valid':True}),
])
def test_current_validated_human_evidence_cannot_be_replaced_by_model(field,confirmation):
    a=case();a['metadata'][field]=confirmation
    a['metadata']['status_validation']={'detected_status':'CONVENIO','valid':True,
                                       'evidence_method':'CURRENT_SOURCE_CONFIRMATION'}
    m,d,audit=integrate(**a)
    assert not audit['propagated']
    assert audit['not_propagated_reason']=='CURRENT_VALIDATED_HUMAN_EVIDENCE'
    assert m['status_validation']==a['metadata']['status_validation']
    assert m[field]==confirmation


def test_unverified_human_marker_cannot_prevent_source_bound_interpretation():
    a=case();a['metadata']['financial_review_validation']={'human_verified':False}
    a['metadata']['family_contact_validation']={'valid':False,'user_confirmed':True}
    _,_,audit=integrate(**a)
    assert audit['propagated']


def test_source_bound_contradiction_reaches_gate_without_positive_promotion():
    a=case();a['metadata']['status_validation']={'valid':True,'detected_status':'NO DEFINE FECHA DE PAGO'}
    a['resolution']['conflict']=True
    a['trace']['memory']={'contradictions':[[0,1]]}
    m,d,audit=integrate(**a)
    assert not audit['propagated'] and not d['aprobado']
    assert audit['source_bound_conflicts_propagated']==2
    assert 'FINANCIAL_CONFIRMATION' in audit['blocking_codes']
    assert m['financial_review_validation']['review_required']
    assert not m.get('critical_failures')


def test_unbound_contradiction_is_not_recorded_as_source_evidence():
    a=case();a['resolution']['conflict']=True
    a['trace']['memory']={'contradictions':[[0,999]]}
    _,_,audit=integrate(**a)
    assert audit['source_bound_conflicts_propagated']==0
