"""Date/CCC-gated operational interpretation. No trained parameters or points."""
from copy import deepcopy
from datetime import date,datetime
from pathlib import Path
import hashlib
import json
import math
import re
from app.services.conversation_evidence import normalize,sentence_evidence

CATALOG_PATH=Path(__file__).resolve().parents[1]/'config/bradescard_20261219_catalog.json'
CATALOG=json.loads(CATALOG_PATH.read_text(encoding='utf-8'))
LABELS=CATALOG['labels']
REQUIRED=set(CATALOG['ccc_reason_required_statuses'])
NEW=set(CATALOG['new_statuses'])
MINIMUM=date(2026,12,19)
# Each index refers to the verbatim official label, never a renamed category.
PATTERNS=[
 r'\b(?:me bajaron el sueldo|ahora gano menos|me redujeron (?:el |mi )?(?:sueldo|salario|ingreso)|disminuyeron mis ingresos)\b',
 r'\b(?:me quede sin (?:trabajo|empleo)|me despidieron|me corrieron del trabajo|no tengo (?:trabajo|empleo)|estoy desemplead[oa])\b',
 r'\b(?:estoy incapacitad[oa]|tengo gastos medicos|me enferme|estoy hospitalizad[oa]|tengo (?:una enfermedad|problemas de salud))\b',
 r'\b(?:no me alcanza|no tengo con que pagar|no tengo dinero|no cuento con (?:dinero|recursos)|no tengo capacidad de pago)\b',
 r'\b(?:yo nunca saque esa tarjeta|nunca saque (?:esa |la )?tarjeta|no contrate (?:el producto|esa tarjeta|la tarjeta)|yo no saque esa tarjeta)\b',
 r'\b(?:la saque para mi (?:herman[oa]|hij[oa]|espos[oa]|amig[oa])|contrate (?:el producto|la tarjeta) para un tercero|la usa mi (?:herman[oa]|hij[oa]))\b',
 r'\b(?:el seguro va a pagar|estoy en tramite con la aseguradora|en proceso con (?:la |una )?aseguradora|la aseguradora (?:pagara|va a pagar))\b',
 r'\b(?:tengo muchas deudas|no me organice|me descontrole financieramente|perdi el control de mis gastos)\b',
 r'\b(?:no me interesa pagar|no voy a pagar y ya|no quiero pagar|no pienso pagar)\b',
 r'\b(?:me robaron lo que compre|el producto salio danado|el producto esta danado|me robaron (?:el producto|mi compra))\b',
 r'\b(?:no debo eso|me estan cobrando de mas|no estoy de acuerdo con los montos|esa cantidad no es correcta)\b',
 r'\b(?:pago si me hacen descuento|quiero un descuento|necesito un descuento para pagar|solo pago con descuento)\b',
]
QUESTION=re.compile(r'\b(?:que (?:le |te )?ha impedido (?:realizar (?:su |el )?pago|pagar)|por que (?:no (?:ha |has |han )?pagado|no (?:ha |has )?realizado (?:su |el )?pago)|(?:cual|que) (?:es )?(?:el |su )?motivo (?:de|por el que) (?:no (?:ha )?pagado|no pago)|a que se debe (?:su |el )?atraso)\b')
NONANSWER=re.compile(r'\b(?:no (?:se|quiero decirle|quiero responder|le voy a decir|lo recuerdo)|no pienso responder|prefiero no decir)\b')
NEGATED=re.compile(r'\b(?:no dije que|no es cierto que|no fue por|no es por|nunca dije que|dice que|me dijeron que|por ejemplo|supongamos|no|nunca)\s*$')


def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()


def parse_date(value):
    if isinstance(value,datetime):return value.date()
    if isinstance(value,date):return value
    for fmt in ('%Y-%m-%d','%d/%m/%Y','%d-%m-%Y','%Y/%m/%d'):
        try:return datetime.strptime(str(value).strip()[:10],fmt).date()
        except ValueError:pass
    return None


def history_path():
    from app.config.settings import DATA_DIR
    return Path(DATA_DIR)/'bradescard_policy_history.json'


def policy_identity():
    p=history_path()
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def select_policy(call_date,path=None):
    p=Path(path) if path else history_path()
    if call_date and call_date<MINIMUM:return None,'BEFORE_POLICY_DATE'
    if not p.is_file():return None,'NOT_CONFIGURED'
    raw=json.loads(p.read_text(encoding='utf-8-sig'))
    if raw.get('schema')!='mrs-bradescard-policy-history-1':raise ValueError('Historial de política inválido')
    seen=set();dates=set();candidates=[]
    for item in raw.get('revisions',[]):
        effective=parse_date(item.get('effective_from'));ccc=parse_date(item.get('ccc_activated_on'))
        if (not effective or effective<MINIMUM or not isinstance(item.get('version'),str)
                or not item['version'].strip() or item['version'] in seen or effective in dates):
            raise ValueError('Versiones/fechas ambiguas del historial de política')
        seen.add(item['version']);dates.add(effective)
        if item.get('omission_points') is not None:raise ValueError('Puntos por omisión pendientes de autorización; no se admite un descuento inventado')
        active=item.get('ccc_active_statuses')
        if not isinstance(active,list) or len(active)!=len(set(active)) or not set(active)<=NEW|REQUIRED:
            raise ValueError('Estatus CCC fuera del alcance confirmado')
        if item.get('ccc_confirmed_active') is True and (not ccc or not item.get('confirmed_by') or not item.get('activation_reference')):
            raise ValueError('Falta constancia de activación de CCC')
        if call_date and effective<=call_date:candidates.append(deepcopy(item))
    if call_date is None:return None,'CALL_DATE_UNKNOWN'
    if not candidates:return None,'BEFORE_CONFIGURED_ACTIVATION'
    chosen=max(candidates,key=lambda r:parse_date(r['effective_from']))
    if chosen.get('ccc_confirmed_active') is not True or call_date<parse_date(chosen.get('ccc_activated_on')):
        return chosen,'CCC_NOT_ACTIVE'
    return chosen,'ACTIVE'


def evidence(unit,index,text):
    quote=unit['text'];position=text.find(quote)
    # Existing sentence evidence can normalize text; retain its scope honestly.
    literal=position>=0 and text.count(quote)==1
    start,end=unit.get('start'),unit.get('end')
    timed=isinstance(start,(int,float)) and isinstance(end,(int,float)) and math.isfinite(start) and math.isfinite(end) and 0<=start<end
    return {'unit':index,'quote':quote,'speaker_role':unit['speaker_role'],
        'start_seconds':start if timed else None,'end_seconds':end if timed else None,
        'timestamp_available':timed,'source':'ASR_SEGMENT' if timed else 'ASR_TEXT_ONLY',
        'literal_offset':position if literal else None,'literal_unique':literal,
        'normalized_evidence':not literal,'human_verified':False,'role_source':unit.get('role_source','EXISTING_TRANSCRIPT_ROLE')}


def key(value):return normalize(str(value)).replace(' ','_')


def registered(context,names,note_marker=None):
    values=[]
    for origin,scope in [('EXCEL_CONTEXT',context),('EXCEL_ORIGINAL',context.get('datos_excel_original') or {})]:
        for k,v in scope.items():
            if key(k) in names:
                values.append({'value':str(v or '').strip(),'origin':origin,'column':k})
    if note_marker:
        for scope in (context,context.get('datos_excel_original') or {}):
            for k,v in scope.items():
                if key(k) in {'nota_gestion','nota_de_gestion','notas_gestion','nota_del_gestor'}:
                    for match in re.finditer(note_marker,str(v or ''),re.I):
                        values.append({'value':match[1].strip(),'origin':'EXPLICIT_MANAGEMENT_NOTE_FIELD','column':k})
    unique={normalize(v['value']) for v in values}
    return values,len(unique)>1


def source_units(transcription,metadata):
    units=deepcopy(sentence_evidence(transcription.text,transcription.segments or []))
    trace=(metadata.get('learned_conversation') or {}).get('trace') or {}
    if trace.get('source')!=hashlib.sha256(transcription.text.encode()).hexdigest():return units
    accepted=[]
    for index,event in enumerate(trace.get('events') or []):
        e=event.get('evidence') or {};lo,hi=e.get('start'),e.get('end')
        role=(event.get('fields') or {}).get('actor')
        if (event.get('index')==index and event.get('coherent') and not event.get('disputed') and not event.get('quoted')
                and type(lo) is int and type(hi) is int and 0<=lo<hi<=len(transcription.text)
                and transcription.text[lo:hi]==e.get('quote')
                and role in {'GESTOR','TITULAR','TERCERO','FAMILIAR'}):
            accepted.append((normalize(e['quote']),role))
    for unit in units:
        if unit['speaker_role']!='NO DETERMINADO' or unit.get('role_conflict'):continue
        value=normalize(unit['text'])
        roles={role for quote,role in accepted if value and (value in quote or quote in value)}
        if len(roles)==1:
            unit['speaker_role']=next(iter(roles));unit['role_source']='EXISTING_SOURCE_BOUND_SPECIALIST_ESTIMATE'
    return units


def evaluate(transcription,metadata,context,path=None):
    old=(metadata.get('status_validation') or {}).get('detected_status') or ''
    call=parse_date(context.get('fecha') or (metadata.get('operational_context') or {}).get('fecha'))
    result={'catalog_version':'BRADESCARD-2026-12-19','policy_version':'LEGACY_MRS',
        'call_date':call.isoformat() if call else None,'status_detected':old,
        'status_registered':context.get('estatus_grabacion') or '',
        'client_reasons':[],'reason_registered':None,'reason_registered_raw':None,
        'question_asked':'NO EVALUABLE','reason_origin':'NOT_EVALUATED',
        'capture_required':False,'inquiry_required':False,'opportunity':'NO EVALUABLE',
        'dictamination_matches':None,'reason_matches':None,'normative_noncompliance':False,
        'inquiry_omission':False,'capture_omission':False,
        'review_required':False,'review_reasons':[],'evidence':[],'omission_points':None,
        'scoring_state':'NO_NEW_DEDUCTION','historical_rules_preserved':True}
    try:policy,state=select_policy(call,path)
    except (ValueError,TypeError,KeyError) as error:
        result.update(state='CONFIGURATION_ERROR',review_required=True,review_reasons=[str(error)]);return result
    result['state']=state
    if policy:
        result['configured_revision']=deepcopy(policy);result['configured_revision_sha256']=digest(policy)
    if state!='ACTIVE':
        if state=='CALL_DATE_UNKNOWN':result.update(review_required=True,review_reasons=['Fecha de llamada no disponible para elegir política histórica'])
        return result
    result.update(policy_version=policy['version'],policy_snapshot=deepcopy(policy),catalog_sha256=digest(CATALOG),omission_points=None)
    active=set(policy['ccc_active_statuses']);units=source_units(transcription,metadata)
    n=metadata.get('negotiation_validation') or {};sv=metadata.get('status_validation') or {}
    identity=(metadata.get('contact_validation') or {}).get('confirmed') is True
    explicit_identity=any(u['speaker_role']=='TITULAR' and re.search(r'\b(?:soy yo|soy (?:el |la )?titular|ella habla|el habla)\b',normalize(u['text'])) for u in units)
    holder=bool(metadata.get('quality_contact_type')=='TITULAR' and (identity or explicit_identity)
                and not (metadata.get('contact_conflict_validation') or {}).get('review_required'))
    holder_units=[(i,u) for i,u in enumerate(units) if u['speaker_role']=='TITULAR' and holder and not u.get('role_conflict')]
    ending=metadata.get('call_end_validation') or {}
    observation=(transcription.metadata or {}).get('call_termination_observation') or {}
    observed=bool(observation.get('audio_verified') is True and observation.get('answered') is True
        and observation.get('source_sha256')==hashlib.sha256(transcription.text.encode()).hexdigest()
        and observation.get('terminated_by')=='INTERLOCUTOR'
        and type(observation.get('timestamp_seconds')) in (int,float)
        and 0<=observation['timestamp_seconds']<=float(transcription.duration_seconds or 0))
    final_roles=[u['speaker_role'] for u in units if u['speaker_role'] in {'TITULAR','TERCERO','FAMILIAR','INTERLOCUTOR'}]
    if final_roles and final_roles[-1] in {'TERCERO','FAMILIAR'}:
        holder=False
        if observed:result['review_reasons'].append('Interlocutor final distinto del titular identificado; corroborar estatus de finalización')
    if observed:
        identities=[u for u in units if u['speaker_role']=='TITULAR' and re.search(r'\b(?:soy yo|soy (?:el |la )?titular)\b',normalize(u['text']))]
        if identities and all(isinstance(u.get('start'),(int,float)) and u['start']>observation['timestamp_seconds'] for u in identities):
            holder=False;result['review_reasons'].append('Identificación posterior a la finalización registrada; cronología contradictoria')
    hangup=bool(observed or ending.get('explicit_holder_hangup') or old=='TITULAR CUELGA')
    candidate=old;status_evidence=[]
    if hangup:
        candidate='TITULAR CUELGA' if holder else 'CUELGAN'
        result['ending_scope']='SOURCE_BOUND_AUDIO_OBSERVATION' if observed else 'TEXTUAL_ENDING_REQUIRES_AUDIO'
        if not observed and candidate in active:result['review_reasons'].append('Confirmar finalización por interlocutor; ASR no certifica desconexión física')
    else:
        paid=[(i,u) for i,u in holder_units if not (re.search(r'\b(?:el mes pasado|el ano pasado|anteriormente|en 20\d{2})\b',normalize(u['text'])) and not n.get('payment_confirmation_case') and not re.search(r'\b(?:no se ha aplicado|no aparece|no se aplico)\b',normalize(u['text']))) and re.search(r'\b(?:ya (?:pague|hice (?:el |mi )?pago)|mi pago no (?:se ha aplicado|se aplico|aparece)|no se ha aplicado mi pago)\b',normalize(u['text'])) and '?' not in u['text']]
        current_agreement=bool((old=='CONVENIO' and n.get('commitment_confirmed'))
            or n.get('prior_payment_with_current_decline') or n.get('prior_payment_with_current_condition'))
        if paid and not current_agreement:
            candidate='ALEGA PAGO';status_evidence=[evidence(u,i,transcription.text) for i,u in paid]
        elif holder and not current_agreement:
            clarification=[(i,u) for i,u in holder_units if re.search(r'\b(?:tengo una duda sobre (?:el |mi )?(?:adeudo|saldo|cobro)|no reconozco (?:el |ese )?(?:adeudo|cargo)|no debo eso|me estan cobrando de mas|no estoy de acuerdo con los montos)\b',normalize(u['text']))]
            if clarification:candidate='ACLARACION';status_evidence=[evidence(u,i,transcription.text) for i,u in clarification]
        reference,ambiguous_ref=registered(context,{'tipo_telefono','tipo_de_telefono','phone_type'})
        is_ref=bool(reference and not ambiguous_ref and normalize(reference[0]['value']) in {'referencia','telefono de referencia','ref'})
        unknown=[(i,u) for i,u in enumerate(units) if u['speaker_role'] in {'TERCERO','FAMILIAR','INTERLOCUTOR'} and re.search(r'\b(?:no (?:lo |la )?conozco|no conozco (?:al titular|a la referencia)|no se quien es)\b',normalize(u['text'])) and '?' not in u['text']]
        if is_ref and unknown and not holder:candidate='NO CONOCEN A REF';status_evidence=[evidence(u,i,transcription.text) for i,u in unknown]
    if candidate in active:
        result['status_detected']=candidate;result['status_evidence']=status_evidence
    elif candidate!=old:
        result['inactive_candidate_status']=candidate
    result['dictamination_matches']=(normalize(result['status_registered'])==normalize(result['status_detected'])) if result['status_registered'] else None
    result['capture_required']=result['status_detected'] in REQUIRED and result['status_detected'] in active
    questions=[(i,u) for i,u in enumerate(units) if u['speaker_role']=='GESTOR' and QUESTION.search(normalize(u['text'])) and not re.search(r'\b(?:le pregunte|le preguntaron|el mes pasado|anteriormente)\b',normalize(u['text']))]
    questionable=[(i,u) for i,u in enumerate(units) if u['speaker_role']=='NO DETERMINADO' and QUESTION.search(normalize(u['text']))]
    q=[evidence(u,i,transcription.text) for i,u in questions]
    result['question_evidence']=q
    found=[];negative=[]
    for i,u in holder_units:
        value=normalize(u['text'])
        if '?' in value or '¿' in value:continue
        for code,pattern in enumerate(PATTERNS):
            for match in re.finditer(pattern,value):
                ev=evidence(u,i,transcription.text)
                if NEGATED.search(value[max(0,match.start()-55):match.start()]):negative.append({'label':LABELS[code],**ev});continue
                found.append({'label':LABELS[code],**ev})
    concrete=list(dict.fromkeys(row['label'] for row in found))
    nonanswers=[(i,u) for i,u in holder_units if NONANSWER.search(normalize(u['text'])) and any(j<i for j,_ in questions)]
    if not concrete and questions and nonanswers:
        concrete=[LABELS[12]];found=[{'label':LABELS[12],**evidence(u,i,transcription.text)} for i,u in nonanswers]
    result['client_reasons']=concrete;result['reason_evidence']=found;result['reason_negations']=negative
    result['evidence']=status_evidence+q+found+negative
    if found:
        first=min(row['unit'] for row in found)
        result['reason_origin']='OBTENIDO_MEDIANTE_PREGUNTA' if any(i<first for i,_ in questions) else 'ESPONTANEO'
    finance_turns=[i for i,u in enumerate(units) if u['speaker_role']=='GESTOR' and re.search(r'\b(?:pago|pagar|adeudo|saldo|negociar)\b',normalize(u['text']))]
    normal=ending.get('result')=='CIERRE NORMAL'
    # Two adjacent agent sentences are not two opportunities. Require an
    # actual holder response between financial turns, or a completed exchange
    # in a normally closed call. An abrupt end cannot supply missing chance.
    exchange=any(a<i<b for a in finance_turns for b in finance_turns for i,_ in holder_units)
    completed=bool(normal and not hangup and any(a<i for a in finance_turns for i,_ in holder_units))
    opportunity=bool(holder and (questions or exchange or completed))
    interrupted=bool(hangup and not questions and not opportunity)
    result['opportunity']='SI' if opportunity else 'NO' if interrupted else 'NO EVALUABLE'
    result['inquiry_required']=bool(holder and opportunity and result['capture_required'])
    result['question_asked']='SI' if questions else 'NO' if opportunity and not questionable else 'NO EVALUABLE'
    if result['inquiry_required'] and result['question_asked']=='NO':
        result.update(normative_noncompliance=True,inquiry_omission=True,scoring_state='SANCTION_POINTS_PENDING_AUTHORIZATION')
        result['review_reasons'].append('No se detectó pregunta de motivo con oportunidad de investigar; sanción sin puntos autorizados')
    raw,ambiguous=registered(context,{'motivo_no_pago','motivo_de_no_pago','motivo_impago'},r'motivo\s+(?:de\s+)?no\s+pago\s*:\s*([^\n;.]+)')
    result['registered_reason_sources']=raw
    if raw and not ambiguous:
        result['reason_registered_raw']=raw[0]['value']
        result['reason_registered']=next((v for v in LABELS if normalize(v)==normalize(raw[0]['value'])),None)
    if result['capture_required']:
        if ambiguous:result['review_reasons'].append('Motivos registrados contradictorios en Excel/nota')
        elif not raw:result['review_reasons'].append('Registro CCC de motivo no disponible; no se supone una omisión de captura')
        elif not raw[0]['value']:
            result['normative_noncompliance']=True;result['capture_omission']=True;result['review_reasons'].append('Campo obligatorio de motivo vacío en el registro disponible')
        elif result['reason_registered'] is None:
            result['normative_noncompliance']=True;result['review_reasons'].append('Motivo registrado fuera del catálogo oficial')
    if result['dictamination_matches'] is False and (status_evidence or observed):
        result['normative_noncompliance']=True
        result['status_discrepancy']='SOURCE_EVIDENCE_DIFFERS_FROM_REGISTERED_STATUS'
    if result['reason_registered'] and concrete:
        result['reason_matches']=result['reason_registered'] in concrete
        if not result['reason_matches']:
            result['normative_noncompliance']=True;result['review_reasons'].append('Motivo registrado distinto al expresado por el titular')
    if result['reason_registered']==LABELS[12] and LABELS[12] not in concrete:
        result['review_reasons'].append('NO LO INFORMÓ no acreditado por pregunta y respuesta no concreta')
    contradictory=bool(set(row['label'] for row in negative)&set(concrete))
    if contradictory:result['review_reasons'].append('Expresiones contradictorias del motivo; no resolver por etiqueta registrada')
    if result['capture_required'] and not concrete:result['review_reasons'].append('No se acreditó un motivo concreto del titular')
    if questionable and not questions:result['review_reasons'].append('Pregunta posible sin atribución acreditada al gestor')
    result['review_required']=bool(result['review_reasons'])
    result['reason']='; '.join(result['review_reasons'])
    return result


def apply(analysis,transcription,context):
    result=evaluate(transcription,analysis.metadata,context)
    analysis.metadata['bradescard_policy_validation']=result
    if result['state']!='ACTIVE' and not result['review_required']:return analysis
    if result['state']=='ACTIVE' and result['status_detected']:
        sv=analysis.metadata.setdefault('status_validation',{})
        sv['legacy_detected_status']=sv.get('detected_status')
        previous=deepcopy(sv)
        sv['detected_status']=result['status_detected'];sv['bradescard_policy_version']=result['policy_version']
        analysis.metadata['bradescard_policy_validation']['legacy_status_validation']=previous
        proven=bool(result.get('status_evidence') or result.get('ending_scope')=='SOURCE_BOUND_AUDIO_OBSERVATION')
        if proven and result['status_detected'] in NEW:
            removable={'Pago anterior reportado: no equivale a ACLARACION; no existe estatus operativo confirmado.',
                       'Estatus de Excel sin evidencia suficiente para confirmar coincidencia; revisar conversación.'}
            old_reasons=list(previous.get('reasons') or [])
            remaining=[r for r in old_reasons if r not in removable and not r.startswith('Estatus Excel (')]
            if not remaining and (previous.get('valid') is True or bool(old_reasons)):
                sv.update(valid=True,reasons=[],review_required=False)
            sv.update(detection_confidence='ALTA',evidence_method='BRADESCARD_DATE_GATED_SOURCE',
                evidence=' / '.join(e.get('quote','') for e in result.get('status_evidence') or [])
                    or 'Observación de finalización de audio vinculada a SHA y timestamp')
        elif result.get('ending_scope')=='TEXTUAL_ENDING_REQUIRES_AUDIO':
            sv['review_required']=True

        if sv.get('excel_status'):sv['matches']=normalize(sv['excel_status'])==normalize(result['status_detected'])
        # Never clear other status validation errors just because a new label exists.
    from app.services.analytics_service import AnalyticsService as A
    from app.services.quality_decision import compliance_status_for
    final=A.shared_quality_decision(analysis.metadata,analysis.compliance_score,duration_seconds=transcription.duration_seconds or None)
    analysis.metadata.update(shared_classification=final,final_result=final['clasificacion'],compliance_status_after_decision=compliance_status_for(final))
    analysis.compliance_status=compliance_status_for(final)
    return analysis
