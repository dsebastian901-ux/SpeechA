"""Hechos locales de interlocución; no asigna voces por alternancia ni por Excel."""
import re
from app.services.conversation_evidence import normalize, sentence_evidence, _role_at, KIN
from app.services.message_contact_evidence import _outside_question

QUOTED = re.compile(r'\b(?:dice que|dijo que|diga que|repita que|por ejemplo|si fuera|si fuese|si tuviera|no es cierto que)\b[^.!?]{0,55}$')
RELATION = r'(?:(?:lo |la )?conoce(?: a)? (?:usted )?[^?!.]{2,85}|con quien (?:tengo|tuve) (?:el )?gusto[^?!.]{0,80}|que (?:parentesco|parentezco|parantesco|aparentesco|relacion)\b[^?!.]{0,110}|que es (?:usted|de usted)\b[^?!.]{0,90}|(?:usted(?: es)?|es usted|conocid[oa])[^?!.]{0,55}\b(?:familiar|conocid[oa]|amig[oa]|familia)\b[^?!.]{0,60})'
CONTACT = r'(?:amig[oa]|conocid[oa]|vecin[oa])'


def _recipient(source, text, segments, start, end):
    return (_role_at(text,segments,start)not in{'GESTOR','TITULAR'}
        and _outside_question(source,start,end)
        and not QUOTED.search(source[max(0,start-90):start]))


def _record(source, match, text, segments, method, field='answer', phrase=None):
    return {'text':match.group(),'phrase':phrase or match[field], 'speaker_role':_role_at(text,segments,match.start(field)),
            'start':None,'end':None,'human_verified':False,'method':method}


def contact_dialogue_evidence(text, segments=()):
    source=normalize(text);result={'family':[],'third_party_relationships':[],'work_relationships':[],'acceptance':[]}
    answer=r'(?:(?:no|si|ah|este)[, ]+){0,2}(?:(?:yo )?(?:soy|es|somos|era) )?(?:(?:un|una|su|mi) )?(?:su)?'
    pattern=re.compile(r'\b'+RELATION+r'[?.]\s*(?P<answer>'+answer+r'(?P<kin>'+KIN+r'|familia(?:r)?))\b')
    for m in pattern.finditer(source):
        if _recipient(source,text,segments,m.start('answer'),m.end('answer')):
            if re.search(r'\bno (?:soy|es|somos|era)\b',m['answer']):continue
            result['family'].append(_record(source,m,text,segments,'PARENTESCO_EN_RESPUESTA_LOCAL',phrase=m['kin']))
    who=re.compile(r'\bquien es usted(?:[, ]+perdon)?\?\s*(?P<answer>(?:soy (?:su )?)?familiar)\b')
    for m in who.finditer(source):
        if _recipient(source,text,segments,m.start('answer'),m.end('answer')):
            result['family'].append(_record(source,m,text,segments,'FAMILIAR_DECLARADO_AL_IDENTIFICAR_AL_RECEPTOR',phrase='familiar'))
    # Declaración de parentesco en respuesta personal, también tras preguntar
    # si es mayor de edad. No tomar una conjetura del gestor como respuesta.
    direct_answer=re.compile(r'\b(?P<answer>si[, ]+(?P<kin>'+KIN+r') (?:de (?:el|ella)|suy[oa]))\b')
    for m in direct_answer.finditer(source):
        if _recipient(source,text,segments,m.start('answer'),m.end('answer')):
            result['family'].append(_record(source,m,text,segments,'PARENTESCO_DECLARADO_EN_RESPUESTA',phrase=m['kin']))
    # «Soy hija» y «habla su esposo» son autoidentificación de un tercero.
    direct=re.compile(r'\b(?P<answer>(?:(?:yo )?soy (?:su )?|(?:le )?habl[ao] su |no[, ]+es su )(?P<kin>'+KIN+r'))\b')
    for m in direct.finditer(source):
        if not _recipient(source,text,segments,m.start(),m.end()):continue
        from app.services.speech_scope import personal_family_background
        if personal_family_background(source,m.start(),m.end()):continue
        if re.search(r'\b(?:no|nunca|no es|no soy)\s*$',source[max(0,m.start()-50):m.start()]):continue
        result['family'].append(_record(source,m,text,segments,'AUTOIDENTIFICACION_FAMILIAR',phrase=m['kin']))
    patterns=[
        re.compile(r'\b'+RELATION+r'[?.]\s*(?P<answer>'+answer+CONTACT+r')\b'),
        re.compile(r'\b(?P<answer>no[, ]+con su '+CONTACT+r')\b'),
        re.compile(r'\b(?:es (?:usted )?(?:su )?'+CONTACT+r'|(?:usted )?(?:lo|la|le) conoce(?:s)?)\?\s*(?P<answer>si|asi es|correcto)\b'),
    ]
    patterns.append(re.compile(r'\b(?:amig[oa][, ]+conocid[oa]|conocid[oa][, ]+amig[oa])\s*[?.]\s*(?P<answer>(?:si[, ]+)?(?:amig[oa]|conocid[oa]))\b'))
    for p in patterns:
        for m in p.finditer(source):
            if not _recipient(source,text,segments,m.start('answer'),m.end('answer')):continue
            if re.search(r'\bno (?:soy|es|somos)\b',m['answer']):continue
            if re.search(r'\bno\s*$',source[max(0,m.start()-25):m.start()]):continue
            result['third_party_relationships'].append(_record(source,m,text,segments,'CONOCIMIENTO_AFIRMATIVO_EN_DIALOGO'))
    result['third_party_relationships'].extend(short_connection_answers(text,segments))
    for unit in sentence_evidence(text,segments):
        if unit['speaker_role']in{'GESTOR','TITULAR'}:continue
        value=normalize(unit['text'])
        if re.search(r'\b(?:ya no trabaja|ya no trabajo) con nosotros\b|\bya no trabaja conmigo\b|\bera (?:un |mi )companero del trabajo\b',value) and '?'not in value:
            result['work_relationships'].append(dict(unit,phrase='ya no trabaja con nosotros',method='CONTACTO_LABORAL_REPORTADO',human_verified=False))
        if re.search(r'\b(?:fue mi vecin[oa]|era mi pareja|eramos esposos|somos vecin[oa]s)\b',value)and '?'not in value:
            result['third_party_relationships'].append(dict(unit,phrase=value,method='VINCULO_CONOCIDO_REPORTADO',human_verified=False))
    work=re.compile(r'\b'+RELATION+r'[?.]\s*(?P<answer>(?:(?:yo )?soy (?:su |una? )?)?(?:compan(?:ero|era|ia) de(?:l)? trabajo|companero de la chamba))\b')
    for m in work.finditer(source):
        if _recipient(source,text,segments,m.start('answer'),m.end('answer')):
            result['work_relationships'].append(_record(source,m,text,segments,'RESPUESTA_LABORAL_LOCAL'))
    # Una pregunta familiar respondida con sí acredita ese parentesco concreto.
    confirm=re.compile(r'\b(?:usted )?es (?:usted )?(?:su )?(?P<kin>'+KIN+r') (?:de [^?!.]{2,70})?\?\s*(?P<answer>si|asi es|correcto)\b')
    for m in confirm.finditer(source):
        if _recipient(source,text,segments,m.start('answer'),m.end('answer')):
            result['family'].append(_record(source,m,text,segments,'PARENTESCO_ESPECIFICO_CONFIRMADO',phrase=m['kin']))
    # Preparación y recepción reales del mensaje, independientes de parentesco.
    offer=re.compile(r'\b(?:puedo|podria|podre|pudiera|permitiria) (?:dejar(?:le|lo|selo)?|dar(?:le|lo)?) '
        r'(?:con usted (?:un |el )?(?:recado|mensaje)|(?:un |el )?(?:recado|mensaje)(?: con usted)?)'
        r'[^?!.]{0,80}[?.]\s*(?P<answer>(?:a ver[, ]+)?(?:si[, ]+)?(?:digame(?: usted)?|diganme|claro[, ]+digamos|claro|si|aja))\b')
    for m in offer.finditer(source):
        if not _recipient(source,text,segments,m.start('answer'),m.end('answer')):continue
        if re.search(r'\b(?:no|dice que|dijo que|diga que)(?: le)?\s*$',source[max(0,m.start()-60):m.start()]):continue
        if re.search(r'\b(?:pero no|no puedo|no quiero|si tengo tiempo)\b',source[m.end():m.end()+60]):continue
        result['acceptance'].append(_record(source,m,text,segments,'ACEPTACION_LOCAL_DE_OFERTA_DE_RECADO'))
    from app.services.message_dialogue_evidence import callback_available
    if callback_available(text,segments):
        for unit in sentence_evidence(text,segments):
            if unit['speaker_role']in{'GESTOR','TITULAR'}:continue
            value=normalize(unit['text'])
            if re.fullmatch(r'(?:(?:ah|ok|si|bueno)[, ]+){0,2}(?:le (?:doy|paso|comento|aviso) (?:el |su )?(?:numero|recado)|yo le (?:comento|aviso)|pasame la razon|voy a capturar)[.!]?',value):
                result['acceptance'].append(dict(unit,method='RECEPTOR_CONFIRMA_AVISO_O_CAPTURA',human_verified=False))
    relay=declared_intermediary(text,segments)
    if relay.get('recipient_accepted'):
        result['acceptance'].append({'text':relay['evidence'],
            'phrase':relay['answer'],'position':relay['position'],
            'method':'PIDE_RECADO_TRAS_CONFIRMAR_CONTACTO_CON_EL_AUSENTE',
            'speaker_role':relay['speaker_role'],'start':None,'end':None,'human_verified':False})
    return result


from app.services.conversation_facts import shared_evidence


@shared_evidence
def short_connection_answers(text,segments=()):
    """Resolve a short followup to a relationship question, not a lone yes.

    «Parentesco con el titular? Ninguno. Conocido? Sí» establishes a known
    intermediary, not an unknown debtor or holder. It supplies no acoustic
    identity, kinship, message acceptance or financial permission.
    """
    from app.services.payment_lifecycle import frames
    source=normalize(text);found=[]
    if not re.search(r'\b(?:conocid[oa]|amig[oa]|vecin[oa])\s*[?.]',source):return found
    rows=frames(text,segments)
    for i,question in enumerate(rows[:-1]):
        q=question['text'].lstrip('¿ ').rstrip('? .')
        if not re.fullmatch(r'(?:(?:es (?:usted )?|usted es )(?:su )?)?(?:conocid[oa]|amig[oa]|vecin[oa])',q):continue
        previous=[r for r in rows[max(0,i-2):i]if '?'in r['text']or r['text'].startswith('¿')]
        if not previous or not re.search(r'\b(?:parentesco|parentezco|que es (?:usted|de usted)|familiar)\b',previous[-1]['text']):continue
        if question['role']in{'TITULAR','TERCERO','INTERLOCUTOR'}:continue
        before=source[:question['start']]
        if re.search(r'\b(?:soy yo|ella habla|el habla|soy (?:el|la) titular)\b',before):continue
        if QUOTED.search(before[-90:]):continue
        reply=rows[i+1];answer=reply['text'].rstrip(' .!')
        if reply['role']in{'GESTOR','TITULAR'}or not re.fullmatch(r'(?:si|asi es|correcto|claro(?: que si)?)',answer):continue
        if re.search(r'\b(?:se lo comunico|ya se lo paso|le paso al titular|ahora habla (?:el|la) titular)\b',source[reply['end']:]):continue
        found.append({'text':previous[-1]['text']+' '+question['text']+' '+reply['text'],
            'phrase':q,'speaker_role':reply['role'],'position':reply['start'],
            'start':None,'end':None,'method':'VINCULO_CONOCIDO_EN_RESPUESTA_ABREVIADA',
            'human_verified':False,'acoustic_voice_identified':False})
    return found


def expanded_unknown_response(text,segments=()):
    source=normalize(text);none={'confirmed':False,'method':'SIN_DESCONOCIMIENTO_ADICIONAL','evidence':''}
    related=contact_dialogue_evidence(text,segments)
    if any(related[k]for k in ['family','third_party_relationships','work_relationships']):return none
    patterns=[
        re.compile(r'\b(?:conocid[oa]|amig[oa])[, ]+(?:amig[oa][, ]+)?familia(?:r|s)?\b[^?!.]{0,100}[?.]\s*(?P<answer>(?:pues[, ]+)?no)\b'),
        re.compile(r'\b(?:algun |es algun )?(?:amigo|conocido|familiar|vecino)[^?!.]{0,75}\b(?:familiar|conocido|vecino)\b[^?!.]{0,80}\?\s*(?P<answer>(?:pues[, ]+)?no)\b'),
        re.compile(r'\b(?P<answer>(?:yo )?no (?:tengo conocido|conozco (?:a )?(?:esa persona|ese individuo|el nombre)|soy la persona que (?:buscan|estan buscando)))\b'),
    ]
    for p in patterns:
        for m in p.finditer(source):
            if re.match(r'[, ]*(?:esto|este|es|soy|somos|estoy|trabaja|pero|tampoco)\b',source[m.end():m.end()+45]):continue
            if _recipient(source,text,segments,m.start('answer'),m.end('answer'))and not re.search(r'\b(?:no|dice que|diga que)\s*$',source[max(0,m.start()-50):m.start()]):
                return {'confirmed':True,'method':'NEGATIVA_EXPLICITA_EN_CONTEXTO_DE_CONTACTO','evidence':m.group(),'human_verified':False}
    # Número equivocado + adquisición/antigüedad propia y sin vínculo declarado.
    wrong=re.search(r'\b(?P<answer>(?:no[, ]+)?(?:esta|estas|se ha|se) equivocad[oa])\b',source)
    if wrong and _recipient(source,text,segments,wrong.start(),wrong.end()):
        if re.search(r'\b(?:compre|comprar|adquiri|adquirir|mi linea|con (?:este|el|mi|la) (?:numero|linea)|este numero (?:lo tengo|ya no))\b',source):
            return {'confirmed':True,'method':'NUMERO_EQUIVOCADO_Y_LINEA_PROPIA','evidence':wrong.group(),'human_verified':False}
    return none


def declared_intermediary(text,segments=()):
    """Respuesta al nombre solicitado; la pregunta posterior no borra la ausencia."""
    source=normalize(text);none={'confirmed':False,'method':'SIN_RESPUESTA_INTERMEDIARIA','evidence':''}
    from app.services.management_subject_evidence import management_subject
    subject=management_subject(text,segments)
    if subject['confirmed']:return subject
    from app.services.message_workflow import absent_message_offer_events
    for event in absent_message_offer_events(text, segments):
        if re.search(r'\b(?:se lo comunico|le paso al titular|ahora habla (?:el|la) titular)\b', source[event['normalized_end']:]):
            continue
        return {'confirmed':True, 'method':event['method'], 'evidence':event['text'],
            'recipient_accepted':True, 'answer':event['answer'], 'position':event['position'],
            'speaker_role':event['speaker_role'], 'human_verified':False}
    # Confirmar el nombre del receptor al cerrar un recado no identifica al
    # titular. La intermediación se prueba por el diálogo, no por el Excel.
    relay_queries=[
        r'\b(?:tiene|tendra|tendria|mantiene) (?:usted )?(?:algun )?contacto con (?:el|ella)\b[^?!.]{0,95}\b(?:recado|mensaje)\b[^?!.]{0,35}',
        r'\b(?:pero )?(?:si[, ]+)?conoce (?:a )?[^?!.]{2,95}\bpara (?:poder )?dejar(?:le)? (?:un |el )?(?:recado|mensaje)\b[^?!.]{0,30}',
    ]
    for query in relay_queries:
        pattern=re.compile(query+r'[?.]\s*(?:eh[, .]+)?(?P<answer>si(?:[, ]+diga(?:me|nme))?|asi es|correcto|claro(?: que si)?(?:[, ]+diga(?:me|nme))?)\b')
        for match in pattern.finditer(source):
            if not _recipient(source,text,segments,match.start('answer'),match.end('answer')):continue
            before=source[max(0,match.start()-90):match.start()]
            if QUOTED.search(before)or re.search(r'\b(?:no|no se si)\s*$',before):continue
            tail=source[match.end():]
            if re.search(r'\b(?:se lo comunico|le paso al titular|ahora habla (?:el|la) titular)\b',tail):continue
            return {'confirmed':True,'method':'CONTACTO_EXPLICITO_PARA_ENTREGAR_RECADO',
                    'evidence':match.group(),'human_verified':False,
                    'recipient_accepted':bool(re.search(r'\bdiga(?:me|nme)\b',match['answer'])),
                    'answer':match['answer'],'position':match.start('answer'),
                    'speaker_role':_role_at(text,segments,match.start('answer'))}
    directed=re.compile(r'\ble puede (?:mencionar|comentar|indicar|avisar|decir)\b[^.!?]{0,160}'
                        r'\b(?:se comunique con nosotros|nos (?:llame|marque)|se ponga en contacto con nosotros)\b')
    from app.services.contextual_identity_evidence import OWN_ACCOUNT
    own_statement=any(OWN_ACCOUNT.search(normalize(unit['text'])) and '?'not in unit['text']
                      and unit['speaker_role']not in{'GESTOR','TERCERO'}
                      for unit in sentence_evidence(text,segments))
    if not own_statement:
        for match in directed.finditer(source):
            if _role_at(text,segments,match.start())in{'TITULAR','TERCERO','INTERLOCUTOR'}:continue
            if not _outside_question(source,match.start(),match.end()):continue
            before=source[max(0,match.start()-90):match.start()]
            if QUOTED.search(before)or re.search(r'\bno\s*$',before):continue
            if re.search(r'\b(?:se lo comunico|le paso al titular|ahora habla (?:el|la) titular)\b',source[match.end():]):continue
            return {'confirmed':True,'method':'RECEPTOR_DE_MENSAJE_DIRIGIDO_AL_AUSENTE',
                    'evidence':match.group(),'human_verified':False}
    prompt=r'(?:me (?:puede |podria |podre |pueden )?comunicar (?:por favor |de favor )?con|me comunico con|seria tan amable de comunicarme (?:por favor )?con|tengo(?: el)? (?:gusto|uso) con|hablo con|se encuentra|busco a|buenos dias[, ]+con|buenas tardes[, ]+con|buen dia[, ]+con)'
    pattern=re.compile(r'\b'+prompt+r'\s+(?P<identity>[^?!.]{2,105}?)[?.]\s*(?P<answer>(?:ah[, ]+|este[, ]+|no[, ]+){0,2}'
        r'(?:(?:el|ella) )?(?:no se encuentra(?:n)?|no esta(?: aqui| en casa)?|no ha llegado|esta trabajando|salio|se le olvido (?:el |su )?telefono))\b')
    confirmed_absence=re.compile(r'\b(?P<question>no (?:esta|se encuentra)(?: aqui| en casa| en este momento)?)\?\s*(?P<answer>si|correcto|asi es)\b')
    for m in confirmed_absence.finditer(source):
        before=source[max(0,m.start()-200):m.start()]
        if not re.search(r'\b(?:comunicar con|con el senor|con la senorita|con la senora|se encuentra)\b',before):continue
        if not _recipient(source,text,segments,m.start('answer'),m.end('answer')):continue
        if re.search(r'\b(?:soy yo|ella habla|el habla|se lo comunico|ya se lo paso)\b',source[m.end():]):continue
        return {'confirmed':True,'method':'AUSENCIA_CONFIRMADA_TRAS_BUSQUEDA_NOMINAL','evidence':m.group(),'human_verified':False}
    negative_identity=re.compile(r'\bes usted(?: (?:el|la) titular)?\?\s*(?P<answer>no(?:[, ]+(?:pero )?digame)?)\b')
    for p in (pattern,negative_identity):
        for m in p.finditer(source):
            if p is pattern:
                from app.services.contextual_identity_evidence import valid_nominal_request,BAD_IDENTITY
                if not valid_nominal_request(source,m.start(),m['identity'])or BAD_IDENTITY.search(m['identity'])or re.search(r'\b(?:aplicacion|extracto|sistema|pago|corte)\b',m['identity']):continue
            if _role_at(text,segments,m.start('answer'))in{'GESTOR','TITULAR'}:continue
            before=source[max(0,m.start()-70):m.start()]
            if QUOTED.search(before)or re.search(r'\bno\s*$',before):continue
            tail=source[m.end():m.end()+150]
            if re.match(r'\s*\?',tail):continue
            if re.search(r'\b(?:se lo comunico|ya se lo paso|te hablan|ahora habla (?:el|la) titular|soy yo|ella habla|el habla|soy (?:el|la) titular)\b',source[m.end():]):continue
            return {'confirmed':True,'method':'RESPUESTA_DE_AUSENCIA_O_NO_IDENTIDAD_A_SOLICITUD_NOMINAL','evidence':m.group(),'human_verified':False}
    return none
