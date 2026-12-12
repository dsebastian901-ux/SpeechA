import pytest
from app.services.arrears_claim_evidence import connected_arrears
from app.services.conversation_evidence import assess_privacy


@pytest.mark.parametrize('ending',['1234','12.34'])
def test_asserted_duration_is_not_lost_between_asr_containers(ending):
    first=('Mi nombre es Elena, hablamos de MRS y el motivo es por un atraso que presenta '
        'en su tarjeta de la tienda con terminación '+ending)
    text=first+' de cuatro meses.'
    segments=[{'inicio':0,'fin':15,'texto':first},{'inicio':15,'fin':20,'texto':'de cuatro meses.'}]
    claims=connected_arrears(text,segments)
    assert len(claims)==1 and claims[0]['count']==4 and claims[0]['contextual_agent']
    assert not claims[0]['acoustic_voice_identified']
    assert assess_privacy(text,segments,third_party_confirmed=True)['confirmed_disclosure']


@pytest.mark.parametrize('text',[
    'No presenta atraso de cuatro meses.',
    'Si tiene atraso de cuatro meses, puede solicitar el saldo.',
    '¿Tiene atraso de cuatro meses?',
    'Diga que tiene atraso de cuatro meses.',
    'Tiene atraso en una tarjeta que abrió hace cuatro meses.',
    'Tiene atraso en su tarjeta. La contrató de cuatro meses.',
    'Su tarjeta tiene antigüedad de cuatro meses.',
    'Tiene atraso y le ofrecemos un plan de cuatro meses.',
    'Tiene atraso, puede llamar por teléfono dentro de cuatro meses.',
    'Presenta atraso en una tarjeta con promoción de cuatro meses.',
])
def test_other_temporal_objects_and_nonassertions_are_not_arrears(text):
    assert not connected_arrears(text)


def test_recipient_reporting_detailed_arrears_is_not_collector_disclosure():
    text='Tercero: Mi padre tiene atraso de cuatro meses.'
    assert connected_arrears(text)[0]['speaker_role']=='TERCERO'
    assert not assess_privacy(text,third_party_confirmed=True)['confirmed_disclosure']


def test_statement_to_confirmed_holder_after_transfer_is_not_disclosure_to_the_old_third_party():
    text=('Tercero: Se lo comunico. Titular: Soy yo. '
        'Gestor: Por un atraso que presenta su tarjeta con terminación 1234 de cuatro meses.')
    result=assess_privacy(text,third_party_confirmed=True)
    assert not result['confirmed_disclosure']
    assert not result['review_required']


def test_transfer_without_new_receiver_confirmation_cannot_keep_old_third_party_attribution():
    text=('Se lo comunico. Mi nombre es Elena, hablamos de MRS, '
        'por un atraso que presenta su tarjeta con terminación 1234 de cuatro meses.')
    result=assess_privacy(text,third_party_confirmed=True)
    assert not result['confirmed_disclosure']
    assert result['review_required']
