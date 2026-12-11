"""Typography of authorized names, with a separate numeric object check."""
import re


def brand_pattern(variant):
    from app.services.conversation_evidence import normalize
    words = re.split(r'[ /-]+', normalize(variant))
    result = re.sub(r'(?<=\d)(?=[a-z])',r'[ -]*',re.escape(words[0]))
    for before, word in zip(words,words[1:]):
        separator=r'[ /-]*'if before.isdigit()else r'[ /-]+'
        result+=separator+re.sub(r'(?<=\d)(?=[a-z])',r'[ -]*',re.escape(word))
    return result


def numeric_venue_context(text, start, end, mentions):
    """A compact numeric store name is not an amount, date or phone by itself."""
    phrase=text[start:end]
    if not re.fullmatch(r'\d[\d /-]*',phrase):return True
    after=text[end:]
    if re.match(r'\s*(?:pesos|pagos|dias|meses|horas|digitos|por ciento)\b',after):return False
    before=text[:start]
    if re.search(r'\b(?:en|en el|en un|tienda|establecimiento)\s*$',before):return True
    if re.search(r'\b(?:dia|fecha|hasta el|para el|el)\s*$',before):return False
    # Preserve already authorized separated numeric forms inside the payment
    # context established by the caller; the stronger guard is for compaction.
    if re.search(r'[ /-]',phrase):return True
    # In a list, require an already named nonnumeric venue AND a conjunction.
    # A lone "711" after a comma can instead be a price.
    return bool(re.search(r'\b(?:o|y|ni)\s*$',before)and any(
        lo<start and not re.fullmatch(r'\d[\d /-]*',value)
        for lo,hi,value in mentions))
