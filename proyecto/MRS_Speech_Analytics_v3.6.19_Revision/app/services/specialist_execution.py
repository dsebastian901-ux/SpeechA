"""Actual ONNX execution receipts scoped to one inference, never model predictions."""
from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
import inspect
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


def lineage(transcription):
    from app.services.transcription_services import TranscriptionService as T
    meta=transcription.metadata or {};raw=meta.get('texto_whisper_original',meta.get('texto',transcription.text))
    raw=str(raw or '');effective=str(transcription.text or '')
    identity=raw==effective;money=T._normalize_asr_money_display(raw)==effective
    return {'schema':'mrs-transcript-source-lineage-1','raw_sha256':hashlib.sha256(raw.encode()).hexdigest(),
        'effective_sha256':hashlib.sha256(effective.encode()).hexdigest(),
        'transformation':'IDENTITY' if identity else 'EXISTING_MRS_MONEY_DISPLAY' if money else 'UNVERIFIED_TRANSFORMATION',
        'transformation_sha256':hashlib.sha256(inspect.getsource(T._normalize_asr_money_display).encode()).hexdigest(),
        'verified':identity or money,'raw_text_modified':False}


def verify_lineage(raw,record):
    from app.services.transcription_services import TranscriptionService as T
    raw=str(raw or '')
    if record.get('schema')!='mrs-transcript-source-lineage-1' or record.get('raw_sha256')!=hashlib.sha256(raw.encode()).hexdigest():return False
    name=record.get('transformation')
    if name not in {'IDENTITY','EXISTING_MRS_MONEY_DISPLAY'}:return False
    text=raw if name=='IDENTITY' else T._normalize_asr_money_display(raw)
    return (record.get('effective_sha256')==hashlib.sha256(text.encode()).hexdigest()
        and record.get('transformation_sha256')==hashlib.sha256(inspect.getsource(T._normalize_asr_money_display).encode()).hexdigest())
