"""Resume a missing third decode; decoder-boundary fixtures are not real listening."""
from copy import deepcopy
import json
from pathlib import Path
import pytest
from app.services import context_audio_recovery as C
from app.services.context_evidence_policy import pending_third_recovery
from test_r66_listening_and_deadlines import collect,PLAN,REL


def pending_record(tmp_path):
    path,data,record,_=collect(tmp_path,[PLAN,PLAN.replace('900','800'),PLAN])
    for group in record['groups']:
        group['attempts']=group['attempts'][:2]
    record['record_sha256']=C.record_digest(record)
    checked=C.validate(record,data,REL,path)
    assert checked['valid']and checked.get('third_listening_pending')
    return path,data,record,checked


def test_only_the_missing_third_is_decoded_and_previous_evidence_is_unchanged(tmp_path):
    path,data,record,checked=pending_record(tmp_path);original=deepcopy(record);calls=[]
    def reader(start,end,beam):calls.append((start,end,beam));return {'text':PLAN,'segments':[]}
    updated=C.complete_pending_thirds(record,path,data,REL,reader,'Faster-Whisper:medium')
    assert record==original and updated['resumed_from_record_sha256']==record['record_sha256']
    assert len(calls)==1 and calls[0][2]==8
    assert updated['groups'][0]['attempts'][:2]==record['groups'][0]['attempts']
    assert len(updated['groups'][0]['attempts'])==3
    result=C.validate(updated,data,REL,path)
    assert result['valid']and not result.get('third_listening_pending')
    assert result.get('contradictory_fact_rules') # A third vote never erases the explicit discrepancy.
    assert C.execution_status(updated,new_only=True)['attempted']==1
    assert C.execution_status(updated)['attempted']==3
    assert C.complete_pending_thirds(updated,path,data,REL,reader,'Faster-Whisper:medium')is None
    assert len(calls)==1


def test_failed_third_is_recorded_as_failed_not_as_pending_or_previous_success(tmp_path):
    path,data,record,_=pending_record(tmp_path)
    def failed(*a):raise RuntimeError('decoder boundary failure fixture')
    updated=C.complete_pending_thirds(record,path,data,REL,failed,'Faster-Whisper:medium')
    result=C.validate(updated,data,REL,path)
    assert result['valid']and result.get('third_listening_failed')and not result.get('third_listening_pending')
    assert C.execution_status(updated,new_only=True)==dict(attempted=1,completed=0,failed=1,
        model=updated['model'],cache_hits=0,actual_decoder_calls=1)


def test_wrong_audio_or_account_cannot_resume_a_saved_third(tmp_path):
    path,data,record,_=pending_record(tmp_path)
    def forbidden(*a):pytest.fail('Do not decode against a different account or audio')
    assert C.complete_pending_thirds(record,path,data,dict(REL,pago_minimo=9999),forbidden,'medium')is None
    path.write_bytes(b'different recording')
    assert C.complete_pending_thirds(record,path,data,REL,forbidden,'medium')is None


def test_real_checkpoint_entry_route_reuses_first_two_and_executes_third(tmp_path,monkeypatch):
    path,data,record,_=pending_record(tmp_path);original=deepcopy(record);calls=[]
    from app.services.whisper_service import WhisperService,whisper_service
    from app.services.checkpoint_reanalysis import reanalyze_checkpoint
    monkeypatch.setattr(WhisperService,'has_local_medium_review',property(lambda _:True))
    def recover(audio,source,relation,metadata,*,existing_record=None):
        assert pending_third_recovery(metadata)and existing_record==original
        def read(start,end,beam):calls.append(beam);return {'text':PLAN,'segments':[]}
        return C.complete_pending_thirds(existing_record,audio,source,relation,read,'Faster-Whisper:medium')
    monkeypatch.setattr(whisper_service,'recover_medium_context',recover)
    monkeypatch.setattr(whisper_service,'load_model',lambda *a,**k:pytest.fail('No full model/ASR reload'))
    payload={'mode':'A','items':[{'path':str(path),'file_name':path.name,'status':'completado',
        'result':data,'relation':REL,'context_asr_recovery':record,'compliance_score':100,
        'classification':{'clasificacion':'REVISAR','puntaje_minimo':80,'estatus_autorizado':True,
            'decision_findings':[{'code':'CONTEXT_AUDIO_THIRD_REQUIRED','severity':'REVIEW','source_field':'context_audio_validation'}]}}]}
    source=tmp_path/'before.json';source.write_text(json.dumps(payload));before=source.read_bytes()
    result=reanalyze_checkpoint(source,tmp_path/'after',acoustic=True)
    updated=json.loads((tmp_path/'after/checkpoint_reanalizado.json').read_text())['items'][0]
    assert calls==[8]and source.read_bytes()==before
    assert updated['context_asr_recovery']['groups'][0]['attempts'][:2]==record['groups'][0]['attempts']
    assert not updated['analytics_metadata']['context_audio_validation'].get('third_listening_pending')
    assert updated['classification']['clasificacion']=='REVISAR'
    assert updated['context_asr_recovery']['resumed_from_record_sha256']==record['record_sha256']


def test_batch_entry_route_finishes_only_the_pending_third(tmp_path,monkeypatch):
    from openpyxl import Workbook
    from app.services.batch_service import BatchService
    from app.services.whisper_service import WhisperService,whisper_service
    path=tmp_path/'sample.wav';path.write_bytes(b'controlled decoder boundary')
    row=dict(REL,archivo_original=path.name,nombre_final=path.name,gestor='AGENTE PRUEBA',supervisor='SUPERVISOR PRUEBA')
    w=Workbook();w.active.title='Relacion_Audios';w.active.append(list(row));w.active.append(list(row.values()));excel=tmp_path/'relation.xlsx';w.save(excel)
    batch=BatchService();batch.set_files([path]);batch.set_relation_excel(excel)
    relation=batch.relation_service.find_record(path).to_dict()
    data={'archivo':path.name,'ruta_audio':str(path),'texto':'¿Me puede comunicar con Persona Ejemplo? Sí, soy yo. Habla MRS. Su respuesta no se entiende. Puede pagar en Chedraui y Farmacias del Ahorro. Envíe su comprobante por WhatsApp.',
        'duracion_segundos':120,'segmentos':[{'inicio':50,'fin':65,'texto':'Su respuesta no se entiende.'}],'modelo':'small'}
    metadata={'quality_contact_type':'TITULAR','shared_classification':{'clasificacion':'REVISAR','decision_findings':[{'code':'CONVENIO_OUTCOME_CONFLICT','severity':'REVIEW'}]}}
    texts=iter([PLAN,PLAN.replace('900','800'),PLAN])
    record=C.collect(path,data,relation,metadata,lambda *a:{'text':next(texts),'segments':[]},'Faster-Whisper:medium',focused=True)
    for group in record['groups']:group['attempts']=group['attempts'][:2]
    record['record_sha256']=C.record_digest(record);original=deepcopy(record);calls=[]
    batch.items[0]['result']=data;batch.items[0]['context_asr_recovery']=record
    monkeypatch.setattr(WhisperService,'has_local_medium_review',property(lambda _:True))
    def recover(audio,source,account,meta,*,existing_record=None):
        assert pending_third_recovery(meta)and existing_record==original
        def read(start,end,beam):calls.append(beam);return {'text':PLAN,'segments':[]}
        return C.complete_pending_thirds(existing_record,audio,source,account,read,'Faster-Whisper:medium')
    monkeypatch.setattr(whisper_service,'recover_review_context',recover)
    monkeypatch.setattr(whisper_service,'transcribe_audio',lambda *a,**k:pytest.fail('Existing whole transcription must be reused'))
    batch.process_all(tmp_path/'project/02_Audios/Transcripciones')
    assert calls==[8]
    saved=json.loads(Path(batch.checkpoint_path).read_text())['items'][0]
    assert saved['context_asr_recovery']['groups'][0]['attempts'][:2]==original['groups'][0]['attempts']
    assert saved['classification']['clasificacion']=='REVISAR'
    assert not saved['analytics_metadata']['context_audio_validation'].get('third_listening_pending')
