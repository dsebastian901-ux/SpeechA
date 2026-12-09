"""Dependencias de corroboración: evidencia inválida nunca es respaldo favorable."""


def unresolved_dependencies(metadata, *, include_valid=False):
    context = metadata.get('context_audio_validation') or {}
    if not context.get('present') or (context.get('valid') and not include_valid):
        return []
    required = set(context.get('required_findings') or [])
    required.update(metadata.get('context_recovery_requirements') or [])
    contact = metadata.get('contact_validation') or {}
    negotiation = metadata.get('negotiation_validation') or {}
    source = str(contact.get('source') or '')
    if source == 'LOCAL_AUDIO_CONTEXT':
        required.add('UNIDENTIFIED_CONTACT')
    if (negotiation.get('source') or '') == 'LOCAL_AUDIO_CONTEXT':
        required.add('NEGOTIATION_INVALID_OR_UNCERTAIN')
    lifecycle_codes={'CONTEXT_AUDIO_THIRD_REQUIRED','CONTEXT_AUDIO_THIRD_FAILED','CONTEXT_AUDIO_THIRD_INSUFFICIENT','CONTEXT_AUDIO_UNVERIFIED'}
    lifecycle=required.intersection(lifecycle_codes)
    required=required-lifecycle_codes
    unresolved = []
    for code in sorted(required):
        independent = False
        if code == 'UNIDENTIFIED_CONTACT':
            independent = bool(contact.get('confirmed') and source != 'LOCAL_AUDIO_CONTEXT')
        elif code in {'RECEIPT_UNCERTAIN'}:
            receipt = metadata.get('convenio_payment_validation') or {}
            independent = bool(receipt.get('receipt_request_evidence') and
                               not receipt.get('receipt_request_review_required') and
                               receipt.get('receipt_evidence_source') != 'LOCAL_AUDIO_CONTEXT')
        elif code in {'NEGOTIATION_INVALID_OR_UNCERTAIN', 'FINANCIAL_CONFIRMATION',
                      'PAYMENT_OUTCOME_NOT_CONFIRMED'}:
            independent = bool(negotiation.get('valid') and not negotiation.get('review_required')
                               and negotiation.get('amount_confirmed') and
                               negotiation.get('commitment_confirmed') and
                               negotiation.get('promise_date_confirmed_from_call') and
                               negotiation.get('source') != 'LOCAL_AUDIO_CONTEXT')
        elif code == 'UNCERTAIN_DISCLOSURE':
            privacy = metadata.get('privacy_validation') or {}
            independent = bool(not privacy.get('review_required') and
                               ((contact.get('confirmed') and source != 'LOCAL_AUDIO_CONTEXT')
                                or privacy.get('confirmed_disclosure')))
        elif code in {'STATUS_INVALID', 'STATUS_NOT_CONFIRMED'}:
            # La etiqueta puede resolverse independientemente. Nunca exime
            # las obligaciones financieras/de seguridad de la misma lista.
            status = metadata.get('status_validation') or {}
            independent = bool(status.get('detection_confidence') == 'ALTA' and
                               status.get('evidence') and not status.get('review_required'))
        elif code in {'CONVENIO_OUTCOME_CONFLICT','MESSAGE_RECEIPT_NOT_CONFIRMED','MESSAGE_BODY_NOT_CONFIRMED'}:
            status=metadata.get('status_validation')or{}
            workflow=metadata.get('message_workflow_validation')or{}
            if code=='CONVENIO_OUTCOME_CONFLICT':
                independent=bool(status.get('detection_confidence')=='ALTA'and status.get('evidence')and not status.get('review_required'))
            else:independent=bool(workflow.get('complete'))
        elif code=='CARD_REFERENCE':
            card=metadata.get('card_validation')or{}
            independent=bool(card.get('result')=='TARJETA CORRECTA'and card.get('evidence'))
        elif code=='UNCERTAIN_CONFRONTATION':
            treatment=metadata.get('treatment_validation')or{}
            independent=bool(treatment and not treatment.get('confrontation_review_required'))
        elif code=='WAIT_WITHOUT_RESUMPTION':
            wait=metadata.get('wait_validation')or{}
            independent=bool(wait and not wait.get('review_required'))
        elif code=='MISTREATMENT_REPORT':
            treatment=metadata.get('treatment_validation')or{}
            independent=bool(treatment and not treatment.get('mistreatment_report_evidence'))
        elif code in {'CALLBACK_NOT_DELIVERED','LIQUIDATION_UNATTRIBUTED','HOME_WARNING_UNATTRIBUTED','PAYMENT_DESTINATION'}:
            if code=='CALLBACK_NOT_DELIVERED':
                delivery=metadata.get('message_delivery_validation')or{}
                independent=bool(delivery and not delivery.get('review_required'))
            elif code=='LIQUIDATION_UNATTRIBUTED':independent=bool(not negotiation.get('liquidation_offer_review_required'))
            elif code=='HOME_WARNING_UNATTRIBUTED':
                warning=metadata.get('home_recovery_warning')or{}
                independent=bool(warning and not warning.get('review_required'))
            else:
                ids={p.get('id')for p in metadata.get('penalties',[])if isinstance(p,dict)}
                independent=bool(metadata.get('convenio_payment_validation')and not ids.intersection({'PEN_CONV_FRAUDE','PEN_CONV_TRANSFER_REV'}))
        elif code=='ARCO_INCOMPLETE':
            arco=metadata.get('arco_validation')or{}
            independent=bool((arco.get('valid')and arco.get('complete_procedure')and arco.get('source')!='LOCAL_AUDIO_CONTEXT')or
                             (arco.get('applies')is False and not arco.get('holder_rights_request')))
        elif code=='ARCO_HOLDER_REQUEST_PENDING':
            arco=metadata.get('arco_validation')or{}
            independent=bool(arco.get('holder_rights_request') and arco.get('holder_rights_valid')
                             and arco.get('source')!='LOCAL_AUDIO_CONTEXT')
        elif code=='RECOVERED_AMOUNT_UNVERIFIED':
            review=metadata.get('amount_recovery_validation')or{}
            independent=bool(review.get('human_review_record')and review.get('valid')and
                             not review.get('review_required'))
        if not independent:
            unresolved.append(code)
    # Lifecycle is historical bookkeeping, not another independent fact.
    # Only resolved specific source dependencies can close its invalid record.
    if lifecycle and (unresolved or not(context.get('required_findings')and required)):
        unresolved.extend(sorted(lifecycle))
    return sorted(set(unresolved))


def obsolete_listening_lifecycle(metadata):
    """Execution bookkeeping cannot overrule independently resolved source rules.

    New conflicting or safety evidence still vetoes this closure. This does
    not make an insufficient reading consumable, valid or human-verified.
    """
    context=metadata.get('context_audio_validation')or{}
    lifecycle={'CONTEXT_AUDIO_THIRD_REQUIRED','CONTEXT_AUDIO_THIRD_FAILED',
               'CONTEXT_AUDIO_THIRD_INSUFFICIENT','CONTEXT_AUDIO_UNVERIFIED'}
    specific=set(context.get('required_findings')or[])-lifecycle
    if not context.get('valid') or not specific or context.get('risks'):
        return False
    if context.get('contradictory_fact_rules') or context.get('primary_conflicting_fact_rules'):
        return False
    return not unresolved_dependencies(metadata, include_valid=True)


def pending_third_recovery(metadata):
    context=metadata.get('context_audio_validation')or{}
    return bool(context.get('valid')and context.get('third_listening_pending')
                and not obsolete_listening_lifecycle(metadata))


def confirmed_fact(context, rule):
    """Solo el validador vigente y una vinculación válida habilitan consumo."""
    from app.services.context_fact_consensus import VALIDATOR_REVISION
    if not context.get('valid') or context.get('validator_revision') != VALIDATOR_REVISION:
        return None
    # New validators attach lifecycle to each group. Legacy records without
    # it retain their existing conservative global guard.
    scoped = all('third_listening_state' in g for g in context.get('fact_validations') or [])
    if not scoped:
        pending_keys = ('third_listening_pending', 'third_listening_failed',
                        'third_listening_insufficient', 'primary_conflicting_fact_rules')
        for key in pending_keys:
            pending = context.get(key)
            if pending and not (rule == 'PAYMENT_PLAN' and isinstance(pending, list)
                                and all(p == 'callback' for p in pending)):
                return None
        if rule == 'PAYMENT_PLAN' and context.get('contradictory_fact_rules'):
            return None
    if context.get('recovery_location_confirmed')is False:
        return None
    candidates=[]
    groups=context.get('fact_validations')or[]
    if rule=='PAYMENT_PLAN':
        # Chronologically separate exchanges are not votes about one event.
        # Ignore an earlier refusal only if the entire later confirmed
        # exchange is after it. Overlap or incompatible decodes still veto.
        positive=[g for g in groups if any(r['rule']==rule and r['state']=='CONFIRMADO'for r in g.get('rules',[]))]
        latest=max(positive,key=lambda g:g.get('window_start',-1),default=None)
        if latest is not None and latest.get('window_start')is not None:
            groups=[g for g in groups if g.get('window_end',float('inf'))>=latest['window_start']]
    for group in groups:
        if (rule in {'PAYMENT_PLAN','AMOUNT','PAYMENT_DATE'} and group.get('purpose') == 'financial'
                and group.get('usable_readings', 0) < 2
                and (not group.get('source_relevant_rules') or rule in group['source_relevant_rules'])):
            return None
        from app.services.context_rule_scope import usable_group
        pertinent = [r for r in group.get('rules', []) if r['rule'] == rule and
                     (r.get('matching_evidence') or r.get('contradictory_evidence'))]
        if scoped and pertinent and not usable_group(group, rule):
            return None
        for result in group.get('rules') or []:
            if result['rule'] != rule:continue
            if result['state']in{'CONTRADICTORIO','DESCARTADO_CON_EVIDENCIA'}:
                return None
            if result['state']=='CONFIRMADO':candidates.append(result)
    if not candidates:return None
    from app.services.context_audio_recovery import digest
    values={digest(e['value'])for r in candidates for e in r['matching_evidence']}
    cumulative = rule in {'OFFENSE','HOME_WARNING','CONFRONTATION','INTERLOCUTOR_HOSTILITY','DISCLOSURE','PAYMENT_PLACES'}
    if len(values) != 1 and not cumulative:
        return None
    merged = dict(candidates[0])
    merged['matching_evidence'] = [e for c in candidates for e in c['matching_evidence']]
    return merged


def annotate_decision(metadata, decision):
    """Explicar qué regla se resolvió, con qué hecho y qué bloqueos continúan."""
    context=metadata.get('context_audio_validation')or{}
    if not context.get('present'):return
    context['lifecycle_resolved_by_independent_primary_rules']=obsolete_listening_lifecycle(metadata)
    context['classification_after']=decision['clasificacion']
    context['decision_justification']=decision['motivo']
    remaining={f['code']for f in decision.get('decision_findings',[])if
               f['severity']in{'REVIEW','CRITICAL','PENDING_ALERT'}}
    consumed=[]
    receipt=metadata.get('convenio_payment_validation')or{}
    if receipt.get('receipt_evidence_source')=='LOCAL_AUDIO_CONTEXT':consumed.append(('RECEIPT_REQUEST','RECEIPT_UNCERTAIN'))
    if (metadata.get('arco_validation')or{}).get('source')=='LOCAL_AUDIO_CONTEXT':consumed.append(('ARCO','ARCO_INCOMPLETE'))
    if (metadata.get('contact_validation')or{}).get('source')=='LOCAL_AUDIO_CONTEXT':consumed.append(('IDENTITY','UNIDENTIFIED_CONTACT'))
    if (metadata.get('negotiation_validation')or{}).get('reviewed_payment_plan'):
        consumed.extend(('PAYMENT_PLAN',code)for code in ['CONVENIO_OUTCOME_CONFLICT',
            'PAYMENT_OUTCOME_NOT_CONFIRMED','NEGOTIATION_INVALID_OR_UNCERTAIN','STATUS_INVALID'])
        for outcome in context.get('outcomes')or[]:
            if outcome.get('purpose')!='financial':continue
            if any(f.get('rule')=='PAYMENT_PLAN'and f.get('state')=='CONFIRMADO'
                   for f in (outcome.get('consensus')or{}).get('rules',[])):
                outcome['result']='PLAN_DE_PAGO_CORROBORADO'
                outcome['reason']='Importe y fecha propios corroborados; calidad y seguridad se evalúan por separado.'
    recovered_plan = (metadata.get('negotiation_validation') or {}).get('reviewed_payment_plan') or {}
    if recovered_plan.get('method') == 'CAMPOS_CORROBORADOS_DEL_MISMO_INTERCAMBIO':
        for field in ('AMOUNT','PAYMENT_DATE'):
            consumed.extend((field, code) for code in ['CONVENIO_OUTCOME_CONFLICT',
                'PAYMENT_OUTCOME_NOT_CONFIRMED','NEGOTIATION_INVALID_OR_UNCERTAIN','STATUS_INVALID'])
    for group in context.get('fact_validations')or[]:
        for fact in group.get('rules')or[]:
            fact['resolves_codes']=[code for rule,code in consumed if rule==fact['rule']and code not in remaining]
            fact['blocking_effect']=('RESUELTO_POR_REGLA_ESPECIFICA'if fact['resolves_codes']else
                'CONSERVADO'if remaining else 'SIN_BLOQUEO_INDEPENDIENTE')
    context['remaining_blocking_codes']=sorted(remaining)
