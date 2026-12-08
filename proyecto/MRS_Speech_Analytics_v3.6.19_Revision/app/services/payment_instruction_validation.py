"""Vincular datos bancarios a una instrucción local, no a números de toda la llamada."""
import re
from app.services.conversation_evidence import normalize, sentence_evidence


def _reported_instruction(source, position):
    """Ámbito del antecedente hasta una transición explícita a la instrucción actual."""
    prefix = source[:position]
    reports = list(re.finditer(r'\b(?:me dijeron|me indicaron|le dije|les dije|yo dije|le comente)\b', prefix))
    if not reports:
        return False
    after_report = prefix[reports[-1].end():]
    return not re.search(r'(?:[,;]\s*|\bpero\s+)(?:ahora(?: bien)?|actualmente|a partir de ahora)\b', after_report)


def only_negated_transfers(text):
    source = normalize(text)
    mentions = list(re.finditer(r"\b(?:transferencia|transferir|transfiera)\b", source))
    return bool(mentions) and all(re.search(
        r"\bno (?:puede|pueda|debe|se puede|se pueda|se permite)\b[^.!?;,]{0,60}$",
        source[max(0, m.start()-85):m.start()]) for m in mentions)


def transfers_only_reported_or_asked(text,segments=()):
    """Preguntar cómo se hizo un pago no instruye una nueva transferencia."""
    if future_transfer_discussion(text,segments) or transfer_instructions(text,segments):
        return False
    if re.search(r'\b(?:clabe|cuenta bancaria|cuenta interbancaria|cuenta personal|cuenta de destino|numero de cuenta|spei)\b',normalize(text)):
        return False
    mentions=[]
    for unit in sentence_evidence(text,segments):
        value=normalize(unit['text'])
        for match in re.finditer(r'\b(?:transferencia|transferir|transfiera)\b',value):
            prefix=value[max(0,match.start()-130):match.start()]
            question=bool(re.search(r'\b(?:lo pago|realizo su pago|hizo su pago|pago por medio de|(?:usted )?(?:hace|realiza) (?:sus |los )?pagos (?:via|por))\b',prefix)
                and ('?' in value or '¿' in value))
            reported=bool(re.search(r'\b(?:hice|realice|ya pague|ya deposite|vengo haciendo|vengo realizando|he realizado|fue por|fueron por)\b[^.!?]{0,100}$',prefix))
            mentions.append(question or reported)
    return bool(mentions) and all(mentions)


def future_transfer_discussion(text, segments=()):
    """Explorar una transferencia nueva impide tratar todo como pago histórico."""
    pattern = re.compile(
        r"\b(?:puedo|puede|pueden|podria|podra|pudiera|podemos)\s+"
        r"(?:(?:hacer|realizar|pagar)\b[^.!?]{0,65}\b(?:transferencia|clabe)|transferir\b)")
    for unit in sentence_evidence(text, segments):
        clauses=[unit['text']] if '?' in unit['text'] or '¿' in unit['text'] else re.split(r"[;,]",unit['text'])
        for clause in clauses:
            s = normalize(clause)
            for match in pattern.finditer(s):
                prefix=s[max(0,match.start()-130):match.start()]
                reported=re.search(r'\b(?:me dijeron|le dije|les dije|yo dije|me indicaron|le comente)\b[^.!?]{0,115}$',prefix)
                if reported and not re.search(r'\b(?:pero ahora|ahora bien|actualmente|a partir de ahora)\b',prefix[reported.start():]):continue
                if not re.search(r"\bno\s*$", s[max(0,match.start()-8):match.start()]):
                    return True
    return False


def transfer_instructions(text, segments=()):
    """Instrucciones futuras del gestor; un comprobante de pago no es una CLABE."""
    evidence = []
    pattern = re.compile(
        r"\b(?:puede (?:pagar|realizar|hacer|transferir)|podra (?:pagar|realizar|hacer|transferir)|"
        r"debe (?:pagar|realizar|hacer|transferir)|realice|haga|transfiera|transferir a|"
        r"pague|deposite)\b[^.!?]{0,70}\b(?:transferencia|clabe|cuenta interbancaria|"
        r"cuenta bancaria|cuenta de destino|numero de cuenta|cuenta personal)\b|"
        r"\b(?:puede|podra|debe) transferir\b|\btransfiera\b")
    for unit in sentence_evidence(text, segments):
        if unit["speaker_role"] in {"TITULAR", "TERCERO", "INTERLOCUTOR"}:
            continue
        for clause in re.split(r"[;,]", unit["text"]):
            s = normalize(clause)
            raw = re.sub(r"\s+", " ", clause).strip()
            # Revisar cada verbo permite ver la instrucción nueva incluso si
            # una frase histórica anterior llega hasta la misma «transferencia».
            for anchor in re.finditer(r"\b(?:puede|podra|debe|realice|haga|transfiera|transferir|pague|deposite)\b", s):
                match = pattern.match(s, anchor.start())
                if match is None:
                    continue
                before = s[max(0, match.start()-45):match.start()]
                if (re.search(r"\b(?:no|nunca|ya|yo|lo|ayer|hoy)\s*$", before)
                        or re.match(r"(?:pagué|deposité|realicé)\b", raw[match.start():], re.I)
                        or re.search(r"\bno (?:le recomiendo|es necesario)\b[^.!?]{0,30}$", before)
                        or _reported_instruction(s, match.start())):
                    continue
                if (re.search(r'\b(?:foto|fotografia|captura|screenshot|escrincho|comprobante)\b',match.group())
                        and not re.search(r'\b(?:clabe|cuenta bancaria|cuenta interbancaria|cuenta de destino|transfiera|transferir a)\b',s)):
                    continue  # Pedir la imagen de un pago no dicta una cuenta de destino.
                evidence.append(dict(unit, phrase=match.group()))
    return evidence


def transfer_is_option_listing(text, segments, authorized_places):
    """Enumerar bancos no es dictar una CLABE ni una transferencia elegida.

    Una simple enumeración de bancos es una opción de pago, aunque el
    reconocedor ASR haya captado solo un establecimiento autorizado. No valida
    datos bancarios, no inventa lugares y no exime instrucciones concretas
    sobre cuenta, CLABE o transferencia elegida.
    """
    source=normalize(text)
    # An expressly selected physical venue supersedes a menu of channels,
    # never an explicit bank-account instruction or a later transfer choice.
    from app.services.conversation_evidence import _role_at
    choices=[]
    for match in re.finditer(r'\b(?:voy a ir|voy a acudir|pasaria) (?:directamente |directo )?(?:a |en )(?:la |una )?(?:tienda|bodega)\b[^.!?]{0,35}',source):
        if _role_at(text,segments,match.start())=='GESTOR':continue
        if '?'in match.group()and not re.match(r'\s*si\b',source[match.end():]):continue
        choices.append(match)
    if choices and not re.search(r"\b(?:clabe|cuenta bancaria|numero de cuenta|cuenta de destino|cuenta personal)\b|\bcuenta\b[^.!?]{0,25}\d",source):
        latest=choices[-1]
        if not future_transfer_discussion(source[latest.end():],[]):return True
    if transfer_instructions(text,segments)or future_transfer_discussion(text,segments):return False
    if re.search(r"\b(?:clabe|cuenta bancaria|numero de cuenta|cuenta de destino|"
                 r"cuenta personal|banca movil|pago de tarjetas|practicaja|convenio (?:es|numero|\d))\b",source):
        return False
    mentions=list(re.finditer(r"\btransferencia\b",source))
    introduction=r'\s*[,;]?\s*(?:si es posible\s*[,;]?\s*)?(?:de (?:alguna )?|desde |con |en |por medio de )?'
    listed=bool(mentions) and all(re.match(
        introduction+r"(?:bbva|bancomer|van commer|citibanamex|citi banamex|banamex|santander)\b",
        source[m.end():]) for m in mentions)
    if not listed:return False
    banks=r'(?:bbva|bancomer|van commer|citibanamex|citi banamex|banamex|santander)'
    enumeration=all(re.match(introduction+banks+
        r'\s*(?:,|\bo\b|\by\b)\s*'+banks+r'\b',source[m.end():])for m in mentions)
    return bool(enumeration or len(set(authorized_places))>=2)


def third_party_payment_guidance(details,*,third_party):
    """No exigir lugares al tercero ni dar por válido instruirlo a pagar.

    Reutiliza los establecimientos ya acreditados; una mención del tercero o
    un relato no es una instrucción del gestor. No atribuye voces desconocidas.
    """
    from app.services.speech_scope import nonassertive_prefix
    evidence=[]
    if third_party:
        for detail in details:
            if detail.get('speaker_role')in{'TITULAR','TERCERO','INTERLOCUTOR'}:continue
            value=normalize(detail.get('text'))
            instruction=re.search(r'\b(?:puede pagar|podria pagar|pague|deposite|aplique (?:un |el )?pago)\b',value)
            if not instruction or nonassertive_prefix(value,instruction.start()):continue
            evidence.append(detail)
    confirmed=any(e.get('speaker_role')=='GESTOR'for e in evidence)
    return {'confirmed':confirmed,'review_required':bool(evidence)and not confirmed,'evidence':evidence,
        'reason':'Se instruye a un tercero a realizar pagos; confirmar emisor si no está atribuido.'if evidence else'',
        'policy_source':'INSTRUCCION_USUARIA_20261125'}


def wrong_bank_instructions(text, segments, bank_variants, authorized_codes, transfer_account):
    wrong = []
    instruction = re.compile(
        r"\b(?:deposite|deposita|depositar|transfiera|transferir|pague|pagar|abone|abonar)\b"
        r"[^.!?]{0,55}\b(?:cuenta|clabe)\b(?P<details>[^.!?]{0,110})")
    for unit in sentence_evidence(text, segments):
        if unit["speaker_role"] in {"TITULAR", "TERCERO", "INTERLOCUTOR"}:
            continue
        s = normalize(unit["text"])
        for offer in instruction.finditer(s):
            prefix = s[max(0, offer.start()-100):offer.start()]
            if (_reported_instruction(s, offer.start())
                    or re.search(r'\b(?:no|nunca|ya|yo|ayer|hoy)\s*$',prefix)
                    or re.search(r'\b(?:ya deposite|ya pague)\b[^,;.!?]{0,70}$',prefix)):
                continue
            details = offer["details"]
            if re.search(r"\b(?:tarjeta|referencia|telefono|whatsapp)\b", details):
                continue
            numbers = [re.sub(r"\D", "", m.group()) for m in
                       re.finditer(r"(?<!\d)\d(?:[\d ,\-]{5,30})\d(?!\d)", details)]
            numbers = [n for n in numbers if 7 <= len(n) <= 18]
            if not numbers:
                continue
            local = s[max(0, offer.start()-40):offer.end()]
            for bank, variants in bank_variants.items():
                if not any(re.search(r"(?<!\w)"+re.escape(normalize(v))+r"(?!\w)", local) for v in variants):
                    continue
                allowed = {authorized_codes[bank]}
                if bank == "SANTANDER":
                    allowed.add(transfer_account)
                invalid = [n for n in numbers if n not in allowed]
                if invalid:
                    wrong.append({"bank": bank, "expected_convenio": authorized_codes[bank],
                                  "numbers_detected": invalid, "evidence": unit["text"],
                                  "speaker_role": unit["speaker_role"], "start": unit["start"], "end": unit["end"]})
    return wrong


def affirmative_transfer_route(text, segments=()):
    """Detectar la ruta de transferencia ofrecida o elegida, no menciones históricas.

    Se conserva la alerta cuando se propone/aplica un canal de transferencia
    actual sin destino corroborado. Una pregunta hipotética, una transferencia
    previa o la alternativa negada no prueban una instrucción actual.
    """
    pattern = re.compile(
        r"\b(?:mediante transferencia|por transferencia|transferencia (?:a|por medio de|desde)\b|"
        r"(?:aplicando|realizando|efectuar|realizar|hacer) (?:el pago )?(?:mediante|por) transferencia\b)"
    )
    for unit in sentence_evidence(text, segments):
        value = normalize(unit["text"])
        for match in pattern.finditer(value):
            before = value[max(0, match.start()-135):match.start()]
            after = value[match.end():match.end()+90]
            local = value[max(0, match.start()-90):match.end()+45]
            if re.search(r"\b(?:si no (?:tiene|tengo|hay)|no (?:se puede|puedo|debe|es posible|recomiendo)|"
                         r"sin necesidad de|en vez de)\b[^.!?]{0,85}$",before):
                continue
            if re.search(r"\b(?:ya lo habia|ya habia|ayer|el viernes|la semana pasada|"
                         r"me dijeron|me indicaron|hice|realice|fue|era)\b[^.!?]{0,100}$", before):
                continue
            if ("?" in local or "¿" in local) and re.search(
                    r"\b(?:si|quisiera|podria|puedo|es lo mismo|como|se hizo|lo realizo)\b",local):
                continue
            # No tomar preguntas sobre el canal histórico como nueva oferta.
            if re.search(r"\b(?:se regreso|devolvieron|reembolso|reverso)\b",after):
                continue
            return True
    return False
