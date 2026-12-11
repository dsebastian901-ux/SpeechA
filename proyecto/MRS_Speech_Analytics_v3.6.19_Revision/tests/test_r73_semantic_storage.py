from copy import deepcopy
from pathlib import Path
import json

from app.services.checkpoint_storage import storage_items, coalesce_metadata
from app.services.local_semantic_facts import local_model, evidence
from app.services.conversation_cache import evaluation_cache


def test_storage_keeps_one_metadata_copy_without_mutating_consumers():
    metadata = {'shared_classification': {'clasificacion': 'REVISAR'}, 'custom': ['kept']}
    items = [{'analytics': {'summary': 'same', 'metadata': deepcopy(metadata)},
              'analytics_metadata': metadata, 'result': {'texto': 'original'},
              'context_asr_recovery': {'groups': [{'text': 'unaltered'}]}}]
    before = deepcopy(items)
    stored = storage_items(items)
    assert 'metadata' not in stored[0]['analytics']
    assert stored[0]['analytics_metadata'] is metadata
    assert items == before
    assert stored[0]['result'] is items[0]['result']
    assert stored[0]['context_asr_recovery'] is items[0]['context_asr_recovery']
    loaded = json.loads(json.dumps(stored))
    assert loaded[0]['analytics_metadata'] == metadata


def test_conflicting_legacy_evidence_is_not_silently_discarded():
    item = {'analytics': {'metadata': {'confirmed': True}},
            'analytics_metadata': {'confirmed': False}}
    assert storage_items([item])[0] is item
    payload = {'items': [deepcopy(item)]}
    coalesce_metadata(payload)
    assert payload['items'][0] == item
    assert payload['items'][0]['analytics']['metadata'] is not payload['items'][0]['analytics_metadata']


def test_equal_old_checkpoint_metadata_can_share_memory():
    payload = json.loads('{"items":[{"analytics":{"metadata":{"facts":[1]}},"analytics_metadata":{"facts":[1]}}]}')
    before = deepcopy(payload)
    coalesce_metadata(payload)
    assert payload == before
    assert payload['items'][0]['analytics']['metadata'] is payload['items'][0]['analytics_metadata']


def test_missing_local_model_is_not_a_new_approval_or_blocker(tmp_path):
    with local_model(tmp_path / 'absent'):
        result = evidence('No me envíe el comprobante.')
    assert result['state'] == 'NO_LOCAL_MODEL' and not result['facts']
    assert not result['acoustic_identity_confirmed']


def test_wrong_local_model_fails_closed_without_download(tmp_path):
    (tmp_path / 'meta.json').write_text('{"lang":"en","name":"other"}')
    with local_model(tmp_path):
        result = evidence('Nos facilite el comprobante.')
    assert result['state'] == 'LOCAL_MODEL_UNAVAILABLE'
    assert not result['facts']


def test_scoped_configuration_does_not_change_users_or_saved_settings(tmp_path):
    from app.services.local_semantic_facts import configured_path
    original = configured_path()
    with local_model(tmp_path):
        assert configured_path() == str(tmp_path)
    assert configured_path() == original


def test_accredited_neural_document_fact_is_consumed_not_just_reported(monkeypatch):
    from app.services import local_semantic_facts as neural
    from app.services.document_request_facts import document_requests
    text = 'Gestor: Facilítenos el acta de defunción.'
    fact = {'kind':'DOCUMENT_REQUEST','admissible_positive':True,'speaker_role':'GESTOR',
        'object_lemmas':['acta'],'text':'facilitenos el acta de defuncion.',
        'position':8,'source_start':8,'source_end':len(text),'end_position':len(text),'method':'NEURAL_DEPENDENCY_LOCAL_SOURCE_BOUND'}
    monkeypatch.setattr(neural, 'evidence', lambda *a: {'facts':[fact]})
    facts = document_requests(text)
    assert any(f['method'] == fact['method'] for f in facts)
    fact['admissible_positive'] = False
    assert not document_requests(text)


def test_unbound_semantic_claim_cannot_supply_a_document_or_actor():
    from app.services.local_semantic_facts import grounded
    fact = {'text': 'mande el comprobante.', 'source_start': 8, 'source_end': 29,
            'position': 8, 'speaker_role': 'GESTOR'}
    assert not grounded(fact, 'Titular: Ya mandé el comprobante.')
    assert not grounded(dict(fact, position=True), 'Gestor: mande el comprobante.')


def test_financial_receipt_uses_accredited_shared_document_fact_and_withdrawal(monkeypatch):
    from app.services import local_semantic_facts as neural
    from app.services.operational_script_evidence import receipt_request_evidence
    from app.services.conversation_evidence import normalize
    text = 'Gestor: Facilítenos el comprobante por WhatsApp.'
    value = normalize(text)[8:]
    fact = {'kind':'DOCUMENT_REQUEST', 'admissible_positive':True,'speaker_role':'GESTOR',
        'object_lemmas':['comprobante'],'text':value,'position':8,'source_start':8,
        'source_end':len(normalize(text)),'end_position':len(normalize(text)),
        'method':'NEURAL_DEPENDENCY_LOCAL_SOURCE_BOUND'}
    monkeypatch.setattr(neural, 'evidence', lambda *a: {'facts':[fact]})
    result = receipt_request_evidence(text)
    assert result['requested'] and result['channel']=='WHATSAPP'
    assert any(r['method']==fact['method']for r in result['request_evidence'])
    result = receipt_request_evidence(text + ' Gestor: No es necesario el comprobante.')
    assert not result['requested'] and result['withdrawn_request_evidence']
