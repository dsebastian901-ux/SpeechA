"""Source lineage and instrumentation contracts, not trained-model benchmarks."""
from types import SimpleNamespace
import hashlib
import pytest
from app.services.specialist_execution import lineage,verify_lineage,capture,ObservedSession


def test_existing_money_display_transform_is_exactly_bound():
    raw='Titular: Pagaré 7.2000 pesos mañana.'
    t=SimpleNamespace(text='Titular: Pagaré 7,200 pesos mañana.',metadata={'texto_whisper_original':raw})
    record=lineage(t)
    assert record['verified'] and record['transformation']=='EXISTING_MRS_MONEY_DISPLAY'
    assert verify_lineage(raw,record)
    assert not verify_lineage(raw+' Otra frase.',record)
    record['effective_sha256']='0'*64;assert not verify_lineage(raw,record)


def test_unknown_rewrite_cannot_be_accredited():
    r=lineage(SimpleNamespace(text='Yo acepto pagar.',metadata={'texto_whisper_original':'No acepto pagar.'}))
    assert not r['verified'] and not verify_lineage('No acepto pagar.',r)


def test_identity_and_no_runs_cannot_claim_neural_execution():
    t=SimpleNamespace(text='Texto.',metadata={});r=lineage(t);assert verify_lineage(t.text,r)
    with capture('model','Texto.') as receipt:pass
    assert receipt['actual_neural_execution_proven'] is False and not receipt['operations']
    with pytest.raises(TypeError):ObservedSession(SimpleNamespace(run=lambda *a:None),'specialist')


def test_actual_onnx_session_proxy_records_success_and_failure():
    # Tiny identity graph is a test fixture, never the trained specialist.
    ort=pytest.importorskip('onnxruntime');onnx=pytest.importorskip('onnx');import numpy as np
    h=onnx.helper
    g=h.make_graph([h.make_node('Identity',['x'],['y'])],'TEST_ONLY_IDENTITY',
        [h.make_tensor_value_info('x',onnx.TensorProto.FLOAT,[1])],[h.make_tensor_value_info('y',onnx.TensorProto.FLOAT,[1])])
    m=h.make_model(g,opset_imports=[h.make_opsetid('',13)]);m.ir_version=9
    actual=ort.InferenceSession(m.SerializeToString(),providers=['CPUExecutionProvider'])
    encoder=ObservedSession(actual,'minilm');head=ObservedSession(actual,'specialist')
    with capture('TEST_ONLY_NOT_TRAINED_MODEL','Text') as receipt:
        encoder.run(None,{'x':np.array([1],dtype=np.float32)});head.run(None,{'x':np.array([2],dtype=np.float32)})
        with pytest.raises(Exception):head.run(None,{'wrong':np.array([2],dtype=np.float32)})
    assert receipt['actual_neural_execution_proven'] and receipt['operations']['specialist']['failed_calls']==1
    assert receipt['operations']['minilm']['successful_calls']==1


def test_frozen_receipt_identity_uses_existing_checked_manifest_without_source_introspection(tmp_path,monkeypatch):
    import importlib.util,json
    from pathlib import Path
    from app.services import specialist_execution as S,batch_runtime_state as B
    source_identity=S.normalizer_identity()
    files={'services/transcription_services.py':source_identity}
    manifest={'schema':1,'engine_fingerprint':'a'*64,'files_sha256':files,'manifest_digest':B.digest(files)}
    app=tmp_path/'app';(app/'resources').mkdir(parents=True)
    path=app/'resources/engine_source_manifest.json';path.write_text(json.dumps(manifest))
    monkeypatch.setattr(S,'__file__',str(app/'services/specialist_execution.py'))
    monkeypatch.setattr(B,'__file__',str(app/'services/batch_runtime_state.py'))
    monkeypatch.setattr(S.sys,'frozen',True,raising=False);B.engine_fingerprint.cache_clear()
    try:
        assert S.normalizer_identity()==source_identity
        r=S.lineage(SimpleNamespace(text='Pago.',metadata={}))
        assert S.verify_lineage('Pago.',r)
        manifest['files_sha256']={};manifest['manifest_digest']=B.digest({});path.write_text(json.dumps(manifest));B.engine_fingerprint.cache_clear()
        with pytest.raises(ValueError):S.normalizer_identity()
    finally:B.engine_fingerprint.cache_clear()
