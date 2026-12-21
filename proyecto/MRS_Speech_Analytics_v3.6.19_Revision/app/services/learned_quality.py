"""Source-bound learned observations enter the unchanged MRS quality gate.

This adapter grants neither model authority over normative findings nor permission
to discard an unknown blocker. No rubric points or trained parameters are changed.
"""
from copy import deepcopy
import hashlib
import math

INTENTS_WITH_EVIDENCE = ('FIRME','TENTATIVO','RECHAZO','RECADO','NORECADO','DESCONOCE','REPORTADO')


def gate_duration(duration):
    # 0/None are the historical text container's unknown duration. Negative,
    # NaN and infinity remain visible to the existing INVALID_DURATION rule.
    if duration is None or duration == 0:
        return None
    try:
        return float(duration)
    except (TypeError, ValueError):
        return float('nan')


def bound_evidence(trace, resolution, text, segments=()):
    """Validate identity, source slices and event indices before any propagation."""
    if trace.get('source') != hashlib.sha256(text.encode()).hexdigest():
        raise ValueError('LEARNED_SOURCE_MISMATCH')
    events=trace.get('events') or []
    support=[]
    for i in resolution.get('evidence') or []:
        if type(i) is not int or not 0 <= i < len(events):
            raise ValueError('LEARNED_INDEX_INVALID')
        event=events[i]; ev=event.get('evidence') or {}
        lo,hi=ev.get('start'),ev.get('end')
        if (event.get('index')!=i or type(lo) is not int or type(hi) is not int
                or not 0<=lo<hi<=len(text) or text[lo:hi]!=ev.get('quote')
                or not event.get('coherent') or event.get('disputed')):
            raise ValueError('LEARNED_EVIDENCE_UNBOUND')
        times=[]
        # Only exact uniquely located ASR segments can supply timestamps.
        # Text offsets are never represented as seconds or speaker confirmation.
        for segment in segments or ():
            q=segment.get('text') or ''
            if q and text.count(q)==1:
                at=text.index(q)
                start,end=segment.get('start'),segment.get('end')
                if (at<hi and lo<at+len(q) and isinstance(start,(int,float))
                        and isinstance(end,(int,float)) and math.isfinite(start)
                        and math.isfinite(end) and 0<=start<end):
                    times.append({'start':start,'end':end,'scope':'ASR_SEGMENT_OVERLAP'})
        support.append({'event':i,**ev,'role':(event.get('fields') or {}).get('actor'),
                        'role_authority':'ESTIMATED_NOT_HUMAN_CONFIRMED',
                        'timestamps':times,'timestamps_available':bool(times)})
    return support


def learned_metadata(meta, resolution, plan, status, role, intent,
                     policy_negotiation_input=None, context_present=False, *,
                     grounded_events=None):
    combined=deepcopy(meta)
    indices=list((resolution or {}).get('evidence') or [])
    trace={'propagated':False,'evidence_indices':indices,'intent':intent,
           'role':role,'status':status,'contexto_excel_presente':bool(context_present),
           'reason':(resolution or {}).get('reason'),
           'firm_blockers':list((resolution or {}).get('firm_blockers') or []),
           'fields_updated':[],'safety_blockers_preserved':True,
           'rules_or_weights_changed':False,'unresolved_fields_preserved':[]}
    if (not indices or intent not in INTENTS_WITH_EVIDENCE
            or (resolution or {}).get('conflict') or grounded_events is None):
        trace['not_propagated_reason']='CONFLICT_OR_MISSING_GROUNDED_EVIDENCE'
        return combined,trace
    # These flags come from the current source-bound MRS validators, not
    # from saved labels or unverified records supplied to the specialist.
    human=[]
    for field in ('financial_review_validation','amount_recovery_validation'):
        if (meta.get(field) or {}).get('human_verified') is True:
            human.append(field)
    family=meta.get('family_contact_validation') or {}
    if family.get('valid') is True and family.get('user_confirmed') is True:
        human.append('family_contact_validation')
    recado=meta.get('recado_acceptance_validation') or {}
    if recado.get('present') is True and recado.get('valid') is True:
        human.append('recado_acceptance_validation')
    if human:
        trace.update(not_propagated_reason='CURRENT_VALIDATED_HUMAN_EVIDENCE',
                     current_human_fields_retained=human)
        return combined,trace
    # A simplified learned plan cannot overwrite an already validated
    # multi-part normative schedule or its authorized window.
    existing_schedule=(meta.get('negotiation_validation') or {}).get('accepted_schedule') or {}
    if intent=='FIRME' and existing_schedule.get('confirmed') and len(existing_schedule.get('amounts') or [])>1:
        trace['not_propagated_reason']='CURRENT_VALIDATED_MULTIPART_SCHEDULE'
        trace['normative_schedule_retained']=True
        return combined,trace
    events=grounded_events
    active=plan or {}
    # Consent must still be attached to the currently accepted plan, not just
    # to an arbitrary quote/index supplied by a caller.
    if intent=='FIRME':
        accepted=[e for e in events if e.get('index') in indices
                  and (e.get('fields') or {}).get('actor')=='TITULAR'
                  and e.get('payment_response')=='ACCEPTANCE'
                  and (e.get('fields') or {}).get('accion')=='COMPROMISO'
                  and (e.get('fields') or {}).get('negacion')!='SI'
                  and (e.get('fields') or {}).get('tiempo')!='PASADO'
                  and e.get('index') in active.get('history',[])
                  and e.get('response_to') in indices
                  and not e.get('conditional') and not e.get('question')
                  and not e.get('channel') and e.get('response_to') in active.get('history',[])]
        if (role!='TITULAR' or active.get('actor')!='TITULAR' or active.get('state')!='ACEPTADO'
                or active.get('conditions') or not accepted
                or (resolution or {}).get('firm_blockers')):
            trace['not_propagated_reason']='ACCEPTED_PLAN_NOT_BOUND'
            return combined,trace
        for field in ('amounts','dates'):
            if not active.get(field):
                trace['not_propagated_reason']='ACCEPTED_TERMS_MISSING'
                return combined,trace
    negotiation=dict(combined.get('negotiation_validation') or {})
    # Policy is calculated by MRS, never the learned classifier. Keep its
    # financial flags; never reset valid/review_required/reasons wholesale.
    if policy_negotiation_input:
        original=deepcopy(negotiation)
        negotiation.update(deepcopy(policy_negotiation_input))
        if original.get('valid') is False:
            negotiation['valid']=False
        if original.get('review_required'):
            negotiation['review_required']=True
        negotiation['reasons']=list(dict.fromkeys(
            list(original.get('reasons') or [])+list(negotiation.get('reasons') or [])))
        trace['fields_updated'].append('negotiation_validation.policy_input')
    negotiation.update(evidence_method='APRENDIZAJE_R78',
                       commitment_confirmed=intent=='FIRME')
    attempt=any((e.get('fields') or {}).get('actor')=='GESTOR'
                and (e.get('fields') or {}).get('accion')=='OFERTA'
                and e.get('index') in indices for e in events)
    if attempt:
        negotiation['negotiation_attempt_detected']=True
    if intent=='FIRME':
        negotiation.update(agreement_amount_confirmed=True,amount_confirmed=True,
                           payment_date_confirmed=True)
        negotiation['active_negotiation']={**(negotiation.get('active_negotiation') or {}),'kind':'ACCEPTED'}
    if negotiation.get('valid') is False or negotiation.get('review_required'):
        trace['unresolved_fields_preserved'].append('negotiation_validation')
    combined['negotiation_validation']=negotiation
    trace['fields_updated'].append('negotiation_validation')
    sv=dict(combined.get('status_validation') or {})
    if status:
        # Only a missing conversational outcome is resolved by a grounded
        # outcome. Unknown validation errors are preserved, not string-matched.
        missing=(sv.get('evidence_method')=='SIN_EVIDENCIA' and not sv.get('review_required'))
        sv.update(detected_status=status,learned_evidence_method='APRENDIZAJE_R78',
                  learned_evidence_indices=indices)
        if missing or not sv.get('evidence_method'):
            sv['evidence_method']='APRENDIZAJE_R78'
        if missing:
            sv.update(valid=True,reasons=[])
        excel=sv.get('excel_status')
        sv['matches']=None if not excel else excel==status
        sv['excel_relation']='PRESENTE' if excel else 'AUSENTE'
        if excel and excel!=status:
            sv['valid']=False
        combined['status_validation']=sv
        trace['fields_updated'].append('status_validation')
    if role in ('TITULAR','FAMILIAR','TERCERO'):
        combined['quality_contact_type']=role
        trace['fields_updated'].append('quality_contact_type')
    # No penalty is removed: its existing numeric impact and invalidating
    # flag must stay consistent with the original rubric score.
    trace['propagated']=True
    return combined,trace


def integrate(metadata,score,transcription,trace,resolution,plan,status,role,intent,
              policy=None,context_present=False):
    from app.services.quality_decision import evaluate_quality
    try:
        support=bound_evidence(trace,resolution,transcription.text,transcription.segments)
        if intent=='FIRME':
            for slot in (plan or {}).get('amounts',[])+(plan or {}).get('dates',[]):
                lo,hi=slot.get('start'),slot.get('end')
                if (slot.get('event') not in resolution.get('evidence',[])
                        or type(lo) is not int or type(hi) is not int
                        or not 0<=lo<hi<=len(transcription.text)
                        or transcription.text[lo:hi]!=slot.get('quote')):
                    raise ValueError('LEARNED_TERMS_UNBOUND')
        combined,audit=learned_metadata(metadata,resolution,plan,status,role,intent,
            policy_negotiation_input=(policy or {}).get('negotiation_input'),
            context_present=context_present,grounded_events=trace.get('events'))
    except (ValueError,TypeError,KeyError) as error:
        combined=deepcopy(metadata);support=[]
        audit={'propagated':False,'not_propagated_reason':str(error),
               'rules_or_weights_changed':False,'fields_updated':[]}
    # A refused positive promotion must not discard source-bound negative
    # evidence. Contradictory observations request review, never a penalty or
    # a violation inferred by the model.
    conflicts=set()
    for pair in (trace.get('memory') or {}).get('contradictions') or []:
        conflicts.update(pair)
    conflicts.update(e.get('index') for e in trace.get('events') or [] if e.get('disputed'))
    conflict_evidence=[]
    if resolution.get('conflict') and trace.get('source')==hashlib.sha256(transcription.text.encode()).hexdigest():
        events=trace.get('events') or []
        for i in conflicts:
            if type(i) is not int or not 0<=i<len(events):
                conflict_evidence=[];break
            q=events[i].get('evidence') or {};lo,hi=q.get('start'),q.get('end')
            if (type(lo) is not int or type(hi) is not int
                    or not 0<=lo<hi<=len(transcription.text)
                    or transcription.text[lo:hi]!=q.get('quote')):
                conflict_evidence=[];break
            conflict_evidence.append({'event':i,**deepcopy(q)})
    if conflict_evidence:
        validation=deepcopy(combined.get('financial_review_validation') or {})
        validation.update(review_required=True,learned_conflict_evidence=conflict_evidence)
        validation['reason']='Contradicción entre eventos aprendidos vinculados a la fuente; cotejar el contexto completo.'
        combined['financial_review_validation']=validation
    audit['source_bound_conflicts_propagated']=len(conflict_evidence)
    # Learned privacy is an alert, never PEN003 confirmation. Even when
    # outcome propagation is refused it must reach the normative gate.
    flags=(trace.get('privacy') or {}).get('possible_disclosures') or []
    if flags:
        privacy=deepcopy(combined.get('privacy_validation') or {})
        privacy.update(review_required=True,learned_alerts=deepcopy(flags))
        privacy.setdefault('reason','Información protegida con emisor/receptor pendientes de corroborar.')
        combined['privacy_validation']=privacy
    if audit.get('propagated'):
        previous=str(metadata.get('quality_contact_type') or '')
        previous_scope=('TITULAR' if previous=='TITULAR' else
                        'THIRD' if any(k in previous for k in ('TERCERO','FAMILIAR','NO CONOCEN')) else 'UNKNOWN')
        new_scope='TITULAR' if role=='TITULAR' else 'THIRD' if role in ('FAMILIAR','TERCERO') else 'UNKNOWN'
        if previous_scope!=new_scope:
            contact=deepcopy(combined.get('contact_conflict_validation') or {})
            contact.update(review_required=True,
                learned_scope_change={'before':previous_scope,'after':new_scope},
                reason='Cambio de interlocutor resuelto con aprendizaje; reevaluar controles dependientes de ese interlocutor antes de aprobar.')
            combined['contact_conflict_validation']=contact
        if intent=='DESCONOCE' and not (metadata.get('arco_validation') or {}).get('applies'):
            arco=deepcopy(combined.get('arco_validation') or {})
            arco.update(applies=True,valid=False)
            arco['reasons']=list(arco.get('reasons') or [])+[
                'Desconocimiento aprendido: falta validar el procedimiento ARCO para este interlocutor.']
            combined['arco_validation']=arco
    if audit.get('propagated') and intent=='FIRME' and (policy or {}).get('state')!='EVALUATED_BY_EXISTING_MRS_POLICY':
        financial=deepcopy(combined.get('financial_review_validation') or {})
        financial.update(review_required=True,
            learned_policy_state=(policy or {}).get('state','MISSING'),
            reason='Convenio aprendido pendiente de validar con fechas, importes y contexto normativo MRS.')
        combined['financial_review_validation']=financial
    before=metadata.get('shared_classification') or {}
    verdict=evaluate_quality(combined,score,duration_seconds=gate_duration(transcription.duration_seconds))
    audit.update(integration_revision='r78-source-bound-1',
        interpreter='integral.resolve/source-bound-events',
        learned_decision=deepcopy(resolution),evidence=support,model=trace.get('model'),source_sha256=trace.get('source'),
        quality_before=before.get('clasificacion'),quality_after=verdict['clasificacion'],
        quality_changed=before.get('clasificacion')!=verdict['clasificacion'],
        duration_unknown=gate_duration(transcription.duration_seconds) is None,
        quality_basis='CON_CONTEXTO_EXCEL' if context_present else 'SIN_CONTEXTO_EXCEL',
        blocking_codes=[f['code'] for f in verdict.get('decision_findings') or []
                        if f.get('severity') in ('REVIEW','CRITICAL')],
        review_reasons=[deepcopy(f) for f in verdict.get('decision_findings') or []
                        if f.get('severity') in ('REVIEW','CRITICAL','PENDING_ALERT')],
        privacy_alerts_propagated=len(flags),score_unchanged=True)
    combined['learned_integration']=audit
    combined['shared_classification']=verdict
    combined['final_result']=verdict['clasificacion']
    from app.services.context_evidence_policy import annotate_decision
    annotate_decision(combined,verdict)
    from app.services.quality_decision import compliance_status_for
    combined['compliance_status_after_decision']=compliance_status_for(verdict)
    return combined,verdict,audit



def record_final_decision(metadata, decision):
    """Keep the persisted learned trace coherent with the final product gate.

    Batch may add duration, output-label or Excel-link facts after inference.
    This synchronizes the audit only; it neither edits source evidence nor
    changes the normative decision or rubric score.
    """
    record=(metadata or {}).get('learned_conversation')
    if not record:
        return
    trace=record['trace']
    audit=trace['integration']
    audit.update(quality_after=decision['clasificacion'],
        quality_changed=decision['clasificacion']!=audit.get('quality_before'),
        blocking_codes=[f['code'] for f in decision.get('decision_findings') or []
                        if f.get('severity') in ('REVIEW','CRITICAL')],
        review_reasons=[deepcopy(f) for f in decision.get('decision_findings') or []
                        if f.get('severity') in ('REVIEW','CRITICAL','PENDING_ALERT')],
        final_product_gate_recorded=True)
    trace['normative_decision']=deepcopy(decision)
    record['result'].update(quality=decision['clasificacion'],score=decision['score'])
    record['normative_status']=(metadata.get('status_validation') or {}).get('detected_status')
    metadata['learned_integration']=audit
