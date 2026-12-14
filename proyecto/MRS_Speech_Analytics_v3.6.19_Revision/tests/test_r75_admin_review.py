import json
from app import admin_entry
from app.services import access_service
from tools.review_semantic_facts import resources
import pytest


def test_experimental_review_access(tmp_path,monkeypatch):
    source=tmp_path/'input.jsonl'
    output=tmp_path/'review.html'
    args=['--mrs-admin-tool','review_semantic_facts','--queue',str(source),'--output',str(output)]
    def deny():
        raise PermissionError()
    monkeypatch.setattr(access_service,'require_admin_tool',deny)
    with pytest.raises(PermissionError):
        admin_entry.dispatch(args)
    assert not output.exists()
    fields=json.loads((resources()/'campos.json').read_text())
    source.write_text(json.dumps(dict(key='fixture',theme='pagos',reasons=['test'],text_sha256='fixture',
        spans=[dict(quote='Hola.',start=0,end=5)],
        proposals=[dict(index=0,fields={k:v[0] for k,v in fields.items()})])))
    monkeypatch.setattr(access_service,'require_admin_tool',lambda:None)
    assert admin_entry.dispatch(args)==0
    assert '/*DATA*/null' not in output.read_text(encoding='utf8')
    assert 'audio id="player"' in output.read_text(encoding='utf8')
    with pytest.raises(FileExistsError):
        admin_entry.dispatch(args)
