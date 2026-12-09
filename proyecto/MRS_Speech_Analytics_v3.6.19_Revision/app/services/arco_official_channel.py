"""Unknown-debtor channel confirmed by the operator; never infer the digit 1."""
from app.services.conversation_evidence import agent_statement, dictated_privacy_email


def unknown_debtor_email(text, segments=()):
    literal = agent_statement(text, segments,
        r'(?<![\w.+-])privacidad1@bradesco\.com\.mx(?![\w-]|\.[\w.-])')
    dictated = dictated_privacy_email(text, segments)
    return bool(literal or (dictated.get('detected') and
                dictated.get('address') == 'privacidad1@bradesco.com.mx'))
