"""Metadata audit does not use transcripts or manufacture human references."""
import json
from zipfile import ZipFile
from tools.audit_historical_archive import audit


def test_inherited_archive_metadata_keeps_automatic_labels_untrusted(tmp_path):
    p=tmp_path/'source.zip'
    row={'text':'SHOULD_NOT_BE_READ_OR_EVALUATED','training_allowed':False,'history':[
        {'quality_automatic':'APROBADO','revision':'r77','source':'a','date':'2026-12-20'},
        {'quality_automatic':'REVISAR','revision':'r78','source':'b','date':'2026-12-21'}]}
    with ZipFile(p,'w') as z:z.writestr('corpus_no_verificado.jsonl',json.dumps(row)+'\n')
    result=audit(p)
    assert result['records']==1 and result['stored_evaluations']==2
    assert result['records_with_quality_discrepancy']==1 and result['verified_improvements']==0
    assert not result['call_text_inspected'] and not result['training_performed'] and not result['independent_validation_proven']
