import pytest
from app.services.verified_excel_relation import resolve_record

@pytest.mark.parametrize('identifier,expected',[
    ({'key':'ID-1'},'UNLINKED'),
    ({'id_llamada':'ID-1'},'LINKED'),
    ({'file_name':'a.wav'},'LINKED'),
    ({'file_name':'a.wav','id_llamada':'ID-2'},'CONFLICT_OR_DUPLICATE_ID'),
    ({'file_name':'a.wav','id_llamada':'wrong'},'CONFLICT_OR_DUPLICATE_ID'),
    ({'file_name':'C:\\audio\\a.wav'},'LINKED'),
])
def test_only_explicit_identifiers(identifier,expected):
    records=[{'archivo_original':'a.wav','id_llamada':'ID-1'},
             {'archivo_original':'b.wav','id_llamada':'ID-2'}]
    record,audit=resolve_record(identifier,records)
    assert audit['state']==expected
    assert (record is not None)==audit['verified']


def test_duplicate_ids_never_choose_first():
    record,audit=resolve_record({'id_llamada':'same'},[{'id_llamada':'same'},{'id_llamada':'same'}])
    assert record is None and not audit['verified']
