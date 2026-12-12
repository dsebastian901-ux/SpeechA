"""A duration attached to an arrears object, even across ASR containers.

No amount, debt period or speaker is completed from Excel. A card's age,
question, quotation or conditional is not an asserted arrears duration.
"""
import re
from app.services.conversation_facts import shared_evidence


@shared_evidence
def connected_arrears(text,segments=()):
    from app.services.conversation_evidence import normalize,_role_at
    from app.services.payment_lifecycle import frames
    from app.services.reported_payment_amounts import NUMBER,money_value
    from app.services.speech_scope import nonassertive_prefix
    source=normalize(text)
    if not re.search(r'\b(?:atraso|mora)\b',source):return []
    prefix=r'(?:por (?:un |el )?(?:atraso|mora) que (?:presenta|tiene|registra)|(?:presenta|tiene|registra) (?:un |el )?(?:atraso|mora))'
    pattern=re.compile(r'\b'+prefix+r'(?P<bridge>[^!?;]{0,240}?)\bde (?P<count>'+NUMBER+r') (?P<unit>meses?|mensualidades?|anos?)\b')
    results=[]
    for row in frames(text,segments):
        value=row['text']
        if '?'in value or '¿'in value:continue
        for match in pattern.finditer(value):
            if nonassertive_prefix(value,match.start()):continue
            if re.search(r'\b(?:no|nunca|sin|si|supongamos que)\s*$',value[:match.start()]):continue
            if re.search(r'\b(?:antiguedad|hace|adquiri\w*|abri\w*|apertur\w*|contrat\w*|saqu\w*|tramite|cumpl\w*|lleva|desde que|cuando|si|no|'
                r'plan|plazo|convenio|promocion|beneficio|reestructur\w*|ofrec\w*|abonos|'
                r'pagar|liquidar|regularizar|comunicar|anotar|enviar|dictar|telefono|whatsapp)\b',match['bridge']):continue
            count=money_value(match['count'])
            if count is None or count<=0:continue
            pos=row['start']+match.start();end=row['start']+match.end()
            duration_at=row['start']+match.start('count');role=_role_at(text,segments,duration_at)
            attribution=None
            if role=='NO DETERMINADO':
                from app.services.conversation_timeline import role_evidence
                candidate=role_evidence(text,segments,duration_at)
                if (candidate.get('speaker_role')=='GESTOR'and candidate['source_start']<=pos
                        and candidate['source_end']>=end):attribution=candidate
            # Explicit recipient attribution always wins over contextual cues.
            confirmed_actor=role=='GESTOR'or attribution is not None
            results.append({'text':value,'phrase':match.group(),'position':pos,'end_position':end,
                'speaker_role':role,'start':None,'end':None,'role_evidence':attribution,
                'contextual_agent':confirmed_actor,'count':count,'duration_unit':match['unit'],
                'source':'CONNECTED_ARREARS_PREDICATE_AND_DURATION','human_verified':False,
                'acoustic_voice_identified':False})
    return results
