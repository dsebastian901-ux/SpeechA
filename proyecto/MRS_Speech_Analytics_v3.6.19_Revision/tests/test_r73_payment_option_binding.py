"""Semantic option binding without a label/amount supplied by the spreadsheet."""
import pytest
from app.services.payment_choice_evidence import selected_option_events
from app.services.negotiation_resolution import resolve_negotiation
from datetime import date

OFFER='Gestor: La mensualidad es por 5400 y el pago mínimo por la cantidad es 680.'
CHOICE=' Titular: Sería el pago mínimo.'
RECAP=' Gestor: Ok, 680 pesos.'
QUESTION=' Gestor: ¿Lo aplicaría el día de hoy o el día de mañana?'
ANSWER=' Titular: Sería mañana temprano como a las 10.'
TEXT=OFFER+CHOICE+RECAP+QUESTION+ANSWER


def test_source_choice_numeric_recap_and_firm_date_form_one_active_payment():
    event=selected_option_events(TEXT)[0]
    assert event['amount']==680 and event['selected_option']=='MINIMUM'
    assert event['amount_source']=='SOURCE_OPTION_AND_MATCHING_NUMERIC_RECAP'
    assert len(event['binding_evidence'])==5
    assert not event['acoustic_voice_identified']
    n=resolve_negotiation(TEXT,call_date=date(2026,11,9))
    assert n['kind']=='SINGLE' and n['single_terms']['amount']==680
    assert '5400'not in n['plan_text'] and '680'in n['plan_text']


@pytest.mark.parametrize('replacement',[
    ' Titular: Creo que el pago mínimo.',
    ' Titular: ¿Sería el pago mínimo?',
    ' Gestor: Sería el pago mínimo.',
    ' Tercero: Sería el pago mínimo.',
    ' Titular: No quiero el pago mínimo.',
    ' Titular: El mes pasado hice el pago mínimo.',
])
def test_description_question_other_actor_history_or_doubt_is_not_acceptance(replacement):
    assert not selected_option_events(OFFER+replacement+RECAP+QUESTION+ANSWER)


@pytest.mark.parametrize('answer',[
    ' Titular: Si puedo, mañana.',
    ' Titular: ¿Mañana?',
    ' Titular: Mañana o el lunes.',
    ' Gestor: Sería mañana temprano.',
    ' Titular: No lo confirmo para mañana.',
])
def test_a_firm_recipient_date_is_independent_of_choosing_the_amount(answer):
    assert not selected_option_events(OFFER+CHOICE+RECAP+QUESTION+answer)


@pytest.mark.parametrize('recap',['',' Gestor: Ok, 780 pesos.',' Gestor: Serían 680 o 780 pesos.'])
def test_missing_or_conflicting_recap_cannot_be_filled_from_expected_minimum(recap):
    assert not selected_option_events(OFFER+CHOICE+recap+QUESTION+ANSWER)


def test_alternative_choice_is_not_an_installment_plan_replacement():
    assert not selected_option_events('Gestor: Podemos ofrecer tres pagos. '+TEXT)


def test_later_explicit_refusal_preserves_the_real_chronological_close():
    n=resolve_negotiation(TEXT+' Titular: No voy a pagar, no acepto el convenio.',call_date=date(2026,11,9))
    assert n['kind']=='DECLINED' and not n['commitment']['accepted']


def test_monthly_choice_uses_its_own_amount_not_the_minimum():
    event=selected_option_events(OFFER+CHOICE.replace('el pago mínimo','la mensualidad')+RECAP.replace('680','5400')+QUESTION+ANSWER)[0]
    assert event['amount']==5400 and event['selected_option']=='MONTHLY'


def test_ambiguous_two_minimum_amounts_do_not_make_an_offer_unique():
    assert not selected_option_events(OFFER.replace('680.','680 o el pago mínimo es 780.')+CHOICE+RECAP+QUESTION+ANSWER)


def test_a_handoff_does_not_bind_one_collectors_option_to_another_exchange():
    assert not selected_option_events(OFFER+' Gestor: Le voy a transferir con otro asesor.'+CHOICE+RECAP+QUESTION+ANSWER)
