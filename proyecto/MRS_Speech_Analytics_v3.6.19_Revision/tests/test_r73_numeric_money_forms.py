"""Malformed ASR amounts cannot crash negotiation or supply invented money."""
import pytest

from app.services.reported_payment_amounts import money_value
from app.services.payment_choice_evidence import selected_option_events


@pytest.mark.parametrize('token,expected', [
    ('1613', 1613), ('1,613', 1613), ('1.613', 1613),
    ('1613.92', 1613.92), ('1613,92', 1613.92),
    ('1,613.92', 1613.92), ('1.613,92', 1613.92),
    ('1,613,456.92', 1613456.92), ('1.613.456,92', 1613456.92),
    ('dos mil quinientos', 2500), ('11 mil 122', 11122),
])
def test_complete_numeric_and_spoken_forms(token, expected):
    assert money_value(token) == expected


@pytest.mark.parametrize('token', ['', '.', ',', '1.613.92', '1,613,92',
    '1,61.392', '1.61,392', '1,613.456,92', '1.613,456.92'])
def test_ambiguous_amounts_are_not_guessed(token):
    assert money_value(token) is None


def test_invalid_offered_amount_does_not_form_an_accepted_payment():
    text = ('Su pago mínimo es 1.613.92 pesos. Sería el pago mínimo. '
            'Correcto, 1613 pesos. ¿Lo realizaría hoy o mañana? Mañana.')
    assert selected_option_events(text) == []
