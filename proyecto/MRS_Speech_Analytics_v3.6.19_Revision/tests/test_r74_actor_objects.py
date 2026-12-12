"""Actor and financial act are different facts, including without voice labels."""
import pytest
from app.services.conversation_evidence import holder_confirmation
from app.services.payment_reply_scope import information_withholding
from app.services.payment_intent_frames import payment_frames
from app.services.dialogue_evaluation import scan_dialogue


@pytest.mark.parametrize('answer', [
    'No puedo dar cantidades', 'Desafortunadamente no le puedo dar información',
    'No podemos proporcionar datos', 'No puedo revelar saldos',
])
def test_information_refusal_cannot_supply_personal_payment_or_identity(answer):
    text = '¿Tengo el gusto con Laura Pérez? ¿Cuánto te da? '+answer+'.'
    assert information_withholding(answer)
    assert not payment_frames(text)
    assert not any(e['kind']=='OWN_FINANCES' for e in scan_dialogue(text)['events'])
    assert not holder_confirmation(text)['confirmed']


@pytest.mark.parametrize('answer', [
    'No puedo dar la cantidad', 'No puedo confirmar una cantidad',
    'No puedo dar cantidades, pero pagaré 900 pesos mañana',
    'No puedo pagar', 'No tengo dinero',
])
def test_real_financial_limit_or_separate_decision_is_preserved(answer):
    assert not information_withholding(answer)


@pytest.mark.parametrize('instruction', [
    'Le damos facilidades para que pague.', 'Dígale que pague.',
    'Cuando lo realice, nos manda el comprobante.',
    'Si lo pague en tienda, solicite su ticket.',
])
def test_nominal_fallback_cannot_identify_by_instruction_in_another_clause(instruction):
    assert not holder_confirmation('Tengo el gusto, Laura Pérez, '+instruction)['confirmed']


def test_actual_own_account_conversation_remains_valid():
    assert holder_confirmation('¿Tengo el gusto con Laura Pérez? Sí. Yo ya pagué mi tarjeta.')['confirmed']
