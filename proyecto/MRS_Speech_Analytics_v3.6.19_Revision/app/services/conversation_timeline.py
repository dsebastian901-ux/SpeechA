"""Chronological text acts; contextual roles never certify an acoustic voice."""
import re
from copy import deepcopy
from app.services.conversation_evidence import normalize, _role_at
from app.services.conversation_cache import current_cache, evidence_source_key
from app.services.speech_scope import nonassertive_prefix

AGENT = re.compile(r'\b(?:le (?:comento|reitero|indico|proporciono|dicto|confirmo|corroboro|solicito)|'
    r'(?:le|nos) voy a (?:dictar|proporcionar|dar)|nos (?:envie|mande|comparta)|'
    r'el banco (?:le |les )?(?:ofrece|ofreciendo|solicita|requiere)|'
    r'su (?:saldo|cuenta|tarjeta) (?:es|presenta|registra)|'
    r'(?:indiqueme|corroboreme|confirmeme)|'
    r'(?:me|nos) (?:confirma|confirme) (?:la |el )?(?:cantidad|monto|fecha)|'
    r'mi (?:nombre es|finalidad de la llamada)|hablamos de|me comunico de|'
    r'(?:quedamos|quedo) (?:al pendiente|a la espera)|'
    r'para (?:nosotros|que usted)|le voy a (?:repetir|comunicar)|'
    r'(?:le|la) retiro (?:el )?beneficio|el banco va a|doy por terminada|que tenga (?:buena|buen|excelente))\b')
RECIPIENT = re.compile(r'\b(?:yo (?:ya )?(?:pague|pago|voy|tengo|quiero|puedo|no)|'
    r'(?:mi|mis) (?:tarjeta|pago|pagos|recibos|comprobantes|pension)|'
    r'no (?:tengo|puedo|trabajo)|ya (?:voy|hice|realice)|'
    r'quiero (?:cancelar|pagar)|me (?:pagan|pagaron|marcaron)|'
    r'soy (?:su |una? )?(?:esposa|esposo|pareja|madre|padre)|'
    r'la tarjeta la (?:tiene|use)|me comprometo)\b')
QUESTION = re.compile(r'\b(?:confirma|confirme|corroboreme|indiqueme|me confirma|'
    r'cuanto|que cantidad|cual es el pago|fecha|cuando|ya (?:pago|pudo))\b')
SHORT = re.compile(r'^(?:(?:ah|bueno|ok)[, ]+)*(?:si|no|correcto|de acuerdo|asi es|'
    r'el dia de manana|manana|hoy|a mas tardar manana)\b')


def turns(text, segments=()):
    cache=current_cache();key=evidence_source_key(text, segments)
    saved=cache.setdefault('chronological_turns',{}).get(key)if cache is not None else None
    if saved is not None:return deepcopy(saved[1])
    from app.services.payment_lifecycle import frames
    from app.services.negotiation_chronology import HANDOFF
    source=normalize(text);rows=frames(text,segments);area=0;out=[]
    from app.services.medium_review_plan import _timeline
    _,timed=_timeline({'texto':text,'segmentos':segments})
    for row in rows:
        value=row['text'];explicit=row['role'];role=explicit;anchors=[]
        if HANDOFF.search(value):area+=1
        a=AGENT.search(value);r=RECIPIENT.search(value)
        if explicit=='NO DETERMINADO':
            # Mixed utterances remain mixed. Never assign a whole ASR segment
            # a voice just because its beginning contains an introduction.
            agent=bool(a and not nonassertive_prefix(value,a.start()))
            recipient=bool(r and not nonassertive_prefix(value,r.start()))
            if agent and not recipient:role='GESTOR';anchors=[a.group()]
            elif recipient and not agent:role='INTERLOCUTOR';anchors=[r.group()]
            elif out and out[-1]['contextual_role']=='GESTOR' and QUESTION.search(out[-1]['text']) and SHORT.match(value) and len(value)<=220:
                role='INTERLOCUTOR';anchors=[out[-1]['text']]
        overlaps=[r for r in timed if r['lo']<row['end']and row['start']<r['hi']]
        out.append(dict(row,explicit_role=explicit,contextual_role=role,area=area,
            segment_start=min((r['start']for r in overlaps),default=None),
            segment_end=max((r['end']for r in overlaps),default=None),timing_source='ASR_SEGMENT_BOUNDS_NOT_WORD_TIMING',
            attribution_source='EXPLICIT_ROLE'if explicit!='NO DETERMINADO'else 'CONTEXTUAL_DIALOGUE'if role!='NO DETERMINADO'else 'UNATTRIBUTED',
            acoustic_voice_confirmed=False,anchors=anchors))
    if cache is not None:cache['chronological_turns'][key]=(segments,deepcopy(out))
    return out


def role_evidence(text, segments, position):
    row=next((r for r in turns(text,segments)if r['start']<=position<r['end']),None)
    return {'speaker_role':row['contextual_role']if row else 'NO DETERMINADO',
        'source_start':row['start']if row else None,'source_end':row['end']if row else None,
        'attribution_source':row['attribution_source']if row else 'UNATTRIBUTED',
        'acoustic_voice_confirmed':False,'anchors':row['anchors']if row else []}


def add_timeline_sheet(workbook,items):
    """Same contextual attribution as the checkpoint; no fabricated voices."""
    from app.services.excel_rows import append_literal_row
    sheet=workbook.create_sheet('CRONOLOGIA_GESTION')
    sheet.append(['Archivo','Intervención','Área de diálogo','Inicio texto','Fin texto',
        'Inicio segmento ASR','Fin segmento ASR','Rol explícito','Rol contextual',
        'Fuente atribución','Voz acústica confirmada','Evidencia textual','Anclas de atribución'])
    for item in items:
        for number,row in enumerate((item.get('analytics_metadata')or{}).get('conversation_timeline')or[],1):
            append_literal_row(sheet, [item.get('file_name',''),number,row.get('area'),row.get('start'),row.get('end'),
                row.get('segment_start'),row.get('segment_end'),row.get('explicit_role'),row.get('contextual_role'),
                row.get('attribution_source'),row.get('acoustic_voice_confirmed',False),row.get('text'),
                ' | '.join(row.get('anchors')or[])])
    return sheet
