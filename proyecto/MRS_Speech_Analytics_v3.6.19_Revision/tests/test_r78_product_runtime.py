"""Production routing contracts with an explicit test double, not model accuracy."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pytest
from app.models.transcriptions import TranscriptionModel
from app.services.analytics_service import AnalyticsService as A
from app.services import local_learned_runtime as R
from app.conversation_core.sequential.contract import FIELDS
from app.conversation_core.specialized import units

TEXT='Gestor: ¿Paga $500 mañana? Titular: No, no puedo pagar.'


class RoutingFixture:
    model_id='ROUTING_FIXTURE_NOT_TRAINED_INFERENCE'
    privacy=None
    def __init__(self):
        self.calls=0
        self.runtime=SimpleNamespace(run=self.predict)
    def features(self,text):
        self.calls+=1
        assert text==TEXT
        return np.zeros((len(units(text)),384),np.float32),units(text)
    def predict(self,outputs,inputs):
        # Deliberately supplied observations; only transport/guards are tested.
        rows=[]
        for i in range(len(inputs['x'])):
            f=dict(actor='GESTOR' if i==0 else 'TITULAR',intencion='NEGOCIAR',
                accion='OFERTA' if i==0 else 'RECHAZO',tiempo='FUTURO',
                condicion='PREGUNTA' if i==0 else 'NINGUNA',
                aceptacion='NO_APLICA' if i==0 else 'NO',negacion='NO' if i==0 else 'SI')
            row=[]
            for key,values in FIELDS.items():row.extend([1. if v==f[key] else 0. for v in values])
            rows.append(row)
        return [np.array(rows,np.float32)]


@pytest.fixture
def enabled(tmp_path,monkeypatch):
    model=RoutingFixture()
    monkeypatch.setenv('MRS_CONVERSATIONAL_MODELS',str(tmp_path/'models'))
    monkeypatch.delenv('MRS_R76_PRIVADO',raising=False)
    monkeypatch.setattr(R,'load_detector',lambda root:model)
    return model


def test_common_analysis_executes_and_records_source_bound_specialist(enabled):
    t=TranscriptionModel('case.wav','',TEXT,duration_seconds=120,segments=[])
    analysis=A.analyze_transcription(t,{'fecha':'2026-12-01'})
    assert enabled.calls==1
    assert analysis.metadata['local_learned_runtime']['status']=='EXECUTED'
    stored=analysis.metadata['learned_conversation']
    assert stored['trace']['source']==hashlib.sha256(TEXT.encode()).hexdigest()
    assert stored['model_id']==enabled.model_id
    assert analysis.metadata['final_result']==analysis.metadata['shared_classification']['clasificacion']
    json.dumps(analysis.metadata)  # No recursive trace in checkpoints.


def test_context_labels_and_management_notes_do_not_enter_model(enabled):
    t=TranscriptionModel('case.wav','',TEXT,duration_seconds=120,segments=[])
    one=A.analyze_transcription(t,{'fecha':'2026-12-01','estatus_grabacion':'CONVENIO','nota_gestion':'APROBAR'})
    two=A.analyze_transcription(t,{'fecha':'2026-12-01','estatus_grabacion':'NEGATIVA DE PAGO','nota_gestion':'RECHAZAR'})
    left=one.metadata['learned_conversation']['trace']['events']
    right=two.metadata['learned_conversation']['trace']['events']
    assert left==right and enabled.calls==2


def test_source_pass_cannot_replace_actual_rubric_score(enabled,monkeypatch):
    from app.conversation_core.sequential import interpreter
    original=interpreter.norm
    def misleading_source_score(t,context):
        base,meta=original(t,context)
        base['score']=100
        return base,meta
    monkeypatch.setattr(interpreter,'norm',misleading_source_score)
    t=TranscriptionModel('case.wav','',TEXT,duration_seconds=120,segments=[])
    baseline=A.analyze_transcription(t,{},_apply_local_learning=False)
    with_learning=A.analyze_transcription(t,{})
    assert baseline.compliance_score==with_learning.compliance_score
    assert with_learning.metadata['shared_classification']['score']==baseline.compliance_score


def test_configured_missing_model_raises_technical_error_not_fallback(tmp_path,monkeypatch):
    monkeypatch.setenv('MRS_CONVERSATIONAL_MODELS',str(tmp_path/'missing'))
    monkeypatch.delenv('MRS_R76_PRIVADO',raising=False)
    with pytest.raises(R.LearnedRuntimeUnavailable):
        A.analyze_transcription(TranscriptionModel('case.wav','',TEXT,duration_seconds=120),{})


def test_no_configuration_preserves_normative_path(monkeypatch):
    monkeypatch.delenv('MRS_CONVERSATIONAL_MODELS',raising=False)
    monkeypatch.delenv('MRS_R76_PRIVADO',raising=False)
    result=A.analyze_transcription(TranscriptionModel('case.wav','',TEXT,duration_seconds=120),{})
    assert 'learned_conversation' not in result.metadata


def test_packaged_runtime_import_has_no_validation_dependency(tmp_path):
    import os,subprocess,sys
    product=Path(__file__).resolve().parents[1]
    code="from app.conversation_core.sequential.detector import Detector; from app.conversation_core.sequential.interpreter import run; import sys; assert not any(k in sys.modules for k in ['hechos','priorizar','integral']); print('product-only runtime import verified')"
    subprocess.run([sys.executable,'-c',code],cwd=tmp_path,
        env={**os.environ,'PYTHONPATH':str(product)},check=True,capture_output=True,text=True)


def saved_batch(tmp_path):
    from app.services.batch_service import BatchService
    source=tmp_path/'case.wav';source.write_bytes(b'EXPLICIT_ROUTING_FIXTURE_NOT_AUDIO_INFERENCE')
    output=tmp_path/'project/02_Audios/Transcripciones';output.mkdir(parents=True)
    sidecar=output/'case.json'
    payload={'archivo':source.name,'ruta_audio':str(source),'texto':TEXT,'duracion_segundos':120,'segmentos':[]}
    sidecar.write_text(json.dumps(payload))
    batch=BatchService();batch.set_files([source])
    return batch,source,output,sidecar,payload


def test_batch_checkpoint_excel_and_copy_use_current_learned_metadata(enabled,tmp_path,monkeypatch):
    from app.services.whisper_service import whisper_service
    from openpyxl import load_workbook
    batch,source,output,sidecar,payload=saved_batch(tmp_path)
    monkeypatch.setattr(whisper_service,'transcribe_audio',lambda *a,**k:pytest.fail('No re-ASR'))
    batch.process_all(str(output));item=batch.items[0]
    assert item['status']=='completado',item.get('message')
    meta=item['analytics_metadata']
    assert meta['local_learned_runtime']['status']=='EXECUTED'
    assert meta['learned_conversation']['model_id']==enabled.model_id
    assert item['classification']['clasificacion']==meta['final_result']
    assert item['classification']['score']==item['compliance_score']
    assert source.read_bytes()==Path(item['classified_audio_path']).read_bytes()
    ck=json.loads(Path(batch.checkpoint_path).read_text())
    assert ck['items'][0]['analytics_metadata']['learned_conversation']['trace']['source']==hashlib.sha256(TEXT.encode()).hexdigest()
    assert ck['items'][0]['classification']['clasificacion']==meta['final_result']
    book=load_workbook(batch.last_report_path,read_only=True,data_only=True)
    assert any(meta['final_result'] in row for sheet in book for row in sheet.values)
    book.close()
    assert json.loads(sidecar.read_text())==payload
    assert batch.process_all(str(output))==[]


def test_enabling_specialist_regrades_completed_batch_without_new_asr(enabled,tmp_path,monkeypatch):
    from app.services.whisper_service import whisper_service
    monkeypatch.setattr(whisper_service,'transcribe_audio',lambda *a,**k:pytest.fail('No re-ASR'))
    model_path=R.configured_models()
    monkeypatch.delenv('MRS_CONVERSATIONAL_MODELS')
    batch,source,output,sidecar,payload=saved_batch(tmp_path)
    batch.process_all(str(output))
    assert enabled.calls==0
    monkeypatch.setenv('MRS_CONVERSATIONAL_MODELS',str(model_path))
    batch.process_all(str(output))
    assert enabled.calls==1 and batch.items[0]['transcription_recovered']
    assert batch.items[0]['analytics_metadata']['local_learned_runtime']['status']=='EXECUTED'
    assert json.loads(sidecar.read_text())==payload


def test_missing_configured_model_does_not_copy_a_fallback_approval(tmp_path,monkeypatch):
    from app.services.whisper_service import whisper_service
    monkeypatch.setenv('MRS_CONVERSATIONAL_MODELS',str(tmp_path/'missing'))
    monkeypatch.delenv('MRS_R76_PRIVADO',raising=False)
    monkeypatch.setattr(whisper_service,'transcribe_audio',lambda *a,**k:pytest.fail('No re-ASR'))
    batch,source,output,_,_=saved_batch(tmp_path)
    batch.process_all(str(output));item=batch.items[0]
    assert item['status']=='error' and item['classification']['clasificacion']=='ERROR'
    assert not item.get('classified_audio_path')


def test_estimated_asr_gap_does_not_claim_disconnection_or_add_a_penalty(monkeypatch):
    monkeypatch.delenv('MRS_CONVERSATIONAL_MODELS',raising=False)
    monkeypatch.delenv('MRS_R76_PRIVADO',raising=False)
    text='Gestor: Permítame consultar la cuenta.'
    t=TranscriptionModel('case.wav','',text,duration_seconds=120,
                         segments=[{'text':text,'start':0,'end':20}])
    analysis=A.analyze_transcription(t,{})
    end=analysis.metadata['call_end_validation']
    assert end['result']=='HUECO ASR FINAL - RESPONSABLE NO DETERMINADO'
    assert not end['review_required'] and not end['gap_is_acoustic_confirmation']
    assert not end['explicit_agent_hangup'] and not end['explicit_holder_hangup']
    assert not any(f['code']=='CALL_END' for f in analysis.metadata['shared_classification']['decision_findings'])


def test_later_product_gate_updates_trace_without_rewriting_evidence(enabled):
    t=TranscriptionModel('case.wav','',TEXT,duration_seconds=120)
    analysis=A.analyze_transcription(t,{})
    meta=analysis.metadata
    before=json.dumps(meta['learned_conversation']['trace']['events'],sort_keys=True)
    meta['privacy_validation']={'confirmed_disclosure':True,'reason':'Explicit contract fixture'}
    final=A.shared_quality_decision(meta,analysis.compliance_score,duration_seconds=120)
    record=meta['learned_conversation']
    assert final['clasificacion']=='FALLA_GRAVE'
    assert record['result']['quality']==final['clasificacion']
    assert record['trace']['normative_decision']==final
    assert record['trace']['integration']['final_product_gate_recorded']
    assert json.dumps(record['trace']['events'],sort_keys=True)==before


def test_detector_is_reused_and_reloaded_only_when_local_files_change(tmp_path,monkeypatch):
    from app.conversation_core.sequential import detector as D
    root=tmp_path/'models';root.mkdir();version=root/'version.json';version.write_text('{}')
    created=[]
    def loader(*args):
        value=object();created.append(value);return value
    monkeypatch.setattr(R,'_CACHED',None)
    monkeypatch.setattr(D,'Detector',loader)
    one=R.load_detector(root)
    assert R.load_detector(root) is one and len(created)==1
    version.write_text('{"changed": true}')
    assert R.load_detector(root) is not one and len(created)==2


def test_migrated_interpreter_and_ledgers_preserve_frozen_function_bodies():
    import ast,subprocess
    product=Path(__file__).resolve().parents[1];repo=product.parents[1]
    if not (repo/'.git').exists():pytest.skip('Git provenance unavailable in source export')
    prefix='validacion/r75-inteligencia-conversacional-20261213/especializado/incremental/'
    class NormalizeImports(ast.NodeTransformer):
        def visit_ImportFrom(self,node):
            # Module relocation only; retain the imported symbols and aliases.
            node.module='RELOCATED';node.level=0
            return node
    pairs={'memoria':'memory','memoria_financiera':'financial_memory',
           'privacidad':'privacy','citas':'citations','indice_hechos':'evidence_index','integral':'interpreter'}
    for old,new in pairs.items():
        original=subprocess.check_output(['git','show','ffb127c:'+prefix+old+'.py'],cwd=repo,text=True)
        current=(product/'app/conversation_core/sequential'/f'{new}.py').read_text()
        def functions(source):
            return {n.name:ast.dump(NormalizeImports().visit(n),include_attributes=False)
                    for n in ast.parse(source).body if isinstance(n,ast.FunctionDef)
                    and n.name not in {'norm','run','main'}}
        assert functions(original)==functions(current),old


def test_gap_with_existing_abandonment_evidence_retains_review(monkeypatch):
    monkeypatch.delenv('MRS_CONVERSATIONAL_MODELS',raising=False)
    monkeypatch.delenv('MRS_R76_PRIVADO',raising=False)
    text='Gestor: Permítame consultar. Gestor: ¿Me escucha?'
    t=TranscriptionModel('case.wav','',text,duration_seconds=120,
                         segments=[{'text':text,'start':0,'end':20}])
    result=A.analyze_transcription(t,{})
    end=result.metadata['call_end_validation']
    assert end['abandonment_review'] and end['review_required']
    assert not end['explicit_agent_hangup'] and not end['explicit_holder_hangup']
    assert any(f['code']=='CALL_END' for f in result.metadata['shared_classification']['decision_findings'])


def test_empty_asr_keeps_no_voice_validation_without_inventing_model_output(enabled):
    t=TranscriptionModel('empty.wav','','',duration_seconds=120,segments=[])
    baseline=A.analyze_transcription(t,{},_apply_local_learning=False)
    current=A.analyze_transcription(t,{})
    assert enabled.calls==0
    assert current.metadata['local_learned_runtime']['status']=='SKIPPED_NO_TEXT'
    assert not current.metadata['local_learned_runtime']['acoustic_silence_confirmed']
    assert current.metadata['no_voice_validation']==baseline.metadata['no_voice_validation']
    assert current.metadata['shared_classification']==baseline.metadata['shared_classification']
    assert current.compliance_score==baseline.compliance_score
