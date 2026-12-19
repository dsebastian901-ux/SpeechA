"""Actual ONNX execution receipts scoped to one inference, never model predictions."""
from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
import json
from pathlib import Path
import re
import sys
from time import perf_counter

_CURRENT=ContextVar('mrs_specialist_execution_receipt',default=None)


class ObservedSession:
    def __init__(self,session,operation):
        import onnxruntime as ort
        if not isinstance(session,ort.InferenceSession):raise TypeError('An actual ONNX Runtime session is required')
        self.raw_session=session;self.operation=operation
    def run(self,*args,**kwargs):
        started=perf_counter();ok=False
        try:
            value=self.raw_session.run(*args,**kwargs);ok=True;return value
        finally:
            state=_CURRENT.get()
            if state is not None:
                row=state['operations'].setdefault(self.operation,{'successful_calls':0,'failed_calls':0,'seconds':0.0})
                row['successful_calls' if ok else 'failed_calls']+=1;row['seconds']+=perf_counter()-started
    def __getattr__(self,name):return getattr(self.raw_session,name)


@contextmanager
def capture(model_id,text):
    record={'schema':'mrs-real-specialist-execution-1','model_id':model_id,
            'input_sha256':hashlib.sha256(text.encode()).hexdigest(),'operations':{},'actual_neural_execution_proven':False}
    token=_CURRENT.set(record)
    try:yield record
    finally:
        operations=record['operations']
        record['actual_neural_execution_proven']=all((operations.get(name) or {}).get('successful_calls',0)>0 for name in ('minilm','specialist'))
        _CURRENT.reset(token)


def normalizer_identity():
    """Same LF-normalized module SHA in source and checked PyInstaller manifest.

    inspect.getsource is unavailable for PYZ modules. Never invent an identity
    or silently disable validation when the frozen manifest is missing.
    """
    from app.services.transcription_services import TranscriptionService as T
    if not getattr(sys,'frozen',False):
        source=Path(sys.modules[T.__module__].__file__)
        return hashlib.sha256(source.read_bytes().replace(b'\r\n',b'\n')).hexdigest()
    from app.services.batch_runtime_state import engine_fingerprint,digest
    engine_fingerprint()  # Existing validation of schema and manifest digest.
    root=Path(__file__).resolve().parents[1]
    manifest=json.loads((root/'resources/engine_source_manifest.json').read_text(encoding='utf-8'))
    files=manifest.get('files_sha256')
    if not isinstance(files,dict) or not files or manifest.get('manifest_digest')!=digest(files):
        raise ValueError('Manifiesto del motor instalado alterado o incompleto')
    value=files.get('services/transcription_services.py')
    if not isinstance(value,str) or not re.fullmatch('[0-9a-f]{64}',value):
        raise ValueError('Falta identidad comprobable del normalizador en el motor instalado')
    return value


def lineage(transcription):
    from app.services.transcription_services import TranscriptionService as T
    meta=transcription.metadata or {};raw=meta.get('texto_whisper_original',meta.get('texto',transcription.text))
    raw=str(raw or '');effective=str(transcription.text or '')
    identity=raw==effective;money=T._normalize_asr_money_display(raw)==effective
    return {'schema':'mrs-transcript-source-lineage-1','raw_sha256':hashlib.sha256(raw.encode()).hexdigest(),
        'effective_sha256':hashlib.sha256(effective.encode()).hexdigest(),
        'transformation':'IDENTITY' if identity else 'EXISTING_MRS_MONEY_DISPLAY' if money else 'UNVERIFIED_TRANSFORMATION',
        'transformation_basis':'LF_NORMALIZED_MODULE_SOURCE_SHA256',
        'transformation_sha256':normalizer_identity(),
        'verified':identity or money,'raw_text_modified':False}


def verify_lineage(raw,record):
    from app.services.transcription_services import TranscriptionService as T
    raw=str(raw or '')
    if record.get('transformation_basis')!='LF_NORMALIZED_MODULE_SOURCE_SHA256':return False
    if record.get('schema')!='mrs-transcript-source-lineage-1' or record.get('raw_sha256')!=hashlib.sha256(raw.encode()).hexdigest():return False
    name=record.get('transformation')
    if name not in {'IDENTITY','EXISTING_MRS_MONEY_DISPLAY'}:return False
    text=raw if name=='IDENTITY' else T._normalize_asr_money_display(raw)
    return (record.get('effective_sha256')==hashlib.sha256(text.encode()).hexdigest()
        and record.get('transformation_sha256')==normalizer_identity())
