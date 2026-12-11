"""Ámbito textual local: separar una afirmación actual de cita/negación/hipótesis.

No identifica voces ni convierte una hipótesis en infracción confirmada.
"""
import re

CURRENT = re.compile(r'\b(?:pero ahora|ahora (?:yo |le |les )?(?:confirmo|confirmamos|indico|solicito|pido)|sin embargo ahora)\b')
REPORTED = re.compile(r'\b(?:me dijeron|me dijo|me indicaron|usted me dijo|usted dijo|usted dice|dice|dijo|dijeron|diga|repita|me amenazo) que\b|\ben la llamada anterior\b|\bantes pensaba que\b|'
    r'\b(?:indique|mencione|repita)\b|\bque (?:se me |usted |el cliente )?(?:diga|dijera)\b')
HYPOTHETICAL = re.compile(r'\b(?:si (?:fuera|fuese|tuviera|tuviese|pudiera|pudiese)|en caso de|supongamos(?: que)?|por ejemplo)\b')
NEGATED = re.compile(r'\b(?:no|nunca|jamas)(?: (?:se|le|les|lo|la))?\s*$|\bno (?:es|seria) (?:cierto|verdad) que\s*$')
REHEARSAL = re.compile(r'\b(?:(?:tiene|tienen|tendra|tendran) que (?:mencionar|decir|indicar|repetir)|'
    r'(?:le |les )?va(?:n)? a (?:mencionar|decir|indicar|repetir)|'
    r'(?:menciona|mencionan|indica|indican) (?:a |al |a la )?(?:cajer[oa]|persona que le atienda)|'
    r'(?:diga|digale|digan|diganle|indique|indiquele|mencione|mencionele|repita)(?: que)?|'
    r'mencionando que|indicando que)\b')


def local_prefix(text, position):
    """El punto/coma de importes no es un separador de cláusula."""
    prefix=text[:position]
    starts=[0]
    starts.extend(m.end() for m in re.finditer(r'[;!?]|\.(?=\s|$)',prefix))
    starts.extend(m.start() for m in CURRENT.finditer(prefix))
    return prefix[max(starts):]


def nonassertive_prefix(text, position):
    prefix=local_prefix(text,position)
    return bool(REPORTED.search(prefix) or HYPOTHETICAL.search(prefix) or NEGATED.search(prefix))


def instructional_rehearsal(text, position):
    """Words supplied for somebody else to repeat are not their own decision.

    Scope ends at the actual clause/turn boundary, not at an arbitrary word
    distance. Later statements stay available; no acoustic speaker is inferred.
    """
    prefix = local_prefix(text, position)
    from app.services.conversation_evidence import TURN_LABEL
    boundary = 0
    for label in TURN_LABEL.finditer(prefix):
        before = prefix[:label.start()]
        if (before.count('"') % 2 or before.count('“') > before.count('”')
                or before.count('«') > before.count('»')):
            continue
        boundary = label.end()
    return bool(REHEARSAL.search(prefix[boundary:]))


def personal_family_background(text, start, end, *, relationship_inference=True):
    """«Soy madre soltera» describe a quien habla, no parentesco con el titular.

    «Soy su madre» y «soy madre del titular» conservan su significado de
    intermediario. Este ámbito se comparte entre identidad y parentesco.
    """
    declaration=text[start:end]
    background=bool(re.search(r'\bsoy (?:madre|padre|hija|hijo)\b',declaration)
        and not re.search(r'\bsu\b',declaration)
        and re.match(r'\s+(?:solter[oa]|de familia|de (?:dos|tres|cuatro|\d+) hijos|unic[oa])\b',text[end:]))
    context=text[max(0,start-120):end+120]
    helper=bool(re.search(r'\bes mi (?:hij[oa]|espos[oa]|herman[oa]|madre|padre)\b',declaration)
        and re.search(r'\bmi (?:tarjeta|cuenta|pago)\b',context)
        and (re.match(r'\s+(?:quien|el que|la que) me (?:ayuda|apoya)\b',text[end:])
             or re.search(r'\bquien me (?:ayuda|apoya)\s*$',text[max(0,start-60):start])))
    # A relative who is speaking beside the recipient is not thereby the
    # debtor. Keep that discourse participant separate from the credit holder.
    other_speaker = bool(re.search(r'\bes mi (?:hij[oa]|espos[oa]|herman[oa]|madre|padre)\b', declaration)
        and re.match(r'\s+(?:que|quien|el que|la que) (?:le |me |nos )?(?:esta |estaba )?'
            r'(?:hablando|diciendo|contestando)\b', text[end:]))
    return background or helper or (other_speaker and relationship_inference)


def conditional_yes_reply(text):
    """«Si lo dividimos…» plantea una condición; no es «sí, acepto»."""
    return bool(re.match(r'si\s+(?:(?:lo|la|le|les|se)\s+)?'
        r'(?:dividimos|dividiera|pudiera|tuviera|fuera|consigue|gusta|quiere|realiza|paga)\b',text))
