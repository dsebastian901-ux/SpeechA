"""Production bridges for the existing specialist; no model/rule substitution."""
from copy import deepcopy
import hashlib
import unicodedata


def valid_attempt(observation, text):
    """Only exact, current, attributed offer events can affect attempt detection."""
    if not isinstance(observation, dict):
        return False
    trace=observation.get('trace') or {}
    resolution=observation.get('resolution') or {}
    from app.services.learned_quality import bound_evidence
    try:
        support=bound_evidence(trace,resolution,text)
        events=trace['events']
        return bool(support) and all(
            events[s['event']]['fields']['actor']=='GESTOR'
            and events[s['event']]['fields']['accion']=='OFERTA'
            and events[s['event']]['fields']['tiempo']!='PASADO'
            and events[s['event']]['fields']['negacion']!='SI'
            and not events[s['event']].get('quoted')
            and not events[s['event']].get('prior_match')
            and not events[s['event']].get('channel')
            and not events[s['event']].get('secondary')
            for s in support)
    except (ValueError,TypeError,KeyError,IndexError):
        return False


def reconcile_attempt(analysis, transcription, context, output, source_base):
    """Reevaluate unchanged rubric, never remove a penalty with a stale score."""
    trace=output['trace']
    audit=trace['integration']
    before=analysis.metadata.get('penalties') or []
    applicable=any(p.get('id')=='PEN_SIN_INTENTO_NEGOCIACION' for p in before)
    observation={'trace':trace,'resolution':{'evidence':[
        e['index'] for e in trace.get('events',[])
        if (e.get('fields') or {}).get('actor')=='GESTOR'
        and (e.get('fields') or {}).get('accion')=='OFERTA']}}
    from app.services.learned_rubric_facts import accepted_plan
    n=analysis.metadata.get('negotiation_validation') or {}
    agreement=accepted_plan({'trace':trace},transcription.text,transcription.segments,
        analysis.metadata.get('contact_validation') or {},n.get('active_negotiation') or {})
    agreement_eligible=bool(agreement and audit.get('propagated') and not
        (analysis.metadata.get('convenio_payment_validation') or {}).get('applies'))
    attempt_eligible=bool(applicable and valid_attempt(observation,transcription.text))
    # Human source validation and disputed observations retain their priority.
    if (not (attempt_eligible or agreement_eligible)
            or audit.get('not_propagated_reason')=='CURRENT_VALIDATED_HUMAN_EVIDENCE'):

        trace['effective_metadata']['penalty_reconciliation']={
            'state':'NO_ELIGIBLE_SOURCE_BOUND_CORRECTION','rubric_reexecuted':False,
            'score_changed':False,'trained_model_modified':False}
        return analysis,output,False
    from app.services.analytics_service import AnalyticsService as A
    updated=A.analyze_transcription(transcription,context,_apply_local_learning=False,
                                    _learned_attempt=observation if attempt_eligible else None,
                                    _learned_facts={'trace':trace} if agreement_eligible else None,
                                    _apply_status_policy=False)
    # Use the same already-observed source events. No second inference or
    # synthetic transcript, and no saved label/management note enters them.
    updated.metadata['conversation_facts']=deepcopy(trace['effective_metadata']['conversation_facts'])
    from app.conversation_core.sequential.interpreter import decision
    base={**source_base,'score':updated.compliance_score,
          'quality':updated.metadata['shared_classification']['clasificacion']}
    outcome=decision(trace,updated.metadata,context,transcription.duration_seconds,
                     base,transcription.text,transcription.segments)
    output['result'].update(outcome)
    after=trace['effective_metadata'].get('penalties') or []
    trace['effective_metadata']['penalty_reconciliation']={
        'state':'REEVALUATED_BY_EXISTING_RUBRIC','rubric_reexecuted':True,
        'score_before':analysis.compliance_score,'score_after':updated.compliance_score,
        'score_changed':analysis.compliance_score!=updated.compliance_score,
        'penalties_before':deepcopy(before),'penalties_after':deepcopy(after),
        'source_sha256':trace['source'],'evidence_indices':observation['resolution']['evidence'],
        'authority':'EXISTING_RUBRIC_WITH_SOURCE_BOUND_FACTS',
        'affected_rules':(['COLLECTION_ATTEMPT'] if attempt_eligible else [])+
            (['AGREEMENT_OBLIGATIONS','DATE_POLICY','AMOUNT_POLICY','STATUS'] if agreement_eligible else []),
        'agreement_input_consumed':bool((updated.metadata.get('negotiation_validation') or {}).get('learned_plan_input')),
        'penalty_ids_removed':sorted({p['id'] for p in before}-{p['id'] for p in after}),
        'penalty_ids_added':sorted({p['id'] for p in after}-{p['id'] for p in before}),
        'trained_model_modified':False,'weights_modified':False}
    return updated,output,True


def _key(value):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(value).lower())
                   if not unicodedata.combining(c)).replace(' ','_')


def management_note(context):
    """Read only explicit note columns on the already-linked relation row."""
    # Mismos alias que la captura manual (audit_context.MANUAL_FIELDS),
    # incluido 'nota': una nota capturada a mano no es NO_NOTE.
    aliases={'nota_gestion','notas_gestion','nota_del_gestor','nota_de_gestion','nota'}
    candidates=[]
    for scope,data in [('context',context),('datos_excel_original',context.get('datos_excel_original') or {})]:
        for key,value in data.items():
            if _key(key) in aliases and isinstance(value,str) and value.strip():
                candidates.append((scope+'.'+key,value.strip()))
    values={v for _,v in candidates}
    if len(values)>1:
        return None,{'state':'AMBIGUOUS_NOTE_COLUMNS','columns':[k for k,_ in candidates]}
    if not values:
        return None,{'state':'NO_NOTE','columns':[]}
    return next(iter(values)),{'columns':[k for k,_ in candidates]}


def verify_note(metadata, transcription, context, trace=None, outcome=None):
    """Run existing specialized literal verifier AFTER freezing interpretation.

    This is a source-transcript check, not acoustic verification or a new
    generative backend. It cannot alter score, penalties or classification.
    """
    note,origin=management_note(context)
    result={**origin,'classification_authority':False,'human_verified':False,
            'audio_verified':False,'scope':'ASR_SOURCE_AND_EXISTING_SPECIALIST',
            'source_sha256':hashlib.sha256(transcription.text.encode()).hexdigest(),
            'inference_executed_for_note':False}
    if note is not None:
        result['note_sha256']=hashlib.sha256(note.encode()).hexdigest()
        # Texto local para el reporte de la propia llamada (nunca se publica);
        # sin él el fragmento de respaldo no se puede contrastar.
        result['note_text']=note
        if trace is None:
            result.update(state='SPECIALIST_NOT_EXECUTED',claims=[])
        else:
            from app.conversation_core.sequential.interpreter import notes
            result.update(notes(note,transcription.text,outcome,trace))
            result['specialist_model_id']=trace.get('model')
            result['semantic_validation_complete']=False
    metadata['management_note_validation']=result
    n=metadata.get('negotiation_validation') or {}
    metadata['learned_financial_policy_route']={
        'accepted_schedule':deepcopy(n.get('accepted_schedule') or {}),
        'installment_validation':deepcopy(n.get('installment_validation') or {}),
        'installment_window':deepcopy(n.get('installment_window') or {}),
        'unresolved_accepted_plan':deepcopy(n.get('unresolved_accepted_plan') or {}),
        'authority':'EXISTING_MRS_NORMATIVE_VALIDATORS',
        'learned_multi_part_promotion_supported':True,
        'learned_multi_part_max_installments':3,
        'restructure_authorization_inferred':False}


def guard_agreement_applicability(metadata, trace):
    """Do not consume a new agreement before its existing rubric obligations.

    Date-policy validation alone does not execute receipt/payment-place rules.
    Preserve agreement as an outcome; leave quality pending if that evaluation
    never applied. This grants no inferred exception or invented deduction.
    """
    if (not trace['integration'].get('propagated')
            or (trace.get('resolution') or {}).get('intent')!='FIRME'
            or (metadata.get('convenio_payment_validation') or {}).get('applies') is True):
        return False
    financial=deepcopy(metadata.get('financial_review_validation') or {})
    financial.update(review_required=True,
        learned_agreement_obligations_pending=True,
        learned_agreement_obligations_reason='El especialista acredita un convenio propuesto; falta ejecutar sus obligaciones de comprobante y lugares de pago con la rúbrica MRS.')
    financial.setdefault('reason',financial['learned_agreement_obligations_reason'])
    metadata['financial_review_validation']=financial
    trace['integration']['agreement_obligations_pending']=True
    return True
