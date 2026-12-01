"""Distributed financial terms; anonymized fragments, no customer fixtures."""
from datetime import date
import pytest
from app.services.accepted_schedule_evidence import accepted_two_part_schedule
from app.services.negotiation_resolution import resolve_negotiation
from app.services.analytics_service import AnalyticsService as A
from app.models.transcriptions import TranscriptionModel

OFFER='Se los puedo dividir en tres pagos semanales, le quedaría por 300 por semana. '
CALENDAR=('El primer pago tendría que quedar el día de mañana sábado, '
          'el siguiente tendría que quedar el martes 24 y el tercero el martes primero. ')
RECAP='Entonces necesitamos, si acordamos por los tres pagos por la cantidad que acordamos los 300 pesos. Sí, está bien. '
PLAN=OFFER+CALENDAR+RECAP
ROUTE='Igual creo que lo voy a realizar por medio de transferencia por la aplicación.'
REL={'estatus_grabacion':'CONVENIO','fecha':'2026-11-20','asignacion':'1PV',
     'pago_minimo':500,'saldo_total':2000,'corte':28,'vencimiento':'2026-12-10'}
CLOSE=' Puede pagar en Chedraui y Farmacias del Ahorro. Envíe su comprobante por WhatsApp.'


def analyze(text,relation=None):
    return A.analyze_transcription(TranscriptionModel.from_dict({'archivo':'synthetic.wav',
        'texto':'Habla MRS. Soy yo. '+text+CLOSE,'duracion_segundos':150,'segmentos':[]}),relation or REL)


def test_distributed_plan_and_method_choice_reach_the_same_financial_policy():
    active=resolve_negotiation(PLAN+ROUTE,[],date(2026,11,20))
    s=active['schedule']
    assert active['kind']=='SCHEDULE' and active['commitment']['accepted']
    assert s['amounts']==[300]*3 and s['total']==900
    assert [d['date']for d in s['dates']]==['2026-11-21','2026-11-24','2026-12-01']
    for p in s['evidence_parts']:
        from app.services.conversation_evidence import normalize
        assert normalize(PLAN+ROUTE)[p['start']:p['end']]==p['text']
    a=analyze(PLAN+ROUTE);m=a.metadata;n=m['negotiation_validation'];q=m['shared_classification']
    assert n['commitment_confirmed']and n['total_multipago']==900 and n['promise_date']=='2026-12-01'
    assert m['status_validation']['detected_status']=='CONVENIO'
    assert q['clasificacion']=='FALLA_GRAVE'and q['operational_folder']=='NEGOCIACION_INVALIDA'


@pytest.mark.parametrize('tail',[ROUTE,'No sé si lo haré por transferencia.','No puedo pagar por transferencia.'])
def test_method_difficulty_is_not_a_revocation(tail):
    active=resolve_negotiation(PLAN+tail,[],date(2026,11,20))
    assert active['kind']=='SCHEDULE'and active['schedule']['total']==900


@pytest.mark.parametrize('text',[
    PLAN.replace('mañana sábado','mañana lunes'),
    PLAN.replace('martes 24','martes 25'),
    PLAN.replace('martes primero','martes primero de noviembre'),
    PLAN.replace('Sí, está bien.','Sí, si consigo dinero.'),
    PLAN.replace('Sí, está bien.','Gestor: Sí, está bien.'),
    PLAN.replace('los 300 pesos.','los 400 pesos.'),
    PLAN.replace(CALENDAR,''),
    PLAN.replace(RECAP,'Por ejemplo, '+RECAP.replace('Entonces necesitamos, si ','')),
    PLAN.replace(RECAP,'Le voy a pasar al departamento de convenios. '+RECAP),
])
def test_incomplete_incompatible_or_unaccepted_terms_are_not_completed(text):
    assert not accepted_two_part_schedule(text,[],date(2026,11,20))['confirmed']


@pytest.mark.parametrize('tail',['No me comprometo a pagar.','Si consigo dinero voy a pagar.',
    'No acepto el convenio.','Mejor no.','Cancelo ese convenio.','No lo voy a hacer.'])
def test_actual_financial_refusal_or_condition_still_replaces_the_plan(tail):
    assert not resolve_negotiation(PLAN+tail,[],date(2026,11,20))['commitment']['accepted']


def test_firm_later_payment_replaces_the_whole_distributed_plan():
    a=analyze(PLAN+'Me comprometo a pagar 1200 pesos el día 22 de noviembre.')
    n=a.metadata['negotiation_validation']
    assert n['monto_detectado']==1200 and n['promise_date']=='2026-11-22'
    assert not n['multipago_detectado']
    assert a.metadata['shared_classification']['aprobado']


def test_component_update_keeps_the_other_payments_and_focal_source_start():
    active=resolve_negotiation(PLAN+'¿Me indica el monto y la fecha del segundo pago? 450 pesos el día 24 de noviembre.',[],date(2026,11,20))
    assert active['schedule']['amounts']==[300,450,300]
    assert active['start']==PLAN.lower().index('dividir')


def test_accepted_dates_within_policy_can_pass_but_under_80_never_passes():
    text=PLAN.replace('martes 24','domingo 22').replace('martes primero','lunes 23')+ROUTE
    a=analyze(text);assert a.metadata['shared_classification']['aprobado']
    # Existing independent quality rule, without changing financial terms.
    from app.services.analytics_service import AnalyticsService
    assert not AnalyticsService.shared_quality_decision(a.metadata,79)['aprobado']
