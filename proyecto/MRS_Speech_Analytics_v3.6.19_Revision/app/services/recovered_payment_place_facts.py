"""Explicit venue prohibitions, not inability, history or absent evidence."""
import re
from app.services.conversation_facts import shared_evidence
from app.services.payment_brand_forms import brand_pattern, numeric_venue_context


@shared_evidence
def negative_places(text, segments=()):
    from app.config.payment_places import AUTHORIZED_PAYMENT_PLACES
    from app.services.conversation_evidence import normalize, sentence_evidence
    from app.services.speech_scope import nonassertive_prefix
    found = []
    for unit in sentence_evidence(text, segments):
        if unit['speaker_role'] in {'TITULAR', 'TERCERO', 'INTERLOCUTOR'} or unit.get('role_conflict'):
            continue
        value = normalize(unit['text'])
        for prohibition in re.finditer(r'\bno (?:se )?(?:(?:puede|podra) )?'
                r'(?:pague|pagar|deposite|depositar|realice (?:el |su )?pago)\b', value):
            if nonassertive_prefix(value, prohibition.start()):continue
            tail = re.split(r'[.!?;,]|\b(?:pero|mejor|sino|en cambio)\b', value[prohibition.end():], maxsplit=1)[0][:110]
            all_mentions=[(m.start(),m.end(),m.group()) for variants in AUTHORIZED_PAYMENT_PLACES.values()
                for variant in variants for m in re.finditer(r'(?<!\w)'+brand_pattern(variant)+r'(?!\w)',tail)]
            for place, variants in AUTHORIZED_PAYMENT_PLACES.items():
                for variant in variants:
                    pattern = r'(?<!\w)' + brand_pattern(variant) + r'(?!\w)'
                    match=re.search(pattern, tail)
                    if match and numeric_venue_context(tail,match.start(),match.end(),all_mentions):
                        found.append(dict(unit, place=place, polarity=False))
                        break
    return found
