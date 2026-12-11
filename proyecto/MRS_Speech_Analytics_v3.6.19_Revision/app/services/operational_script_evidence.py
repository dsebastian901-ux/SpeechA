"""Variantes ASR de la presentación del despacho y del comprobante de pago."""
import re

from app.services.conversation_evidence import normalize, sentence_evidence, _role_at


from app.services.conversation_facts import shared_evidence


@shared_evidence
def company_alias_evidence(text, segments=()):
    """Una variante no acredita MRS si no pertenece a la presentación."""
    source = normalize(text)
    sep = r'[.\s_-]*'
    aliases = re.compile(
        rf'\b(?:d{sep}m{sep}r{sep}s|m{sep}i{sep}r{sep}s|'
        rf'm{sep}a{sep}r{sep}s|m{sep}r{sep}c|m{sep}r|me rees)\b')
    found = []
    for match in aliases.finditer(source):
        if _role_at(text, segments, match.start()) in {'TITULAR', 'TERCERO', 'INTERLOCUTOR'}:
            continue
        before = source[max(0, match.start()-140):match.start()]
        after = source[match.end():match.end()+140]
        nearby = before + match.group() + after
        if re.search(r'\b(?:no (?:somos|hablo|hablamos|llamo|trabajo|es)|me dijeron|me dijo|usted dijo)\b[^.!?]{0,100}$', before):
            continue
        company = re.search(r'\b(?:juridico|curidico|corporativo|cooperativo|despacho|consultores?|consultoria|firma de abogados)\b', nearby)
        presentation = re.search(r'\b(?:mi nombre es|me presento|su servidor[ae]?|le saluda|'
                                 r'le hablo|le hablamos|hablamos|hablo|le llamo|le llamamos|'
                                 r'me comunico|nos comunicamos|le marcamos|por parte de)\b', before)
        representation = re.search(r'\ben representacion\b', after)
        direct = re.search(r'\b(?:juridico|curidico|corporativo|cooperativo|despacho|firma de abogados)(?: de)?\s*[,.:]?\s*$', before)
        if not ((presentation and (company or representation)) or direct):
            continue
        found.append({'text': source[max(0, match.start()-100):match.end()+100],
                      'phrase': match.group(), 'method': 'VARIANTE_ASR_EN_PRESENTACION',
                      'speaker_role': _role_at(text, segments, match.start()),
                      'start': None, 'end': None})
    return found


RECEIPT = r'(?:comprobantes?(?!\s+de\s+(?:(?:la|su|el)\s+)?(?:domicilio|linea|telefono|titularidad|propiedad))|tickets?|tickers?|tiquet[ea]?s?|tiques?|capturas?|fichas? de pago|recibos? de (?:su )?pago|(?:fotos?|fotografias?) de (?:su |el )?pago)'


@shared_evidence
def receipt_request_evidence(text, segments=()):
    """Solicitud/expectativa de comprobante y canal se acreditan por separado."""
    source = normalize(text)
    requests, received, channels, pending = [], [], [], []
    explicit_refusal = False
    from app.services.document_request_facts import request_pattern
    request = request_pattern(RECEIPT)
    reporting = re.compile(r'\b(?:reporte|reportar|reportarnos|reportando|reporteme)\b[^.!?]{0,65}'
                           r'\b(?:pagos?|depositos?|abonos?)\b[^.!?]{0,100}\b(?:whatsapp|whats app|guasap|wasap)\b')
    expectation = re.compile(
        rf'\b(?:esper(?:o|amos|aremos|aria|aremos)|(?:estamos|estaremos) esperando|'
        rf'(?:quedamos|quedo|quedaremos|que damos|se quedo) (?:(?:al|el) pendiente[s]? de|a la espera de|en espera de|en espera del|a la espera del|la espera del reporte de)|en espera de)'
        rf'\s+(?:(?:de |la fotografia de |la foto de )?(?:su|sus|el|los|la|las|un|una)\s+)?{RECEIPT}\b')
    units=sentence_evidence(text, segments)
    for index,unit in enumerate(units):
        value = normalize(unit['text'])
        role = unit['speaker_role']
        if role not in {'TITULAR','TERCERO','INTERLOCUTOR'}:
            for match in re.finditer(r'\b(?:whatsapp|whats app|whatsaba|guasap|wasap|guatsap|watsap)\b', value):
                if not re.search(r'\bno (?:tengo|uso|cuento con)\s*$', value[:match.start()]):
                    channels.append(dict(unit, phrase=match.group()))
            if re.search(rf'\b(?:no es necesario|no se requiere|no hace falta|no (?:mande|envie))\b[^.!?]{{0,90}}\b{RECEIPT}\b',value):
                explicit_refusal = True
            for pattern in (request, expectation, reporting, re.compile(rf'\b(?:le (?:voy a )?pedir|le pido|le encargo|necesito|le solicito)\b[^.!?]{{0,110}}\b{RECEIPT}\b')):
                for match in pattern.finditer(value):
                    before = value[max(0,match.start()-80):match.start()]
                    if re.search(r'\b(?:no|nunca)(?: (?:nos|me|lo|la|se|le))?\s*$',before):
                        explicit_refusal = True
                        continue
                    if re.search(r'\bno (?:le )?(?:voy a )?(?:pedir|pido|pedimos|pedire)(?: que)?\b[^.!?]{0,35}$',before):
                        explicit_refusal = True
                        continue
                    if re.search(r'\b(?:no|nunca|no (?:le |lo )?(?:pido|pedimos|pedire que)|'
                                 r'yo|ya|dice que|dijo que|diga que|repita que|si hubiera|si hubiese)\s*$',before):
                        continue
                    if re.search(r'\b(?:no es necesario|no se requiere|no hace falta)\b[^.!?]{0,45}$',before):
                        continue
                    if re.search(r'\bno (?:me |nos |lo )?(?:mande|envie|comparta|haga)\b',match.group()):
                        explicit_refusal = True
                        continue
                    requests.append(dict(unit,phrase=match.group(),method='SOLICITA_O_ESPERA_COMPROBANTE'))
            backwards = re.search(rf'\b{RECEIPT}\b[^.!?]{{0,100}}\b(?:me |nos |lo |la )?(?:envia|manda|comparte|va a compartir)\b',value)
            if backwards and not re.search(r'\b(?:no|nunca|dice que|dijo que|diga que)\s*$',value[:backwards.start()]):
                requests.append(dict(unit,phrase=backwards.group(),method='INDICA_ENVIO_DEL_DOCUMENTO_MENCIONADO'))
            # Una fotografía puede ser del ticket: no confundirla con INE/ARCO.
            photo=re.search(r'\b(?:mande|envie|comparta|compartir(?:me|nos)?|enviar|mandar|enviarnos)\b[^.!?]{0,65}\b(?:foto|fotografia)\b',value)
            if photo and re.search(r'\b(?:pago|deposito|ticket|tiquete|comprobante)\b',value) and not re.search(r'\b(?:ine|identificacion|linea telefonica)\b',value):
                prefix=value[max(0,photo.start()-60):photo.start()]
                from app.services.speech_scope import nonassertive_prefix
                excluded=(nonassertive_prefix(value,photo.start()) or re.search(
                    r'\b(?:no|nunca|yo|ya|dice que|dijo que|diga que)\s*$|'
                    r'\b(?:no (?:(?:me|nos) )?va a|yo voy a)\s*$',prefix))
                if not excluded:
                    requests.append(dict(unit,phrase=photo.group(),method='SOLICITA_FOTOGRAFIA_DE_PAGO'))
            pronoun=re.search(r'\bes importante\b[^.!?]{0,40}\b(?:los|lo|las|la) '
                r'(?:(?:pueda|puedas|podais|puedan) )?(?:reportar|enviar|mandar)\b',value)
            antecedents=units[max(0,index-2):index]
            if pronoun and any(re.search(r'\b'+RECEIPT+r'\b',normalize(u['text']))for u in antecedents):
                before=value[:pronoun.start()]
                if not re.search(r'\b(?:no|nunca|dice que|dijo que|diga que)\s*$',before):
                    requests.append(dict(unit,phrase=pronoun.group(),method='SOLICITA_DOCUMENTO_DE_PAGO_MENCIONADO_EN_DOS_FRASES_PREVIAS'))
        if role not in {'TITULAR','TERCERO','INTERLOCUTOR'}:
            uncertain = re.search(rf'\b(?:a este|al) whatsapp\b[^.!?]{{0,45}}\b(?:mas a llegar|hace llegar)\b[^.!?]{{0,40}}\b{RECEIPT}\b',value)
            if uncertain:
                pending.append(dict(unit,phrase=uncertain.group(),method='POSIBLE_SOLICITUD_ASR_REQUIERE_AUDIO'))
            # Un recordatorio del documento sin acción de envío inteligible
            # no prueba ni la solicitud completa ni su omisión. La petición
            # clara, si existe en otra frase, sigue resolviendo esta duda.
            reminder=re.search(rf'\brecuerd(?:e|a|en|an)\b[^.!?]{{0,40}}\b{RECEIPT}\b',value)
            if reminder:
                from app.services.speech_scope import nonassertive_prefix
                if not nonassertive_prefix(value,reminder.start()):
                    pending.append(dict(unit,phrase=reminder.group(),method='RECORDATORIO_SIN_ACCION_DE_ENVIO_INTELIGIBLE'))
        # Acredita que se reportó el envío; no certifica recepción ni pago bancario.
        for match in re.finditer(rf'\bya (?:nos |lo |les |los |las |le |se lo )?(?:mande|envie|mando|envio|comparti|compartio|pase|pasamos)\b[^.!?]{{0,55}}\b(?:{RECEIPT}|fotografia)\b',value):
            if re.search(r'\b(?:no|nunca|diga que|repita que)\s*$',value[:match.start()]):continue
            if re.search(r'\bhace (?:dos|tres|cuatro|cinco|\d+) anos\b',value):continue
            received.append(dict(unit,phrase=match.group(),method='ENVIO_REPORTADO_EN_CONVERSACION'))
    # The same accredited document predicate feeds both followup and the
    # financial receipt requirement. Withdrawal/channel guards below still apply.
    from app.services.document_request_facts import document_requests
    for fact in document_requests(text, segments, RECEIPT):
        if fact.get('method') == 'NEURAL_DEPENDENCY_LOCAL_SOURCE_BOUND':
            if not any(normalize(fact['phrase']) == normalize(r['phrase']) for r in requests):
                requests.append(fact)
    # La instrucción vigente prevalece sobre una petición retirada después.
    # Conservar las peticiones retiradas para auditoría, sin darles puntos.
    withdrawals=[];cursor=0
    for unit in units:
        value=normalize(unit['text']);position=source.find(value,cursor)
        if position<0:continue
        cursor=position+len(value)
        if unit['speaker_role'] in {'TITULAR','TERCERO','INTERLOCUTOR'}:continue
        for match in re.finditer(r'\b(?:no hace falta|no es necesario|no se requiere|no (?:le |les )?(?:voy a |vamos a )?(?:pedir|pido|pedimos)|no (?:me |nos )?(?:mande|envie))\b[^.!?;]{0,90}\b'+RECEIPT+r'\b',value):
            from app.services.speech_scope import nonassertive_prefix
            if not nonassertive_prefix(value,match.start()):
                withdrawals.append(dict(unit,phrase=match.group(),position=position+match.end()))
    withdrawn=[]
    if withdrawals:
        explicit_refusal=True;last=max(e['position'] for e in withdrawals)
        active=[]
        for request in requests:
            unit_start=source.find(normalize(request['text']))
            phrase_start=normalize(request['text']).find(normalize(request['phrase']))
            if unit_start+max(0,phrase_start)<last:withdrawn.append(request)
            else:active.append(request)
        requests=active
    # Consultar si ya lo envió y recibir una respuesta afirmativa es seguimiento,
    # no una solicitud deformada. No certifica recepción bancaria del documento.
    past_question=re.compile(r'\b(?:ya )?(?:mando|envio|mandaste|enviaste) (?:el |su )?'+RECEIPT+r'[^?!.]{0,90}\?\s*(?P<answer>si|ya lo mande|ya lo envie)\b')
    for match in past_question.finditer(source):
        from app.services.conversation_evidence import _role_at
        if _role_at(text,segments,match.start('answer'))=='GESTOR':continue
        if re.search(r'\b(?:no|dice que|dijo que|diga que)\s*$',source[max(0,match.start()-60):match.start()]):continue
        if re.match(r'\s*\?',source[match.end():]):continue
        received.append({'text':match.group(),'method':'ENVIO_REPORTADO_EN_RESPUESTA_DE_SEGUIMIENTO','human_verified':False})
    # El lector anterior reconocía un comprobante próximo a WhatsApp. Si ASR
    # conserva ambos pero perdió la petición, no convertir esa duda en omisión.
    # Tampoco certificar cumplimiento: queda pendiente de cotejo del audio.
    if not requests and not received and not pending and channels and not explicit_refusal:
        for unit in sentence_evidence(text, segments):
            if re.search(rf'\b{RECEIPT}\b',normalize(unit['text'])):
                pending.append(dict(unit,method='COMPROBANTE_Y_CANAL_SIN_PETICION_CLARA'))
                break
    # Contextual attribution is limited to this request/answer pair. It does
    # not turn anonymous ASR segments into an acoustically identified agent.
    from app.services.payment_lifecycle import frames,FIRM
    dialog=frames(text,segments)
    for item in requests:
        if item['speaker_role']!='NO DETERMINADO':continue
        for index,row in enumerate(dialog[:-1]):
            if normalize(item['phrase'])not in row['text']:continue
            reply=dialog[index+1]
            nearby=source[max(0,row['start']-220):row['end']]
            if (reply['role']not in {'GESTOR'} and FIRM.match(reply['text'])
                    and re.search(r'\b(?:nos|me)\b',row['text'])
                    and re.search(r'\b(?:whatsapp|numero|sistema)\b',nearby)
                    and not re.search(r'\b(?:no|no puedo|yo creo|si puedo|dice que|dijo que)\b',reply['text'])):
                item['contextual_request_attribution']=True
                item['attribution_method']='SOLICITUD_LOCAL_DE_ENVIO_Y_RESPUESTA_DIRECTA'
    return {'requested':bool(requests),'reported_sent':bool(received),
            'channel':'WHATSAPP' if channels else 'NO CONFIRMADO',
            'request_evidence':requests,'withdrawn_request_evidence':withdrawn,'withdrawal_evidence':withdrawals,'reported_sent_evidence':received,'channel_evidence':channels,
            'review_required':bool(pending) and not requests and not received,'uncertain_request_evidence':pending}


def remaining_payment_proposals(text, segments=()):
    """No eximir una propuesta vigente del restante por un pago ya reportado."""
    source=normalize(text);cursor=0;found=[]
    for unit in sentence_evidence(text,segments):
        value=normalize(unit['text']);position=source.find(value,cursor)
        if position<0:continue
        cursor=position+len(value)
        if unit['speaker_role'] in {'TITULAR','TERCERO','INTERLOCUTOR'}:continue
        calendar=re.search(r'\b(?:quedaria|quedarian|restaria|restarian) (?:el )?dia \d{1,2}\b'
            r'[^.!?]{0,45}\bpor (?:\d[\d.,]*|mil)\b[^.!?]{0,45}\by (?:el )?dia \d{1,2}\b'
            r'[^.!?]{0,45}\b(?:mismo monto|misma cantidad|por \d)',value)
        if calendar and not re.search(r'\b(?:dice que|dijo que|me dijeron que|por ejemplo|no es cierto que)\b',value[:calendar.start()]):
            found.append(dict(unit,phrase=calendar.group(),method='CALENDARIO_RESTANTE_REQUIERE_VALIDAR_TERMINOS'))
            continue
        match=re.search(r'\b(?:puede|podria|podemos) confirmar (?:ese|este|el|su) pago\b'
                        r'[^.!?]{0,60}\b(?:el dia|para el|hoy|manana)\b',value)
        if not match:
            match=re.search(r'\b(?:ese|este|el|su) pago (?:lo )?(?:puede|podria|debe) '
                            r'(?:realizar|hacer|aplicar)\b[^.!?]{0,75}'
                            r'\b(?:hoy|manana|el (?:dia )?\d{1,2}|para el)\b',value)
        if not match:continue
        before=source[max(0,position-200):position]
        after=source[cursor:cursor+180]
        if re.search(r'\b(?:no|dice que|dijo que|repita que)\s*$',value[:match.start()]):continue
        if not re.search(r'\b(?:otra propuesta|otro pago|pago restante|pagar (?:el )?restante|restante que|le queda (?:un |el )?pago)\b',before+value+after):continue
        found.append(dict(unit,phrase=match.group(),method='PROPUESTA_DE_RESTANTE_REQUIERE_ACEPTACION'))
    return found
