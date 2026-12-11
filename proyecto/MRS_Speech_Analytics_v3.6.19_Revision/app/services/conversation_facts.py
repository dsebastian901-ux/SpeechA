"""Shared, source-bound evidence for one evaluation; never a saved verdict.

Extractors retain their operational guards. Consumers receive independent
copies of the SAME extraction, rather than reinterpreting/mutating an earlier
consumer's evidence. No Excel label, expected result or cross-call cache.
"""
from copy import deepcopy
from functools import wraps
import hashlib
import inspect
import re
from time import perf_counter

from app.services.conversation_cache import current_cache

MAX_ENTRIES = 512


def _freeze(value):
    if isinstance(value, dict):
        return ('dict', tuple(sorted((str(k), _freeze(v)) for k, v in value.items())))
    if isinstance(value, (list, tuple)):
        return (type(value).__name__, tuple(_freeze(v) for v in value))
    if isinstance(value, set):
        return ('set', frozenset(_freeze(v) for v in value))
    return (type(value).__name__, value)


def shared_evidence(function):
    """Memoize pure evidence, including roles/timestamps, within one call only.

    Full content keys deliberately detect changed segments and dates. A cache
    hit is computational reuse, NOT another independent acoustic source.
    """
    signature = inspect.signature(function)
    name = function.__module__.rsplit('.', 1)[-1] + '.' + function.__name__

    @wraps(function)
    def evaluate(*args, **kwargs):
        cache = current_cache()
        if cache is None:
            return function(*args, **kwargs)
        bound = signature.bind(*args, **kwargs)
        bound.apply_defaults()
        key = (name, _freeze(bound.arguments))
        evidence = cache.setdefault('shared_evidence', {})
        metrics = cache.setdefault('fact_metrics', {}).setdefault(name,
            {'computed': 0, 'reused': 0, 'compute_seconds': 0.0})
        if key in evidence:
            metrics['reused'] += 1
            return deepcopy(evidence[key])
        started = perf_counter()
        result = function(*args, **kwargs)
        metrics['computed'] += 1
        metrics['compute_seconds'] += perf_counter() - started
        if len(evidence) < MAX_ENTRIES:
            evidence[key] = deepcopy(result)
        return result
    return evaluate


def metrics():
    cache = current_cache() or {}
    return {'extractors': deepcopy(cache.get('fact_metrics', {})),
            'entries': len(cache.get('shared_evidence', {})),
            'limit': MAX_ENTRIES, 'lifetime': 'SINGLE_EVALUATION',
            'independent_acoustic_sources_added': 0}


def ledger(text, segments=(), *, context_validation=None, active_negotiation=None):
    """Chronological facts with traceable relations, not approval decisions.

    A later decision supersedes an earlier decision only in the same dialogue
    area and payment object. Contradictory readings of one turn stay distinct
    from chronological changes of mind. Segment bounds are not word timing.
    """
    from app.services.conversation_evidence import normalize
    from app.services.conversation_timeline import turns
    from app.services.payment_lifecycle import payment_decision_events, financial_response_events, PAST, QUOTE, CONDITION
    from app.services.message_workflow import receipt_events, absent_message_offer_events
    from app.services.negotiation_chronology import payment_method_only
    source = normalize(text)
    timeline = turns(text, segments)
    facts = []
    for row in timeline:
        value = row['text']
        from app.services.speech_scope import instructional_rehearsal
        intention = ('INSTRUCTION_REHEARSAL' if instructional_rehearsal(value, len(value.rstrip('.!?; ')))
                     else 'HISTORY' if PAST.search(value) else 'QUOTED_OR_HYPOTHETICAL' if QUOTE.search(value)
                     else 'CONDITIONAL' if CONDITION.search(value) else 'QUESTION' if '?' in value else 'STATEMENT')
        facts.append({'id': '', 'kind': 'UTTERANCE', 'intention': intention,
            'object': 'UNRESOLVED', 'position': row['start'], 'end': row['end'],
            'dialogue_area': row['area'], 'speaker_role': row['contextual_role'],
            'attribution_source': row['attribution_source'],
            'attribution_certainty': 'EXPLICIT_TEXT' if row['explicit_role'] != 'NO DETERMINADO'
                else 'CONTEXTUAL' if row['contextual_role'] != 'NO DETERMINADO' else 'UNKNOWN',
            'acoustic_voice_confirmed': False, 'text_evidence': value,
            'segment_start': row['segment_start'], 'segment_end': row['segment_end'],
            'timing_source': row['timing_source'],
            'negated': bool(re.search(r'\b(?:no|nunca|jamas)\b', value)),
            'conditional': bool(CONDITION.search(value)),
            'validity': 'OBSERVED_NOT_AUTOMATICALLY_ASSERTED', 'relations': [],
            'contradictions': [], 'corrections': []})
    collections = [('PAYMENT_DECISION', payment_decision_events(text, segments)),
                   ('PAYMENT_RESPONSE', financial_response_events(text, segments)),
                   ('MESSAGE_RECEIPT', receipt_events(text, segments) + absent_message_offer_events(text, segments))]
    from app.services.document_request_facts import document_requests, DEATH_DOCUMENT
    from app.services.operational_script_evidence import RECEIPT
    for document_type, pattern in [('DEATH_DOCUMENT', DEATH_DOCUMENT), ('PAYMENT_RECEIPT', RECEIPT)]:
        collections.append(('DOCUMENT_REQUEST', [dict(e, document_type=document_type)
            for e in document_requests(text, segments, pattern)]))
    for kind, events in collections:
        for event in events:
            evidence = str((event.get('phrase') if kind == 'DOCUMENT_REQUEST' else None)
                or event.get('evidence') or event.get('text') or '')
            position = event.get('position')
            # Do not attach a repeated phrase to its first occurrence by guess.
            if not isinstance(position, int):
                needle = normalize(evidence)
                at = source.find(needle) if needle else -1
                position = at if at >= 0 and source.find(needle, at + 1) < 0 else None
            row = next((r for r in timeline if position is not None
                        and r['start'] <= position < r['end']), {})
            if kind in {'PAYMENT_DECISION', 'PAYMENT_RESPONSE'}:
                text_end = event.get('end')
            else:
                needle = normalize(evidence)
                text_end = (position + len(needle) if position is not None and needle
                    and source.startswith(needle, position) else event.get('end_position', event.get('normalized_end')))
            role = event.get('speaker_role') or row.get('contextual_role') or 'NO DETERMINADO'
            if role == 'NO DETERMINADO':
                role = event.get('contextual_role') or row.get('contextual_role', role)
            method_only = payment_method_only(evidence)
            intent = ('ACCEPTANCE' if event.get('accepted') else 'REJECTION' if event.get('declined')
                      else 'CONDITIONAL' if event.get('conditional') else kind)
            fact = {'id': '', 'kind': kind, 'intention': intent,
                'object': 'PAYMENT_METHOD' if method_only else 'MESSAGE' if kind == 'MESSAGE_RECEIPT'
                    else event.get('document_type') if kind == 'DOCUMENT_REQUEST' else 'PAYMENT',
                'position': position, 'end': text_end, 'dialogue_area': row.get('area'),
                'speaker_role': role,
                'attribution_source': event.get('attribution_source') or row.get('attribution_source', 'UNATTRIBUTED'),
                'attribution_certainty': 'EXPLICIT_TEXT' if row.get('explicit_role') not in {None, 'NO DETERMINADO'}
                    else 'CONTEXTUAL' if role != 'NO DETERMINADO' else 'UNKNOWN',
                'acoustic_voice_confirmed': False,
                'text_evidence': evidence, 'extraction_method': event.get('method'),
                'values': {k: deepcopy(event[k]) for k in ('amount', 'amounts', 'date_evidence',
                    'amount_text', 'date', 'installment', 'document_type') if k in event},
                'segment_start': row.get('segment_start'), 'segment_end': row.get('segment_end'),
                'timing_source': 'ASR_SEGMENT_BOUNDS_NOT_WORD_TIMING',
                'negated': bool(event.get('declined')), 'conditional': bool(event.get('conditional')),
                'validity': 'OBSERVED', 'relations': [], 'contradictions': [], 'corrections': []}
            facts.append(fact)
    facts.sort(key=lambda f: (f['position'] is None, f['position'] or 0, f['kind']))
    previous = {}
    for i, fact in enumerate(facts, 1):
        fact['id'] = 'F%04d' % i
        if (fact['kind'] != 'PAYMENT_DECISION' or fact['object'] != 'PAYMENT'
                or fact['position'] is None or fact['speaker_role'] == 'NO DETERMINADO'):
            continue
        scope = (fact['dialogue_area'], fact['speaker_role'])
        old = previous.get(scope)
        if old and old['position'] == fact['position'] and old['intention'] != fact['intention']:
            fact['contradictions'].append(old['id']); old['contradictions'].append(fact['id'])
        elif old:
            old['validity'] = 'SUPERSEDED_IN_DIALOGUE'
            old['corrections'].append(fact['id'])
            fact['relations'].append({'type': 'LATER_DECISION', 'fact': old['id']})
        fact['validity'] = 'LATEST_OBSERVED_IN_SCOPE'
        previous[scope] = fact
    validation = context_validation or {}
    # Only the production validator can admit recovery facts. Keeping rejected
    # records as diagnostics must never promote them to consumable evidence.
    corroborated = deepcopy(validation.get('fact_validations') or []) if validation.get('valid') else []
    utterances = [f for f in facts if f['kind'] == 'UTTERANCE']
    for fact in facts:
        if fact['kind'] == 'UTTERANCE' or fact['position'] is None:
            continue
        for row in utterances:
            if row['position'] <= fact['position'] < row['end']:
                fact['relations'].append({'type': 'EXTRACTED_FROM', 'fact': row['id']})
                break
    return {'schema': 1, 'source_text_sha256': hashlib.sha256(str(text).encode()).hexdigest(),
        'source': 'TRANSCRIPT_AND_VALIDATED_RECOVERY_NOT_EXCEL_LABEL',
        'facts': facts, 'corroborated_audio_groups': corroborated,
        'active_negotiation': deepcopy(active_negotiation or {}),
        'acoustic_voice_confirmed': False, 'classification_authority': False}
