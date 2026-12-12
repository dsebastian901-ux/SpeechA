"""A lifecycle marker must not recreate non-acoustic recovery requests."""
from copy import deepcopy
import pytest
from app.services.recovery_requests import requests
from app.services.context_audio_recovery import needs_recovery


def metadata(codes, wrapper='CONTEXT_AUDIO_REQUIRED_INVALID'):
    return {'quality_contact_type':'TITULAR',
        'shared_classification':{'clasificacion':'REVISAR','decision_findings':[
            {'code':c,'severity':'REVIEW'}for c in [*codes,wrapper]]},
        'context_audio_validation':{'required_findings':codes}}


@pytest.mark.parametrize('wrapper', ['CONTEXT_AUDIO_REQUIRED_INVALID','CONTEXT_AUDIO_UNVERIFIED','CONTEXT_AUDIO_THIRD_REQUIRED'])
@pytest.mark.parametrize('code', ['MISTREATMENT_REPORT','WAIT_WITHOUT_RESUMPTION','ACCOUNT_SOURCE','FINANCIAL_CONFIRMATION'])
def test_non_acoustic_dependency_is_not_recreated_by_a_wrapper(code,wrapper):
    m=metadata([code],wrapper);before=deepcopy(m)
    assert not needs_recovery(m)
    assert all(r['action']!='ASR_CANDIDATE'for r in requests(m))
    assert m==before and m['shared_classification']['clasificacion']=='REVISAR'


def test_independent_acoustic_uncertainty_still_requests_recovery():
    assert 'financial'in needs_recovery(metadata(['WAIT_WITHOUT_RESUMPTION','RECEIPT_UNCERTAIN']))


def test_missing_specific_dependencies_cannot_silently_skip_a_pending_listen():
    assert needs_recovery(metadata([]))


def test_role_only_consensus_cannot_become_acoustic_again_via_its_wrapper():
    m=metadata(['OFFENSIVE_LANGUAGE']);m['context_audio_validation'].update(valid=True,
        fact_validations=[{'rules':[{'rule':'OFFENSE','state':'SIN_ATRIBUCION',
            'matching_evidence':[{'listening_index':1},{'listening_index':2}]}]}])
    assert not needs_recovery(m)
    assert m['shared_classification']['clasificacion']=='REVISAR'
