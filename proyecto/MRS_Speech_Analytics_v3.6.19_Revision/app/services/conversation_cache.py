"""Caché acotada a UNA evaluación, aislada entre hilos y liberada al terminar.

No reutiliza dictámenes, datos de otra cuenta ni transcripciones previas.
Solo evita volver a alinear las mismas frases al consultar cada regla.
"""
from contextvars import ContextVar
from functools import wraps

_CURRENT = ContextVar('mrs_conversation_cache', default=None)


def current_cache():
    return _CURRENT.get()


def evidence_source_key(text, segments):
    """All fields used to align text, explicit roles and segment timing.

    Object identity is insufficient: an administrative review may correct a
    role in place. Unrelated acoustic diagnostics do not change text alignment.
    """
    def scalar(value):
        return value if isinstance(value, (str, int, float, bool, type(None))) else repr(value)
    return (str(text or ''), tuple((
        str(s.get('text', s.get('texto', ''))),
        str(s.get('speaker_role') or s.get('role') or s.get('speaker') or ''),
        scalar(s.get('start', s.get('inicio'))), scalar(s.get('end', s.get('fin')))
    ) for s in (segments or ()) if isinstance(s, dict)))


def evaluation_cache(function):
    @wraps(function)
    def evaluate(*args, **kwargs):
        # A direct compliance evaluation and nested rule evaluations share the
        # same facts. The outer evaluation alone owns/clears the context.
        if _CURRENT.get() is not None:
            return function(*args, **kwargs)
        token = _CURRENT.set({'normalization':{}, 'sentences':{}, 'roles':{}})
        try:
            return function(*args, **kwargs)
        finally:
            _CURRENT.reset(token)
    return evaluate
