"""Read-only audit of saved observations. Never invokes ASR, a model or a rubric.

Confirmation is a recorded assertion with provenance, not independent acoustic
verification. Missing fields stay unknown. Human quality audits are accepted only
when bound to the exact saved transcription and signed off by an identified
reviewer with a date; unrelated confirmations never certify a final label.
"""
from collections import Counter
from datetime import datetime
import hashlib
import math
import re
import unicodedata

ND = 'NO DISPONIBLE'
HUMAN = 'REQUIERE REVISIÓN HUMANA'
TECHNICAL = 'POSIBLE RESOLUCIÓN TÉCNICA'
INSUFFICIENT = 'SIN EVIDENCIA SUFICIENTE'
CONFIRMED = 'FALLA GRAVE CONFIRMADA'
POSSIBLE = 'POSIBLE FALLA GRAVE PENDIENTE'
AUTOMATIC = 'HALLAZGO AUTOMÁTICO NO CONFIRMADO'

# Source finding codes and reasons are retained alongside these reporting bins.
# These bins are not normative rules and cannot change a classification/score.
REVIEW_CATEGORIES = (
 ('Evidencia acústica insuficiente', r'acusti|sin voz|evidencia insuficiente|audio.*(?:insufic|inaudib|incomplet|faltant)|(?:asr|transcri).*(?:insufic|faltant)|inaudible'),
 ('Segunda escucha sin resolución', r'segunda|second|(?:escucha|lectura)[ _-]*2'),
 ('Tercera escucha sin resolución', r'tercera|third'),
 ('Interlocutor no acreditado', r'interlocutor|identidad|titular.*no acredit|contact.*(?:inciert|conflict)|speaker|atribucion'),
 ('Contradicción entre transcripciones', r'contradic.*(?:transcri|lectura|escucha)|transcri.*contradic|context.*contradic'),
 ('Aceptación de pago no confirmada', r'aceptacion|compromiso|acepta.*no|commitment'),
 ('Contradicción entre CONVENIO y NO DEFINE', r'convenio.*no define|no define.*convenio'),
 ('Diferencias entre audio, Excel y nota de gestión', r'excel|nota|dictamin|etiqueta|relation|sin relacion'),
 ('Negociación fuera del plazo permitido', r'plazo|vencimiento|fecha.*(?:fuera|autoriz)|outside.*(?:date|policy)|pen005'),
 ('Posible hostilidad o presión indebida', r'hostil|presion|groser|ofens|amenaz|lasciv|maltrato'),
 ('Riesgos de privacidad', r'privaci|divulg|pen003|tercero.*(?:saldo|deuda)|arco'),
 ('Incumplimiento de controles normativos', r'normativ|control|incumpl|script|arco|pen00'),
 ('Problemas técnicos de inferencia', r'inferenc|onnx|runtime|modelo.*(?:error|ausente)|source_lineage|trace_input|representation_mismatch'),
)


def norm(value):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(value)).casefold() if not unicodedata.combining(c))


def _dict(value):
    return value if isinstance(value,dict) else {}


def _list(value):
    return value if isinstance(value,list) else []


def evidence(value):
    """Saved quoted evidence only; do not manufacture a quote or timestamp."""
    if isinstance(value,str):return [{'quote':value,'start':None,'end':None}] if value.strip() else []
    rows=[value] if isinstance(value,dict) else _list(value)
    result=[]
    for row in rows:
        if isinstance(row,str):result.extend(evidence(row));continue
        if not isinstance(row,dict):continue
        quote=row.get('quote') or row.get('text') or row.get('phrase') or row.get('evidence')
        if not isinstance(quote,str) or not quote.strip():continue
        result.append({'quote':quote,'start':row.get('start',row.get('inicio')),'end':row.get('end',row.get('fin'))})
    return result


def human_audit(item,metadata,text,classification):
    raw=_dict(item.get('quality_audit') or metadata.get('quality_audit'))
    # A confirmation of a phone, amount or speaker is not a quality adjudication.
    digest=hashlib.sha256(text.encode('utf-8')).hexdigest()
    try:datetime.fromisoformat(str(raw.get('reviewed_at','')).replace('Z','+00:00'));dated=True
    except ValueError:dated=False
    state=bool(text.strip() and dated and raw.get('human_verified') is True and raw.get('reviewer') and raw.get('reviewed_at')
        and raw.get('source_sha256')==digest and raw.get('final_classification')==classification)
    return {'state':'CONFIRMADA POR HUMANO EN REGISTRO' if state else ND,
        'verified':state,'reviewer':raw.get('reviewer') if state else None,
        'reviewed_at':raw.get('reviewed_at') if state else None,
        'classification':raw.get('final_classification') if state else None,
        'improvement_confirmed':state and raw.get('improvement_confirmed') is True,
        'comparison_before_evaluation_id':raw.get('before_evaluation_id') if state else None,
        'label_correction_confirmed':state and raw.get('label_correction_confirmed') is True,
        'scope':'RECORDED_ATTESTATION_NOT_REVERIFIED_AUDIO'}


def specialist(item,metadata,text):
    runtime=_dict(metadata.get('local_learned_runtime')); learned=_dict(metadata.get('learned_conversation'))
    trace=_dict(learned.get('trace')); receipt=_dict(runtime.get('execution_receipt'))
    stored=_dict(item.get('_saved_specialist_proof'))
    if isinstance(stored.get('checks'),dict) and 'executed_and_source_bound' in stored['checks']:stored=stored['checks']
    status=runtime.get('status'); raw_sha=hashlib.sha256(text.encode()).hexdigest()
    lineage=_dict(runtime.get('source_lineage')); source=trace.get('source')
    lineage_ok=False
    if lineage:
        # Pure validation of text and saved module identity; no model is loaded.
        try:
            from app.services.specialist_execution import verify_lineage
            lineage_ok=verify_lineage(text,lineage)
        except (ValueError,OSError,TypeError,KeyError):pass
    else:lineage_ok=source==raw_sha
    effective=lineage.get('effective_sha256') if lineage else raw_sha
    operations=_dict(receipt.get('operations'))
    calls_ok=all(type(_dict(operations.get(k)).get('successful_calls')) is int and operations[k]['successful_calls']>0 for k in ('minilm','specialist'))
    identity=runtime.get('model_id')
    bound=bool(status=='EXECUTED' and identity and learned.get('model_id')==identity
        and lineage_ok and source==effective and receipt.get('model_id')==identity
        and receipt.get('input_sha256')==effective and calls_ok and receipt.get('actual_neural_execution_proven') is True)
    # Old pilot proofs may have used external timers instead of a product receipt.
    legacy=bool(not receipt and stored.get('executed_and_source_bound') is True
        and type(stored.get('encoder_calls')) is int and stored['encoder_calls']>0
        and type(stored.get('head_calls')) is int and stored['head_calls']>0
        and status=='EXECUTED' and identity and learned.get('model_id')==identity
        and lineage_ok and source==effective)
    failures=list(stored.get('failed_checks') or [k for k,v in _dict(stored.get('checks')).items() if v is False])
    accredited=(bound or legacy) and not failures and stored.get('executed_and_source_bound') is not False
    mismatch=stored.get('conclusion')=='LEGACY_SOURCE_REPRESENTATION_MISMATCH_IDENTIFIED' or stored.get('state')=='LEGACY_SOURCE_REPRESENTATION_MISMATCH_IDENTIFIED'
    state=('ACREDITADA EN REGISTRO' if accredited else 'DISCREPANCIA DE REPRESENTACIÓN LEGACY' if mismatch
        else 'EJECUCIÓN REGISTRADA, ORIGEN NO ACREDITADO' if status=='EXECUTED' else status or ND)
    integration=_dict(trace.get('integration')); penalty=_dict(metadata.get('penalty_reconciliation'))
    return {'state':state,'execution_recorded':True if status=='EXECUTED' else False if status else None,
        'accredited':True if accredited else False if runtime or stored else None,
        'basis':'PRODUCT_RECEIPT' if bound else 'SAVED_EXTERNAL_TIMERS' if legacy else 'NOT_ACCREDITED',
        'model_id':identity,'source_lineage_verified':lineage_ok if runtime else None,
        'trace_input_matches':source==effective if runtime else None,'failed_checks':failures,
        'proposal_generated':bool(trace.get('resolution')) if trace else None,
        'proposal_consumed':learned.get('source_proposal_consumed'),
        'proposal_evidence':integration.get('evidence') or [],
        'evidence_consumed':integration.get('evidence') or [] if learned.get('source_proposal_consumed') is True else [],
        'normative_decision':trace.get('normative_decision'),
        'score_changed':penalty.get('score_changed'), 'classification_changed':integration.get('quality_changed'),
        'causal_improvement_proven':False,'scope':'SAVED_RECORDS_NOT_NEW_INFERENCE'}


def review_findings(item,metadata,row):
    shared=_dict(metadata.get('shared_classification'));findings=[]
    saved=_list(shared.get('decision_findings'))+_list(_dict(item.get('classification')).get('decision_findings'))
    for f in saved:
        if not isinstance(f,dict) or f.get('severity') not in {'REVIEW','PENDING_ALERT'}:continue
        reason=f.get('reasons') or f.get('reason') or []
        if isinstance(reason,list):reason=' | '.join(map(str,reason))
        findings.append({'code':str(f.get('code') or 'SIN_CODIGO'),'reason':str(reason),
            'severity':f.get('severity'),'evidence':evidence(f.get('evidence')),'origin':'decision_findings'})
    for f in row['pending_observations']:
        findings.append({'code':f['code'],'reason':f['reason'],'severity':'PENDING_ALERT',
            'evidence':evidence(f.get('evidence')),'origin':'pending_observations'})
    for key in ('context_audio_validation','financial_review_validation','privacy_validation','contact_validation','contact_conflict_validation','status_validation','negotiation_validation','management_note_validation'):
        value=_dict(metadata.get(key))
        if value.get('review_required') is True or value.get('valid') is False:
            reason=value.get('reasons') or value.get('reason') or value.get('review_reasons') or ''
            if isinstance(reason,list):reason=' | '.join(map(str,reason))
            if reason:findings.append({'code':key,'reason':str(reason),'severity':'REVIEW','evidence':evidence(value.get('evidence')),'origin':key})
    for key in ('context_asr_recovery_error','message'):
        if item.get(key) and (key!='message' or item.get('status')=='error'):
            findings.append({'code':key,'reason':str(item[key]),'severity':'TECHNICAL','evidence':[],'origin':key})
    if row['review_reason'] and row['classification']=='REVISAR':
        findings.append({'code':'MOTIVO_GUARDADO','reason':row['review_reason'],'severity':'REVIEW','evidence':[],'origin':'classification'})
    if row['specialist_audit']['state']=='DISCREPANCIA DE REPRESENTACIÓN LEGACY':
        findings.append({'code':'LEGACY_SOURCE_REPRESENTATION_MISMATCH_IDENTIFIED','reason':'Acreditación legacy no vinculada a su representación de texto','severity':'TECHNICAL','evidence':[],'origin':'specialist_proof'})
    unique={}
    for f in findings:
        key=(f['code'],f['reason'])
        if key not in unique:unique[key]={**f,'evidence':list(f['evidence']),'origins':[f['origin']]}
        else:
            entry=unique[key]
            entry['evidence'].extend(e for e in f['evidence'] if e not in entry['evidence'])
            if f['origin'] not in entry['origins']:entry['origins'].append(f['origin'])
    result=[]
    for f in unique.values():
        text=norm(f['code']+' '+f['reason']); categories=[name for name,pattern in REVIEW_CATEGORIES if re.search(pattern,text)]
        if not categories:categories=['Otras causas verificables']
        risk=bool(re.search(r'privaci|pen003|arco|amenaz|presion|vencimiento|fuera.*plazo|grave',text))
        has_support=bool(f['reason'].strip() or f['evidence'])
        status=HUMAN if risk and has_support else TECHNICAL if has_support and (f['severity']=='TECHNICAL' or any(c in categories for c in ('Segunda escucha sin resolución','Tercera escucha sin resolución','Problemas técnicos de inferencia','Contradicción entre transcripciones'))) else HUMAN if has_support else INSUFFICIENT
        result.append({**f,'categories':categories,'review_route':status})
    if row['classification']=='REVISAR' and not result:
        result=[{'code':'SIN_DESGLOSE','reason':ND,'severity':'REVIEW','evidence':[],
            'origin':'NO_DOCUMENTADO','categories':['Sin desglose en origen'],'review_route':INSUFFICIENT}]
    return result


def existing_disclosure_confirmation(item,metadata):
    """Recognize the product's existing explicit-user record without regrading.

    Verify saved hashes, file/account/text binding, actor and recipient. This
    does not run assess_privacy, inference or another acoustic listening.
    """
    saved=_dict(metadata.get('privacy_disclosure_validation'))
    record=_dict(item.get('privacy_disclosure_confirmation') or saved.get('record'))
    if not record:return False
    try:
        from app.services.audio_block_evidence import binding,record_digest
        from app.services.privacy_disclosure_review import review_digest,SCOPE
        from app.services.transcription_services import TranscriptionService as T
        data=_dict(item.get('result'));relation=_dict(item.get('relation'));quoted=_dict(record.get('evidence'))
        if not (record.get('scope')==SCOPE and record.get('source')=='EXPLICIT_USER_DISCLOSURE_CONFIRMATION'
                and record.get('active') is True and record.get('actor')=='GESTOR' and record.get('recipient')=='TERCERO'
                and record.get('actor_confirmed') is True and record.get('third_party_confirmed') is True
                and record.get('record_sha256')==review_digest(record)
                and record.get('source_binding')==binding(data,relation)):
            return False
        source=T._normalize_asr_money_display(str(data.get('texto') or ''))
        if quoted.get('source')=='ORIGINAL':
            return bool(quoted.get('text') and quoted['text'] in source and quoted.get('source_hash')==record['source_binding'])
        block=_dict(item.get('audio_block_evidence'))
        return bool(block and block.get('binding')==record['source_binding'] and block.get('record_sha256')==record_digest(block)
            and quoted.get('source_hash')==block.get('record_sha256') and quoted.get('text')
            and any(quoted['text'] in str(block.get(k) or '') for k in ('text','tail_text')))
    except (ValueError,TypeError,KeyError):return False


def grave_findings(metadata,row,text):
    findings=[];shared=_dict(metadata.get('shared_classification'))
    critical_codes={str(f.get('code')) for f in _list(shared.get('decision_findings')) if isinstance(f,dict) and f.get('severity')=='CRITICAL'}
    human=_dict(metadata.get('confirmed_critical_findings'))
    for e in row['errors']:
        if not e['grave']:continue
        # invalidates=True is an automatic normative result, not human corroboration.
        explicit=_dict(human.get(e['code']))
        try:datetime.fromisoformat(str(explicit.get('reviewed_at','')).replace('Z','+00:00'));dated=True
        except ValueError:dated=False
        confirmation=(e['code']=='PEN003' and row.get('existing_disclosure_confirmation') is True) or bool(dated and explicit.get('human_verified') is True and explicit.get('reviewer') and explicit.get('source_sha256')==row['transcript_sha256'] and e['evidence'] and norm(e['evidence']) in norm(text))
        quote=e['evidence'];window=e['window']
        state=CONFIRMED if confirmation and quote else AUTOMATIC
        findings.append({'code':e['code'],'rule':e['category'],'reason':e['reason'],'evidence':quote or ND,
            'window':window or ND,'state':state,'priority':'ATENCIÓN INMEDIATA',
            'confirmation_basis':'HUMAN_SOURCE_BOUND' if state==CONFIRMED else 'AUTOMATIC_NORMATIVE_RESULT',
            'normative_critical_recorded':e['code'] in critical_codes or row['classification']=='FALLA_GRAVE'})
    for f in row['review_findings']:
        text=norm(f['code']+' '+f['reason'])
        if re.search(r'privaci|pen003|arco|grave|amenaz|presion|vencimiento|fuera.*plazo',text):
            findings.append({'code':f['code'],'rule':'Riesgo pendiente','reason':f['reason'],
                'evidence':' | '.join(e['quote'] for e in f['evidence']) or ND,'window':ND,
                'state':POSSIBLE,'priority':'ATENCIÓN INMEDIATA','confirmation_basis':'PENDING_FINDING',
                'normative_critical_recorded':False})
    return findings


def hostility(metadata,row):
    treatment=_dict(metadata.get('treatment_validation')); exception=_dict(metadata.get('hostile_interlocutor_exception'))
    observations=evidence(treatment.get('offensive_language_evidence'))
    source_known=bool(treatment or exception or any('GROSERIA' in f['code'] or 'HOSTIL' in f['code'] for f in row['review_findings']))
    pending=bool(treatment.get('hostile_interlocutor_review_required') or treatment.get('asset_pressure_review') or treatment.get('confrontation_review_required')) or any(re.search('hostil|groser|ofens|presion|amenaz',norm(f['code']+' '+f['reason'])) for f in row['review_findings'])
    confirmed=bool(exception.get('audio_verified') is True and exception.get('interlocutor_hostile_or_lascivious') is True)
    flagged=bool(observations or treatment.get('confrontation') in {'CONFRONTACION DEL GESTOR','TENSION NO CONTROLADA / FALTA DE CONCILIACION'} or treatment.get('offensive_language_detected') is True or exception.get('interlocutor_hostile_or_lascivious') is True)
    if confirmed:return 'HOSTILIDAD DETECTADA'
    if pending or flagged:return 'HOSTILIDAD PENDIENTE DE CORROBORACIÓN'
    # A treatment object without an explicit hostility result cannot certify absence.
    if (treatment.get('confrontation')=='SIN CONFRONTACION DETECTADA' and 'offensive_language_evidence' in treatment and not observations) or treatment.get('offensive_language_detected') is False or (exception.get('audio_verified') is True and exception.get('interlocutor_hostile_or_lascivious') is False):
        return 'HOSTILIDAD EVALUADA Y NO DETECTADA'
    return ND


def enrich(item,row):
    metadata=_dict(item.get('analytics_metadata') or _dict(item.get('analytics')).get('metadata'))
    relation=_dict(item.get('relation'));text=str(_dict(item.get('result')).get('texto') or '')
    row['transcript_sha256']=hashlib.sha256(text.encode()).hexdigest()
    row['human_audit']=human_audit(item,metadata,text,row['classification'])
    row['specialist_audit']=specialist(item,metadata,text)
    row['review_findings']=review_findings(item,metadata,row)
    row['existing_disclosure_confirmation']=existing_disclosure_confirmation(item,metadata)
    row['grave_findings']=grave_findings(metadata,row,text)
    row['hostility_state']=hostility(metadata,row)
    status=_dict(metadata.get('status_validation'));ccc=_dict(metadata.get('bradescard_policy_validation'))
    row['dictamination']={'registered':row['recorded_status'] or None,'detected':row['detected_status'] or None,
        'final_label':row['classification'],'proposed_correction':status.get('suggested_status') or status.get('detected_status'),
        'applied_correction':row['detected_status'] if 'ETIQUETA_CORREGIDA' in row['classification'] else None,
        'human_state':row['human_audit']['state'],'evidence':evidence(status.get('evidence') or ccc.get('status_evidence')),
        'reason':row['review_reason'] or ' | '.join(map(str,status.get('reasons') or [])) or ND,
        'matches':status.get('matches',ccc.get('dictamination_matches')),
        'attribution':'NO DETERMINABLE SIN AUDITORÍA' if not row['human_audit']['verified'] else 'AUDITORÍA HUMANA REGISTRADA'}
    linkage=_dict(item.get('excel_relation_validation') or metadata.get('excel_relation_validation') or metadata.get('verified_excel_relation') or metadata.get('excel_linkage') or _dict(metadata.get('learned_integration')).get('excel_relation'))
    linked=True if linkage.get('valid') is True or linkage.get('verified') is True or linkage.get('state') in {'VERIFIED','LINKED'} else False if linkage.get('valid') is False or linkage.get('verified') is False or row['classification']=='SIN_RELACION_EXCEL' else None
    audit_coverage=_dict(metadata.get('audit_coverage'))
    row['audit_coverage']={'mode':audit_coverage.get('mode'),
        'coverage_pct':audit_coverage.get('coverage_pct'),
        'not_verifiable':list(audit_coverage.get('not_verifiable') or []),
        'review_causes':list(audit_coverage.get('review_causes') or []),
        'complete_in_mode':(not (audit_coverage.get('not_verifiable') or [])
                            if audit_coverage else None)}
    row['coverage']={'transcription':bool(text.strip()) if 'texto' in _dict(item.get('result')) else None,
        'normative_evaluation':True if row['classification'] not in {'SIN DICTAMEN','ERROR'} and (item.get('classification') or metadata.get('shared_classification')) else None,
        'gestor':None if row['gestor'] in {'SIN GESTOR',ND,''} else True,
        'supervisor':None if row['supervisor'] in {'SIN SUPERVISOR',ND,''} else True,
        'mora':None if row['mora'] in {'SIN MORA',ND,''} else True,
        'excel_linked':linked,'specialist_accredited':row['specialist_audit']['accredited']}
    row['data_conflicts']=[]
    quality=_dict(metadata.get('shared_classification')).get('clasificacion')
    approved=_dict(metadata.get('shared_classification')).get('aprobado')
    if approved is False and row['classification'].startswith(('APROBADO','APROBADA')):row['data_conflicts'].append('APROBACIÓN CONTRADICTORIA CON EL INDICADOR NORMATIVO GUARDADO')
    if quality and item.get('classification') and quality!=row['classification']:row['data_conflicts'].append('DICTÁMENES GUARDADOS CONTRADICTORIOS')
    if row['severe'] and row['classification']=='FALLA_MINIMA':row['data_conflicts'].append('FALLA MÍNIMA CON HALLAZGO CRÍTICO CONTRADICTORIO')
    if row['specialist_audit']['proposal_consumed'] is True and row['specialist_audit']['accredited'] is not True:row['data_conflicts'].append('EVIDENCIA ESPECIALIZADA CONSUMIDA SIN ACREDITACIÓN')
    row['strengths']=[{'criterion':str(o.get('criterion') or o.get('name') or o.get('id') or 'Criterio registrado'),'evidence':evidence(o.get('evidence'))} for o in _list(_dict(item.get('analytics')).get('observations')) if isinstance(o,dict) and o.get('passed') is True and evidence(o.get('evidence'))]
    return row


def technical_error(row):
    return row['classification']=='ERROR' or str(row.get('processing','')).strip().casefold() in {'error','failed','failure','fallido','fallida'}

def exclusion_reasons(row):
    reasons=[]
    if row.get('ambiguous_history'):reasons.append('CRONOLOGÍA AMBIGUA')
    if row.get('saved_review_required') or row['classification']=='REVISAR':reasons.append('REVISAR / BLOQUEO PENDIENTE')
    if technical_error(row):reasons.append('ERROR TÉCNICO')
    if str(row['processing']).strip().casefold() in {'pending','pendiente','procesando','processing'}:reasons.append('PROCESAMIENTO PENDIENTE')
    if row['classification'] in {'SIN DICTAMEN','SIN_DICTAMEN','SIN_VOZ','SIN_RELACION_EXCEL','PENDIENTE'}:reasons.append('SIN EVALUACIÓN CONCLUYENTE')
    from app.services.classification_policy import OPERATIONAL_LABELS
    if row['classification'] not in OPERATIONAL_LABELS and row['classification'] not in {'SIN DICTAMEN','PENDIENTE','APROBADA'}:reasons.append('CLASIFICACIÓN NO RECONOCIDA')
    if row.get('severe') and row['classification'].startswith(('APROBADO','APROBADA')):reasons.append('APROBACIÓN CON FALLA CRÍTICA CONTRADICTORIA')
    reasons.extend(row.get('data_conflicts',[]))
    value=row.get('score')
    try:valid=not isinstance(value,bool) and math.isfinite(float(value)) and 0<=float(value)<=100
    except (TypeError,ValueError):valid=False
    if not valid:reasons.append('PUNTUACIÓN AUSENTE O INVÁLIDA')
    return list(dict.fromkeys(reasons))
