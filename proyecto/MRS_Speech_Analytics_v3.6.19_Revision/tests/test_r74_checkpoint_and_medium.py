"""Installed readers and local Medium reuse, not just a storage helper."""
import json
from pathlib import Path
import os
import sys
import pytest
from app.services.batch_service import BatchService
from app.services.checkpoint_storage import storage_items
from app.services.whisper_service import WhisperService


@pytest.mark.parametrize('conflict', [False, True])
def test_real_batch_reader_restores_canonical_metadata_without_losing_conflicts(tmp_path, conflict):
    service=BatchService();out=tmp_path/'project/02_Audios/Transcripciones'
    metadata={'shared_classification':{'clasificacion':'REVISAR'},'custom_confirmation':{'valid':True}}
    legacy={'legacy':True} if conflict else metadata
    item={'path':str(tmp_path/'audio.wav'),'file_name':'audio.wav','status':'procesando',
          'analytics':{'metadata':legacy},'analytics_metadata':metadata,
          'result':{'archivo':'audio.wav','texto':'Texto original.'},
          'context_asr_recovery':{'original':'kept'}}
    checkpoint=service._get_checkpoint_path(out);checkpoint.parent.mkdir(parents=True,exist_ok=True)
    checkpoint.write_text(json.dumps({'version':1,'mode':'B','items':storage_items([item])}))
    original=checkpoint.read_bytes()
    assert service.resume_from_checkpoint(out)
    row=service.items[0]
    assert row['status']=='pendiente'
    assert row['result']==item['result'] and row['context_asr_recovery']==item['context_asr_recovery']
    assert row['analytics']['metadata']==legacy
    assert (row['analytics']['metadata']is row['analytics_metadata']) is (not conflict)
    assert checkpoint.read_bytes()==original


def test_empty_local_medium_folder_is_not_a_model(tmp_path,monkeypatch):
    from app.services import offline_model_service as O
    monkeypatch.setattr(O,'DATA_DIR',tmp_path)
    (tmp_path/'models/medium').mkdir(parents=True)
    assert O.local_model_identity('medium') is None
    assert not WhisperService().has_local_medium_review


@pytest.mark.parametrize('change,success',[(0,True),(-1,True),(12,False)])
def test_unusable_windows_change_time_disables_reuse_and_closes_handle(monkeypatch,change,success):
    import ctypes
    from types import SimpleNamespace
    from app.services import local_io as L
    class Basic(ctypes.Structure):
        _fields_=[('change',ctypes.c_longlong)]
    closed=[]
    def info(handle,kind,pointer,size):
        ctypes.cast(pointer,ctypes.POINTER(Basic)).contents.change=change
        return success
    api=SimpleNamespace(CreateFileW=lambda *a:1,GetFileInformationByHandleEx=info,
        CloseHandle=lambda h:closed.append(h))
    monkeypatch.setattr(L,'os',SimpleNamespace(name='nt'))
    monkeypatch.setattr(L,'native_path',lambda p:str(p))
    monkeypatch.setattr(L,'_windows_file_version_api',lambda:(api,Basic))
    assert L.file_change_token('model.bin',None) is None
    assert closed==[1]


def test_medium_reuse_rechecks_changed_files_without_rehashing_unchanged_weights(tmp_path, monkeypatch):
    import faster_whisper
    from app.services import offline_model_service as O, local_model_catalog as M
    from test_medium_integration import binary_model
    root=tmp_path/'data';folder=root/'models/medium';folder.mkdir(parents=True)
    binary_model(folder/'model.bin');(folder/'config.json').write_text('{}');(folder/'tokenizer.json').write_text('{}')
    hashes={name:M.sha256(folder/name) for name in M.FILES}
    (folder/M.MANIFEST).write_text(json.dumps({'schema':1,'model_name':'medium','files_sha256':hashes}))
    monkeypatch.setattr(O,'DATA_DIR',root)
    loads=[];hashes_read=[];original_sha=M.sha256
    monkeypatch.setattr(M,'sha256',lambda p:hashes_read.append(str(p))or original_sha(p))
    monkeypatch.setattr(faster_whisper,'WhisperModel',lambda *a,**kw:loads.append((a,kw))or object())
    monkeypatch.setattr(WhisperService,'_collect_context',lambda *a,**kw:{'model':'Faster-Whisper:medium','groups':[]})
    primary=WhisperService();primary.recover_medium_context(tmp_path/'audio.wav',{}, {},{})
    first_hash_count=len(hashes_read)
    for _ in range(4):primary.recover_medium_context(tmp_path/'audio.wav',{}, {},{})
    assert len(loads)==1 and len(hashes_read)==first_hash_count and first_hash_count>=3
    # Same-size modification with restored mtime must still invalidate reuse.
    path=folder/'model.bin';stat=path.stat();raw=bytearray(path.read_bytes());raw[-1]^=1;path.write_bytes(raw)
    os.utime(path,ns=(stat.st_atime_ns,stat.st_mtime_ns))
    with pytest.raises(ValueError,match='cambió'):primary.recover_medium_context(tmp_path/'audio.wav',{}, {},{})
    assert len(loads)==1 and len(hashes_read)>first_hash_count


def test_windows_unchanged_native_change_time_cannot_hide_modified_bytes(tmp_path,monkeypatch):
    import ctypes
    from types import SimpleNamespace
    from app.services import local_io as L
    class Basic(ctypes.Structure):
        _fields_=[('change',ctypes.c_longlong)]
    def info(handle,kind,pointer,size):
        ctypes.cast(pointer,ctypes.POINTER(Basic)).contents.change=12
        return True
    api=SimpleNamespace(CreateFileW=lambda *a:1,GetFileInformationByHandleEx=info,
        CloseHandle=lambda h:None)
    monkeypatch.setattr(L,'os',SimpleNamespace(name='nt'))
    monkeypatch.setattr(L,'native_path',lambda p:str(p))
    monkeypatch.setattr(L,'_windows_file_version_api',lambda:(api,Basic))
    path=tmp_path/'model.bin';path.write_bytes(b'original')
    before=L.file_change_token(path,None)
    path.write_bytes(b'modified')
    assert L.file_change_token(path,None)!=before


@pytest.mark.skipif(sys.platform!='win32',reason='Native Windows ChangeTime required, not a Linux ctime substitute.')
def test_windows_change_time_detects_in_place_edit_with_restored_write_time(tmp_path):
    from app.services.local_io import file_change_token
    path=tmp_path/'model.bin';path.write_bytes(b'original');stat=path.stat()
    before=file_change_token(path,stat)
    assert before is not None
    path.write_bytes(b'modified');os.utime(path,ns=(stat.st_atime_ns,stat.st_mtime_ns))
    assert file_change_token(path,path.stat())!=before
