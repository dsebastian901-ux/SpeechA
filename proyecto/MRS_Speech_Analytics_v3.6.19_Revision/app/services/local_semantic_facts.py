"""Local neural dependency analysis supplies source-bound acts, never verdicts.

A configured local spaCy Spanish model is optional. There are no downloads or
remote inference. Negated/reported/conditional actions stay in the fact store
but cannot supply positive evidence. Context is not acoustic voice identity.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from threading import RLock
import re
from time import perf_counter

from app.services.conversation_cache import current_cache
from app.services.conversation_facts import shared_evidence

_PATH = ContextVar('mrs_semantic_model_path', default=None)
_LOCK = RLock()
_MODEL = None
_MODEL_PATH = None


@contextmanager
def local_model(path):
    """Scoped local configuration for acceptance tests; no saved user changes."""
    token = _PATH.set(str(path) if path else '')
    try:
        yield
    finally:
        _PATH.reset(token)


def configured_path():
    selected = _PATH.get()
    if selected is not None:
        return selected
    # Comparative acceptance did not establish a general operational gain.
    # Do not select an additional production model merely because files exist.
    return ''


def _load(path):
    global _MODEL, _MODEL_PATH
    path = Path(path).expanduser().resolve()
    if not path.is_dir() or not (path / 'meta.json').is_file():
        return None
    if _MODEL_PATH == str(path):
        return _MODEL
    import json
    meta = json.loads((path / 'meta.json').read_text(encoding='utf-8'))
    if not isinstance(meta, dict):
        raise ValueError('Invalid local semantic metadata')
    if meta.get('lang') != 'es' or meta.get('name') not in {'core_news_sm', 'core_news_md'}:
        raise ValueError('Unsupported local Spanish semantic model')
    import spacy
    model = spacy.load(path, exclude=['ner'])
    if not {'parser', 'morphologizer', 'lemmatizer'} <= set(model.pipe_names):
        raise ValueError('Incomplete local semantic model')
    _MODEL, _MODEL_PATH = model, str(path)
    return model


def evidence(text, segments=()):
    return _extract(text, segments, configured_path())


@shared_evidence
def _extract(text, segments, model_path):
    from app.services.conversation_evidence import normalize, _role_at, sentence_evidence
    from app.services.speech_scope import nonassertive_prefix, instructional_rehearsal
    started = perf_counter()
    result = {'backend': 'LOCAL_NEURAL_DEPENDENCY_ES', 'state': 'NO_LOCAL_MODEL',
              'facts': [], 'acoustic_identity_confirmed': False}
    if not model_path or not Path(model_path).is_dir():
        return result
    source = normalize(text)
    # Preserve accents for the trained lemmatizer, align all evidence back to
    # the canonical source rather than guessing offsets from a different text.
    units = sentence_evidence(text, segments)
    try:
        with _LOCK:
            model = _load(model_path)
            if model is None:
                return result
            docs = list(model.pipe([unit['text'] for unit in units], batch_size=16))
            result['model'] = dict(name=model.meta['name'], version=model.meta['version'])
    except (ImportError, OSError, ValueError) as error:
        result.update(state='LOCAL_MODEL_UNAVAILABLE', error_type=type(error).__name__)
        return result
    documents = {'comprobante', 'ticket', 'recibo', 'acta', 'certificado', 'identificacion'}
    delivery = {'enviar', 'mandar', 'remitir', 'compartir', 'adjuntar', 'anexar', 'facilitar',
                'acercar', 'proporcionar', 'entregar', 'hacer', 'necesitar', 'solicitar', 'pedir'}
    relay = {'transmitir', 'comunicar', 'pasar', 'llevar', 'entregar', 'avisar', 'comentar'}
    pay = {'pagar', 'abonar', 'depositar', 'cubrir', 'liquidar', 'saldar'}
    source_cursor = 0
    for unit, doc in zip(units, docs):
        unit_at = source.find(normalize(unit['text']), source_cursor)
        if unit_at < 0:continue
        positions = {}; cursor = unit_at
        unit_end = unit_at + len(normalize(unit['text']))
        for token in doc:
            token_text = normalize(token.text)
            at = source.find(token_text, cursor, unit_end) if token_text else -1
            if at >= 0:
                positions[token.i] = (at, at + len(token_text)); cursor = at + len(token_text)
        source_cursor = unit_end
        for sentence in doc.sents:
            tokens = [t for t in sentence if t.i in positions]
            if not tokens:
                continue
            start, end = positions[tokens[0].i][0], positions[tokens[-1].i][1]
            value = source[start:end]
            for verb in tokens:
                lemma = normalize(verb.lemma_)
                if verb.pos_ not in {'VERB', 'AUX'} or lemma not in delivery | relay | pay:
                    continue
                # Limit arguments/negation to THIS predicate, not a later correction.
                scope = [t for t in verb.subtree if t.sent == sentence and t.i in positions
                    and not any(a != verb and a.pos_ == 'VERB' for a in t.ancestors
                        if verb in list(a.ancestors))]
                children = list(verb.children)
                negative = any(normalize(c.text) in {'no', 'nunca', 'jamas'} for c in children)
                negative |= any(normalize(c.text) in {'no', 'nunca', 'jamas'}
                    for aux in children if aux.dep_ in {'aux', 'aux:pass'} for c in aux.children)
                conditional = 'Cnd' in verb.morph.get('Mood') or bool(re.search(r'\b(?:si puedo|si tengo|tal vez|a lo mejor|intentare|tratare)\b', value))
                quote = nonassertive_prefix(value, positions[verb.i][0]-start) or instructional_rehearsal(value, positions[verb.i][0]-start)
                quote |= any(normalize(a.lemma_) in {'decir', 'indicar', 'pedir', 'prometer', 'comentar', 'explicar', 'recordar'}
                    and set(a.morph.get('Tense')) & {'Past', 'Imp'} for a in verb.ancestors)
                questioning = '?' in value or '¿' in value
                persons = set(verb.morph.get('Person'))
                for c in children:
                    if c.dep_.startswith('nsubj'):
                        persons.update(c.morph.get('Person'))
                nouns = {normalize(t.lemma_) for t in scope}
                role = _role_at(text, segments, positions[verb.i][0])
                base = {'position': positions[verb.i][0], 'end_position': end,
                    'source_start': start, 'source_end': end, 'text': value,
                    'speaker_role': role, 'lemma': lemma, 'object_lemmas': sorted(nouns & documents),
                    'negative': bool(negative),
                    'conditional': bool(conditional), 'reported_or_rehearsed': bool(quote),
                    'question': questioning, 'method': 'NEURAL_DEPENDENCY_LOCAL_SOURCE_BOUND',
                    'acoustic_voice_confirmed': False}
                kinds = []
                if lemma in delivery and documents & nouns and '1' not in persons:
                    # A receiver's offer to send his own receipt is not a request.
                    if role == 'GESTOR' or any(normalize(t.text) in {'me', 'nos'} for t in scope):
                        kinds.append('DOCUMENT_REQUEST')
                if lemma in relay and nouns & {'mensaje', 'recado', 'aviso', 'razon'}:
                    if questioning or 'Cnd' in verb.morph.get('Mood'):
                        kinds.append('MESSAGE_OFFER')
                    elif '1' in persons:
                        kinds.append('MESSAGE_ACCEPTANCE')
                if lemma in pay and '1' in persons and 'Fut' in verb.morph.get('Tense'):
                    kinds.append('PAYMENT_DECISION')
                for kind in kinds:
                    accepted = not (negative or conditional or quote or questioning)
                    if kind in {'DOCUMENT_REQUEST', 'MESSAGE_OFFER'}:
                        accepted = not (negative or quote)
                    result['facts'].append(dict(base, kind=kind, admissible_positive=accepted))
    result.update(state='EXECUTED', elapsed_seconds=perf_counter()-started)
    return result


def grounded(fact, text, segments=()):
    """Consumers recheck binding, even if a future backend emits bad claims."""
    from app.services.conversation_evidence import normalize, _role_at
    source = normalize(text)
    lo, hi, at = (fact.get(k) for k in ('source_start', 'source_end', 'position'))
    if not all(isinstance(v, int) and not isinstance(v, bool) for v in (lo, hi, at)):
        return False
    return (0 <= lo <= at < hi <= len(source) and source[lo:hi] == fact.get('text')
        and _role_at(text, segments, at) == fact.get('speaker_role'))
