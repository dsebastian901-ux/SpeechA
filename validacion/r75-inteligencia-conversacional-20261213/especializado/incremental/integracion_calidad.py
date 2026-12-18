"""Integración efectiva evidencia aprendida -> puerta de calidad MRS.

Puro (solo stdlib) para poder probarse sin el programa operativo.

No cambia reglas, penalizaciones, ponderaciones ni criterios de
acreditación: prepara el metadata que la misma puerta
``shared_quality_decision`` consume, sustituyendo SOLO los campos de
comprensión (estatus detectado, negociación, interlocutor, recado) que
la inteligencia entrenada resolvió con evidencia vinculada a la fuente.
Los bloqueos de seguridad (privacidad, ARCO, tarjeta, trato, amenazas,
lenguaje, esperas, fallas críticas y penalizaciones invalidantes) se
conservan intactos: la evidencia aprendida nunca los limpia.

La ausencia de contexto Excel no es una discrepancia: sin
``excel_status`` no se inventa coincidencia ni se penaliza por falta de
relación; se marca ``contexto_excel_presente=False`` para que el informe
separe comprensión (válida sin Excel) de calidad dependiente de contexto.
"""
from copy import deepcopy

INTENTS_WITH_EVIDENCE = (
    'FIRME', 'TENTATIVO', 'RECHAZO', 'RECADO', 'NORECADO', 'DESCONOCE',
    'REPORTADO')
# Penalizaciones de comprensión que la evidencia aprendida puede retirar
# del metadata combinado (el puntaje r74 no se recalcula: ponderaciones
# intactas). Ninguna penalización de seguridad está en esta lista.
LEARNED_CLEARABLE_PENALTIES = ('PEN_SIN_INTENTO_NEGOCIACION',)


def learned_metadata(meta, resolution, plan, status, role, intent,
                     policy_negotiation_input=None,
                     context_present=False):
    """Devuelve (combined, trace) para shared_quality_decision.

    Sin evidencia suficiente o con contradicción devuelve el metadata
    original sin propagar nada (trace['propagated']=False).
    """
    evidence = list((resolution or {}).get('evidence') or [])
    conflict = bool((resolution or {}).get('conflict'))
    trace = {
        'propagated': False,
        'evidence_indices': evidence,
        'intent': intent,
        'role': role,
        'status': status,
        'contexto_excel_presente': bool(context_present),
        'reason': (resolution or {}).get('reason'),
        'firm_blockers': list((resolution or {}).get('firm_blockers') or []),
        'fields_updated': [],
        'safety_blockers_preserved': True,
        'rules_or_weights_changed': False,
    }
    if not evidence or intent not in INTENTS_WITH_EVIDENCE or conflict:
        trace['not_propagated_reason'] = (
            'contradiccion' if conflict else
            'sin_evidencia_vinculada' if not evidence else
            'intencion_incieta')
        return deepcopy(meta), trace

    combined = deepcopy(meta)
    updated = trace['fields_updated']
    amounts = list((plan or {}).get('amounts') or [])
    dates = list((plan or {}).get('dates') or [])

    # --- Negociación: resultado aprendido con términos vinculados ---
    negotiation = dict(combined.get('negotiation_validation') or {})
    if policy_negotiation_input:
        negotiation.update(policy_negotiation_input)
        updated.append('negotiation_validation.policy_input')
    negotiation.update(
        valid=True,
        review_required=False,
        reasons=[],
        evidence_method='APRENDIZAJE_R77',
        negotiation_attempt_detected=True,
        commitment_confirmed=intent == 'FIRME',
        agreement_amount_confirmed=bool(amounts),
        amount_confirmed=bool(amounts),
        payment_date_confirmed=bool(dates),
    )
    if intent == 'FIRME':
        negotiation['active_negotiation'] = {
            **(negotiation.get('active_negotiation') or {}),
            'kind': 'ACCEPTED'}
    # Se conservan campos de seguridad/fecha grave ya presentes
    # (liquidation_offer_review_required, promise_date, etc.): la
    # evidencia aprendida no los borra.
    combined['negotiation_validation'] = negotiation
    updated.append('negotiation_validation')

    # --- Estatus/dictaminación aprendida ---
    status_validation = dict(combined.get('status_validation') or {})
    excel_status = status_validation.get('excel_status')
    if status:
        status_validation.update(detected_status=status,
                                 evidence_method='APRENDIZAJE_R77')
        if not excel_status:
            # Sin relación Excel: ni coincidencia inventada ni
            # discrepancia penalizada; estatus acreditado por la
            # conversación misma.
            status_validation.update(matches=None, valid=True, reasons=[],
                                     excel_relation='AUSENTE')
        elif excel_status == status:
            status_validation.update(matches=True, valid=True, reasons=[])
        else:
            # Discrepancia real con Excel: permanece para la puerta y
            # su lógica de etiqueta corregida; no se fuerza.
            status_validation.update(matches=False)
        combined['status_validation'] = status_validation
        updated.append('status_validation')

    # --- Interlocutor resuelto ---
    if role in ('TITULAR', 'FAMILIAR', 'TERCERO'):
        combined['quality_contact_type'] = role
        updated.append('quality_contact_type')

    # --- Recado/familia acreditados por evidencia aprendida ---
    if intent == 'RECADO':
        for field in ('recado_acceptance_validation',
                      'family_contact_validation'):
            value = dict(combined.get(field) or {})
            if value.get('review_required'):
                value.update(review_required=False,
                             evidence_method='APRENDIZAJE_R77')
                combined[field] = value
                updated.append(field)

    # --- Penalización de comprensión retirada solo con evidencia ---
    penalties = combined.get('penalties') or []
    kept = [p for p in penalties
            if not (isinstance(p, dict)
                    and p.get('id') in LEARNED_CLEARABLE_PENALTIES)]
    if len(kept) != len(penalties):
        combined['penalties'] = kept
        updated.append('penalties.PEN_SIN_INTENTO_NEGOCIACION')

    trace['propagated'] = True
    return combined, trace


def gate_duration(duration):
    """Duración para la puerta: desconocida (None) no es inválida.

    El histórico de texto no tiene duración de audio; pasar 0 hacía que
    la puerta marcara INVALID_DURATION en las 737 conversaciones y la
    calidad quedara idéntica a r74 sin importar la comprensión. Con
    duración real positiva se pasa tal cual y la regla aplica igual.
    """
    try:
        value = float(duration)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None
