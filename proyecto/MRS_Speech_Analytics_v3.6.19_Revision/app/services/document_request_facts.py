"""Delivery actions bind to document objects, not to a particular script.

Requests, withdrawals and somebody reporting an old request stay separate.
An ASR segment/second transcript never certifies a speaker's acoustic identity.
"""
import re
from functools import lru_cache
from app.services.conversation_facts import shared_evidence

DELIVERY_ACTION = (r'(?:mandar(?:me|nos|lo|la|les)?|mand(?:e|a|as)(?:me|nos)?|mandando|enviar(?:me|nos|lo|la|les)?|envi(?:e|a|as|en)(?:me|nos|lo|la)?|enviarme|enviarnos|enviando|'
    r'compartir|compartiria(?:mos)?|nos compartiria|comparta(?:me|nos)?|comparte|compartirnos|compartiendo|hagan? llegar|hacer(?:me|nos)? llegar|adjunte|agregue|anexe|reportar|reporte|reporta|reportarnos|regala|'
    r'proporcione|proporcionar|remitir|remita)')
DEATH_DOCUMENT = r'(?:acta de defuncion|acto certificado de funcion|certificado de defuncion)'


@lru_cache(maxsize=16)
def request_pattern(document_pattern):
    return re.compile(r'\b' + DELIVERY_ACTION + r'\b[^.!?]{0,100}?\b' + document_pattern + r'\b')


@shared_evidence
def document_requests(text, segments=(), document_pattern=DEATH_DOCUMENT):
    from app.services.conversation_evidence import normalize, sentence_evidence
    from app.services.speech_scope import nonassertive_prefix
    source = normalize(text); cursor = 0; facts = []
    direct = re.compile(r'\b(?:solicita|solicito|solicitar|le pido|le encargo|le voy a pedir|necesito)'
        r'\b[^.!?]{0,100}?\b' + document_pattern + r'\b')
    for unit in sentence_evidence(text, segments):
        value = normalize(unit['text']); position = source.find(value, cursor)
        if position < 0:
            continue
        cursor = position + len(value)
        if unit['speaker_role'] in {'TITULAR', 'TERCERO', 'INTERLOCUTOR'}:
            continue
        matches = list(request_pattern(document_pattern).finditer(value)) + list(direct.finditer(value))
        seen_ends = set()
        for match in sorted(matches, key=lambda m: m.start()):
            prefix = value[:match.start()]
            if nonassertive_prefix(value, match.start()):
                continue
            if re.search(r'\b(?:no|nunca|jamas)(?: (?:me|nos|lo|la|le|les|se))?\s*$', prefix):
                continue
            if re.search(r'\b(?:ya|no es necesario|no hace falta|no se requiere)\b[^.!?]{0,45}$', prefix):
                continue
            if unit['speaker_role'] != 'GESTOR' and re.search(r'\byo\b[^.!?]{0,45}$', prefix):
                continue
            if re.search(r'\bno (?:(?:le|me|nos) )?(?:voy a )?(?:pedir|pido|pedimos|pedire|solicito|solicita|necesito)(?: que)?\b[^.!?]{0,80}$', prefix):
                continue
            if match.end() in seen_ends:
                continue
            seen_ends.add(match.end())
            facts.append(dict(unit, phrase=match.group(), position=position+match.start(),
                end_position=position+match.end(), document_pattern=document_pattern,
                method='REQUEST_DELIVERY_ACTION_AND_DOCUMENT_OBJECT',
                contextual_requester='GESTOR', acoustic_voice_confirmed=False,
                bank_or_document_authenticity_verified=False))
    # The neural parser contributes grounded predicate/object relations, not
    # a classification. Reapply source, actor, document and polarity guards.
    from app.services.local_semantic_facts import evidence, grounded
    expected_objects = {'acta', 'certificado'} if 'defuncion' in document_pattern else {'comprobante', 'ticket', 'recibo'}
    for fact in evidence(text, segments)['facts']:
        if (fact['kind'] != 'DOCUMENT_REQUEST' or not fact['admissible_positive']
                or not grounded(fact, text, segments)
                or fact['speaker_role'] in {'TITULAR', 'TERCERO', 'INTERLOCUTOR'}
                or not expected_objects.intersection(fact['object_lemmas'])
                or not re.search(document_pattern, fact['text'])):
            continue
        if any(f['position'] <= fact['position'] < f['end_position'] for f in facts):
            continue
        facts.append(dict(fact, phrase=fact['text'], document_pattern=document_pattern,
            contextual_requester='GESTOR', bank_or_document_authenticity_verified=False))
    return facts
