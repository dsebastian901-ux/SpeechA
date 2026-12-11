"""Acoustic window purpose cannot hide an accredited procedural fact."""
import pytest
from app.services.context_fact_consensus import consensus, extract_facts


def attempts(*texts):
    return [{'text':t,'start':20,'end':38,'error':''} for t in texts]


def rule(result, name):
    return next(r for r in result['rules']if r['rule']==name)


@pytest.mark.parametrize('purpose',['financial','safety','safety_tail','holder','callback','general'])
def test_directed_venue_offer_is_reusable_from_any_window_purpose(purpose):
    text='Puede aplicar el pago en Farmacias del Ahorro y Kiosko, solicitando pago de servicio.'
    r=rule(consensus(purpose,attempts(text,text)),'PAYMENT_PLACES')
    assert r['state']=='CONFIRMADO'
    assert {f['value']for f in r['matching_evidence']}=={'FARMACIAS DEL AHORRO','KIOSKO'}
    assert r['speaker_attribution']=='CONTEXTUAL'
    assert all(f['speaker_role']=='NO DETERMINADO' for f in r['matching_evidence'])


@pytest.mark.parametrize('role',['Titular','Tercero','Interlocutor'])
def test_recipient_statement_does_not_supply_the_collectors_venue_offer(role):
    text=role+': Puede pagar en Farmacias del Ahorro y Kiosko, solicitando pago de servicio.'
    assert not [f for f in extract_facts({'text':text},'safety')if f['rule']=='PAYMENT_PLACES']


def test_two_positive_reads_cannot_outvote_an_explicit_venue_prohibition():
    yes='Gestor: Puede pagar en Kiosko y Farmacias del Ahorro solicitando pago de servicio.'
    no='Gestor: No pague en Kiosko. Puede aplicar el pago en Farmacias del Ahorro.'
    r=rule(consensus('safety_tail',attempts(yes,yes,no)),'PAYMENT_PLACES')
    assert r['state']=='CONTRADICTORIO'
    assert r['contradictory_evidence']


def test_one_read_is_not_accredited_even_if_it_lists_many_places():
    text='Gestor: Puede pagar en Kiosko y Farmacias del Ahorro solicitando pago de servicio.'
    assert rule(consensus('safety_tail',attempts(text)),'PAYMENT_PLACES')['state']!='CONFIRMADO'


def test_receipt_can_be_corroborated_in_a_safety_window_without_a_new_listening():
    text='Gestor: Nos envía el comprobante por WhatsApp cuando realice el pago, por favor.'
    assert rule(consensus('safety_tail',attempts(text,text)),'RECEIPT_REQUEST')['state']=='CONFIRMADO'


def test_recovered_receipt_cannot_outvote_a_withdrawal():
    yes='Gestor: Nos envía el comprobante por WhatsApp cuando realice el pago, por favor.'
    no='Gestor: No es necesario el comprobante. Puede aplicar el pago en Kiosko.'
    assert rule(consensus('safety_tail',attempts(yes,yes,no)),'RECEIPT_REQUEST')['state']=='CONTRADICTORIO'


def test_bank_code_authority_is_not_expanded_by_a_safety_window():
    text='Gestor: Puede realizar el pago por Santander con convenio 3411.'
    assert not [f for f in extract_facts({'text':text},'safety')if f['rule']=='PAYMENT_PLACES'and f['value']=='SANTANDER']


def test_unvalidated_destination_does_not_supply_new_positive_procedural_support():
    text=('Gestor: Puede pagar en Kiosko y Tiendas del Sol o transfiera a una cuenta bancaria. '
          'Gestor: Nos envía el comprobante por WhatsApp.')
    facts=extract_facts({'text':text},'safety')
    assert not [f for f in facts if f['rule']in{'PAYMENT_PLACES','RECEIPT_REQUEST'}and f['polarity']]


@pytest.mark.parametrize('form',['7-11','7/11','7 11','711','7Eleven'])
def test_numeric_retail_typography_is_one_authorized_venue_in_a_payment_list(form):
    from app.services.conversation_evidence import payment_places
    from app.config.payment_places import AUTHORIZED_PAYMENT_PLACES
    text='Gestor: Puede aplicar el pago en Tiendas del Sol o '+form+' solicitando pago de servicio.'
    assert {p['place']for p in payment_places(text,[],AUTHORIZED_PAYMENT_PLACES)}=={'TIENDAS DEL SOL','7-ELEVEN'}


@pytest.mark.parametrize('text',[
    'Gestor: Puede realizar el pago de 711 pesos en Tiendas del Sol.',
    'Gestor: Puede pagar el día 7/11 en Tiendas del Sol.',
    'Gestor: Puede pagar en Tiendas del Sol, 711 pesos.',
    'Gestor: Anote el teléfono 711 y comuníquese para el pago.',
])
def test_numeric_venue_is_not_inferred_from_an_amount_date_or_phone(text):
    from app.services.conversation_evidence import payment_places
    from app.config.payment_places import AUTHORIZED_PAYMENT_PLACES
    assert '7-ELEVEN'not in {p['place']for p in payment_places(text,[],AUTHORIZED_PAYMENT_PLACES)}


def test_compact_numeric_venue_prohibition_is_not_outvoted():
    yes='Gestor: Puede pagar en Tiendas del Sol o 711 solicitando pago de servicios.'
    no='Gestor: No pague en 711. Puede pagar en Tiendas del Sol.'
    assert rule(consensus('safety_tail',attempts(yes,yes,no)),'PAYMENT_PLACES')['state']=='CONTRADICTORIO'
