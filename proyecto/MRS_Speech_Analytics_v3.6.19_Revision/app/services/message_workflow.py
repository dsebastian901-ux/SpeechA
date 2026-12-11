"""Recepción y contacto como hechos ordenados, sin reconstruir voces o números."""
import re
from app.services.conversation_evidence import normalize, _role_at
from app.services.message_contact_evidence import _outside_question, BAD_PREFIX


from app.services.conversation_facts import shared_evidence


@shared_evidence
def absent_message_offer_events(text, segments=()):
    """One fact shared by contact identity and message reception.

    An accepted offer to relay words when somebody returns identifies an
    intermediary, not a family relationship. It does not certify a phone.
    """
    from app.services.payment_lifecycle import frames, FIRM
    from app.services.speech_scope import nonassertive_prefix
    rows = frames(text, segments); events = []
    for question, reply in zip(rows, rows[1:]):
        if question['role'] in {'TITULAR', 'INTERLOCUTOR', 'TERCERO'} or reply['role'] in {'GESTOR', 'TITULAR'}:
            continue
        q = question['text']; answer = reply['text']
        offer = re.search(r'\b(?:dejar(?:le)?|dar(?:le)?)\b[^.!?]{0,70}\b(?:recado|mensaje)\b', q)
        if not offer or nonassertive_prefix(q, offer.start()):continue
        target = re.search(r'\b(?:cuando|en cuanto)\b[^.!?]{0,45}\b(?:se encuentre|llegue|regrese|vuelva|lo vea|la vea)\b'
            r'[^.!?]{0,65}\b(?:proporcionar|proporcione|pasar|pase|entregar|entregue|comentar|comente|avisar|avise)\b', q)
        if not target or not FIRM.match(answer) or '?' in answer:continue
        if re.search(r'\b(?:pero no|no puedo|no quiero|no voy a|si puedo|si tengo tiempo)\b', answer):continue
        events.append({'text': q+' '+answer, 'position': reply['start'],
            'normalized_end': reply['end'], 'answer': answer,
            'method': 'RECEPCION_DE_RECADO_PARA_AUSENTE', 'speaker_role': reply['role'],
            'contextual_role': 'TERCERO', 'attribution_source': 'ACCEPTED_RELAY_FOR_ABSENT_PERSON',
            'source_start': question['start'], 'human_verified': False,
            'acoustic_voice_identified': False, 'contact_digits_verified': False})
    from app.services.local_semantic_facts import evidence, grounded
    semantic = evidence(text, segments)['facts']
    for offer in semantic:
        if (offer['kind'] != 'MESSAGE_OFFER' or not offer['admissible_positive']
                or not grounded(offer, text, segments)
                or offer['speaker_role'] in {'TITULAR', 'INTERLOCUTOR', 'TERCERO'}):
            continue
        # Link only an adjacent reply about relaying words to an absent target.
        if not re.search(r'\b(?:cuando|en cuanto)\b[^.!?]{0,65}\b(?:regrese|llegue|vuelva|lo vea|la vea)\b', offer['text']):
            continue
        for row, reply in zip(rows, rows[1:]):
            if not (row['start'] <= offer['position'] < row['end']):continue
            if reply['role'] in {'GESTOR', 'TITULAR'}:continue
            acceptance = next((f for f in semantic if f['kind']=='MESSAGE_ACCEPTANCE'
                and f['admissible_positive'] and grounded(f,text,segments)
                and reply['start']<=f['position']<reply['end']), None)
            if not acceptance and (not FIRM.match(reply['text']) or '?' in reply['text']):continue
            if re.search(r'\b(?:no puedo|no quiero|no voy a|si puedo|si tengo tiempo)\b',reply['text']):continue
            if any(e['position']==reply['start'] for e in events):continue
            events.append({'text':row['text']+' '+reply['text'], 'position':reply['start'],
                'normalized_end':reply['end'], 'answer':reply['text'], 'source_start':row['start'],
                'method':'DEPENDENCY_LINKED_ABSENT_MESSAGE_ACCEPTANCE', 'speaker_role':reply['role'],
                'contextual_role':'TERCERO', 'attribution_source':'ACCEPTED_RELAY_FOR_ABSENT_PERSON',
                'human_verified':False, 'acoustic_voice_identified':False, 'contact_digits_verified':False})
    return events


@shared_evidence
def receipt_events(text, segments=()):
    source=normalize(text);events=[]
    patterns=[
        r'\b(?P<answer>(?:claro[.!]\s*)?si[, ]+diga(?:me|nme))[.!]\s*(?:es (?:el )?)?(?=cincuenta|\d{2})',
        r'\bquedamos al pendiente (?:de )?que le pase el recado[^.!?]{0,25}[.!]\s*(?P<answer>claro[, ]+claro que si|claro que si|si[, ]+claro)\b',
        r'\ble (?:puedo|podria|podre|pudiera) dejar (?:un |el )?numero (?:de contacto|telefonico)[^.!?]{0,160}[.?]\s*(?P<answer>si(?:[, ]+claro)?|claro(?: que si)?|diga(?:me|nme))\b',
        r'\b(?:tiene|tendra|tendria|tienes) (?:usted )?(?:donde|con que) (?:anotar|apuntar|tomar nota)[^.!?]{0,65}[?]\s*(?P<answer>(?:si[, ]+)?(?:claro(?: que si)?|diga(?:me|nme)|a ver[, ]+diga(?:me|nme)|si))\b',
        r'\b(?:puedo|podria|podre|pudiera) dejar(?:le|lo)? (?:con usted )?(?:un |el )?(?:recado|mensaje)[^.!?]{0,80}[?]\s*(?P<answer>(?:si[, ]+)?(?:diga(?:me|nme)|claro(?: que si)?|si|de acuerdo))\b',
        r'\b(?P<answer>(?:si[, ]+)?(?:yo le (?:comento|aviso)(?=\s*(?:[,!.]|$|cuando (?:lo|la) vea|en cuanto (?:lo|la) vea))|(?:yo )?le paso (?:el |su )?(?:recado|mensaje|numero)|lo tengo anotado|ya lo anote|ya tome (?:el |su )?numero))\b',
    ]
    for pattern in patterns:
        for match in re.finditer(pattern,source):
            pos=match.start('answer');end=match.end('answer')
            if 'cincuenta' in pattern and not re.search(r'\b(?:anot\w*|numero telefonico|telefono)\b',source[max(0,match.start()-160):match.start()]):continue
            if 'anotar|apuntar|tomar nota' in pattern and not re.search(r'\b(?:recado|mensaje|se comunique|comunicarse|contacto)\b',source[max(0,match.start()-500):match.end()+500]):continue
            if _role_at(text,segments,pos)in{'GESTOR','TITULAR'}:continue
            if not _outside_question(source,pos,end)or BAD_PREFIX.search(source[max(0,match.start()-70):match.start()]):continue
            tail=source[end:end+90]
            if re.match(r'\s*\?',tail)or re.search(r'^\s*[, ]*(?:pero no|no puedo|no quiero|si tengo tiempo)\b',tail):continue
            # «Sí, a ese número que se comunique» continúa instrucciones del
            # gestor. No equivale a una respuesta de recepción.
            if re.match(r'[, ]*(?:a ese numero|hablo|hablamos|me presento|mi nombre|le reitero)\b',tail):continue
            events.append({'text':match.group(),'position':pos,'normalized_end':end,
                'method':'RECEPCION_LOCAL_DEL_MENSAJE','speaker_role':_role_at(text,segments,pos),
                'start':None,'end':None,'human_verified':False,'contact_digits_verified':False})
    # The recipient can initiate reception by asking for the contact to tell
    # the absent cardholder. Conditional future relay does not revoke receipt.
    from app.services.message_dialogue_evidence import callback_available
    pattern=re.compile(r'\b(?P<answer>(?:si quiere )?den?me (?:el |su )?numero\b[^.!?]{0,170}\b(?:yo tengo que comunicar|decirle este problema|para (?:avisarle|pasarselo|decirselo)))')
    if callback_available(text,segments):
        for match in pattern.finditer(source):
            if _role_at(text,segments,match.start())in{'GESTOR','TITULAR'}or BAD_PREFIX.search(source[max(0,match.start()-70):match.start()]):continue
            events.append({'text':match.group(),'position':match.start(),'normalized_end':match.end(),
                'method':'RECEPCION_INICIADA_POR_TERCERO_CON_RETORNO_DISPONIBLE','speaker_role':'CONTEXTO_TERCERO',
                'human_verified':False,'acoustic_voice_identified':False,'contact_digits_verified':False})
    return events


def directed_notification(text,segments=()):
    """Aviso dirigido al ausente con retorno para negociar, no autopresentación."""
    source=normalize(text);found=[]
    pattern=re.compile(r'\ble puede (?:mencionar|comentar|indicar)\b[^.!?]{0,250}')
    from app.services.message_dialogue_evidence import callback_available
    if not callback_available(text,segments):return found
    for match in pattern.finditer(source):
        if _role_at(text,segments,match.start())in{'TITULAR','TERCERO','INTERLOCUTOR'}:continue
        if BAD_PREFIX.search(source[max(0,match.start()-70):match.start()]):continue
        if not re.search(r'\b(?:familiar|el senor|la senora|su hermano|su hermana)\b',match.group()):continue
        if not re.search(r'\b(?:nos estamos comunicando|hablamos|se comunica)\b',match.group()):continue
        tail=source[match.end():]
        if not re.search(r'\b(?:conciliacion de pago|negociar|negociacion|llegar a un acuerdo)\b',tail):continue
        found.append({'text':match.group(),'method':'AVISO_DIRIGIDO_CON_CONTACTO_PARA_NEGOCIAR','human_verified':False})
    return found


def workflow_validation(text,segments,assessment,body,refusal,delivery,human=None,context_audio=None):
    from app.services.message_dialogue_evidence import callback_available,existing_callback_confirmation
    source=normalize(text);events=[]
    for evidence in assessment.get('acceptance',[]):
        fragment=normalize(evidence.get('text',''));position=evidence.get('position')
        if position is None:position=source.find(fragment)if fragment else-1
        if position>=0:events.append(dict(evidence,position=position,kind='RECEPTION'))
    human=human or{}
    context_audio=context_audio or {}
    supplied=bool(callback_available(text,segments)or(context_audio.get('valid')and context_audio.get('callback')))
    known=existing_callback_confirmation(text,segments)
    valid=bool(assessment.get('acceptance') and body and supplied and not refusal.get('confirmed'))
    if (human.get('valid')and human.get('message_delivered')and human.get('callback_delivered')
            and not refusal.get('confirmed')):
        valid=True
    # Una negativa temporal a anotar no invalida recepción posterior y
    # contacto efectivamente disponible. Una negativa final sí prevalece.
    if delivery.get('review_required'):
        valid=False
        if events and supplied and body and not refusal.get('confirmed'):
            last=max(e['position']for e in events)
            negatives=list(re.finditer(r'\bno (?:puedo anotar|tengo (?:donde|con que) anotar)\b',source))
            if negatives and last>negatives[-1].end():valid=True
    return {'complete':valid,'recipient_accepted':bool(assessment.get('acceptance')),
        'message_received':bool(assessment.get('acceptance') and body and not refusal.get('confirmed')),
        'directed_body':bool(body),'callback_available':supplied,
        'previous_contact_confirmed':bool(known),'final_refusal':bool(refusal.get('confirmed')),
        'events':sorted(events,key=lambda e:e['position']),
        'method':'HECHOS_ORDENADOS_DE_RECEPCION_Y_CONTACTO','human_verified':bool(human.get('valid')),
        'human_delivery_conflicts_with_final_refusal':bool(human.get('valid')and human.get('message_delivered')and refusal.get('confirmed')),
        'conditional_relay_does_not_cancel_receipt':True}
