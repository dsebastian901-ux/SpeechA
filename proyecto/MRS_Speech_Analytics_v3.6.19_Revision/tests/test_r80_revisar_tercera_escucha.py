"""Criterio REVISAR confirmado por Danny 2026-12-28.

REVISAR solo por duda de audio tras tercera escucha; lo no-audio
queda NO_VERIFICABLE en cobertura parcial sin penalizar al gestor.
"""
from app.services.audit_context import coverage_evaluation, review_causes
from app.services.quality_decision import evaluate_quality
from app.services.recovery_requests import requests as recovery_requests

BASE = {'quality_contact_type': 'TITULAR',
        'status_validation': {'valid': True, 'detected_status': 'CONVENIO'}}


def decide(metadata=None, score=90, base=None):
    return evaluate_quality(metadata or dict(BASE), score, 80, 120, base)


def test_sin_relacion_excel_no_es_revisar_ni_sin_relacion():
    decision = decide(base={'missing_excel_relation': True})
    assert decision['clasificacion'] == 'APROBADO'
    assert decision['not_verifiable_codes'] == ['SIN_RELACION_EXCEL']
    coverage = coverage_evaluation(
        'CON_EXCEL', {}, {}, {**decision, 'missing_excel_relation': True})
    assert 'relacion_excel' in coverage['not_verifiable']
    assert coverage['external_absence_penalized'] is False


def test_duda_privacidad_tras_tercera_escucha_sigue_revisar():
    metadata = dict(
        BASE,
        privacy_validation={'review_required': True,
                            'reason': 'frase financiera sin atribución'},
        context_audio_validation={
            'present': True, 'valid': True,
            'third_listening_insufficient': ['safety'],
            'readings': [{'attempt': 3, 'purpose': 'safety', 'start': 10,
                          'end': 40, 'text': 'su saldo es...'}]})
    decision = decide(metadata)
    assert decision['clasificacion'] == 'REVISAR'
    review = [f for f in decision['decision_findings']
              if f['severity'] == 'REVIEW']
    assert review and all(f['review_kind'] == 'DUDA_AUDIO' for f in review)
    assert all(f['third_listening_state'] == 'EJECUTADA_INSUFICIENTE'
               for f in review)
    assert all(f['human_decision'] for f in review)
    assert 'privacidad_atribucion' in review_causes(decision)


def test_tercera_escucha_resuelve_y_no_queda_revisar():
    # La relectura atribuyó la frase al titular: el validador ya no
    # marca revisión y la decisión dictamina normal.
    metadata = dict(
        BASE,
        privacy_validation={'review_required': False,
                            'reason': 'frase atribuida al titular'},
        context_audio_validation={'present': True, 'valid': True})
    assert decide(metadata)['clasificacion'] == 'APROBADO'


def test_negociacion_solo_falta_corte_es_no_verificable():
    metadata = dict(BASE, negotiation_validation={
        'valid': False, 'review_required': True,
        'amount_confirmed': True, 'payment_date_confirmed': True,
        'promise_date': '2026-12-30',
        'reasons': ['Falta fecha de corte del Excel para validar vigencia']})
    decision = decide(metadata)
    assert decision['clasificacion'] == 'APROBADO'
    assert 'NEGOTIATION_INVALID_OR_UNCERTAIN' in decision['not_verifiable_codes']


def test_negociacion_duda_de_audio_sigue_revisar():
    metadata = dict(BASE, negotiation_validation={
        'valid': False, 'review_required': True,
        'reasons': ['Importe no confirmado en el audio']})
    assert decide(metadata)['clasificacion'] == 'REVISAR'


def test_nombre_salida_y_estatus_excel_no_bloquean():
    decision = decide(base={'estatus_autorizado': True,
                            'tiene_nombre_final': False})
    assert decision['clasificacion'] == 'APROBADO_SIN_ETIQUETAR'
    assert 'OUTPUT_NAME_MISSING' in decision['not_verifiable_codes']
    metadata = dict(BASE, status_validation={
        'valid': True, 'detected_status': 'CONVENIO',
        'excel_status': 'NEGATIVA DE PAGO', 'matches': None})
    decision = decide(metadata)
    assert decision['clasificacion'] != 'REVISAR'
    assert 'STATUS_NOT_CONFIRMED' in decision['not_verifiable_codes']


def test_sin_evaluacion_no_aprueba_ni_revisa():
    decision = evaluate_quality({}, 95, 80, 120)
    assert decision['clasificacion'] == 'NO_VERIFICABLE'
    assert decision['aprobado'] is False


def test_no_audio_no_consume_tercera_escucha():
    metadata = {'shared_classification': {
        'clasificacion': 'REVISAR',
        'decision_findings': [
            {'code': 'SIN_RELACION_EXCEL', 'severity': 'REVIEW'},
            {'code': 'UNCERTAIN_DISCLOSURE', 'severity': 'REVIEW'}]}}
    routed = {r['finding_code']: r['action']
              for r in recovery_requests(metadata)}
    assert routed['SIN_RELACION_EXCEL'] == 'EXTERNAL_VALIDATION'
    assert routed['UNCERTAIN_DISCLOSURE'] == 'ASR_CANDIDATE'


def test_modalidades_b_c_sin_excel_no_generan_revisar_externo():
    for mode in ('SIN_EXCEL', 'SIN_EXCEL_MANUAL'):
        decision = decide()
        coverage = coverage_evaluation(mode, {}, {}, decision)
        assert decision['clasificacion'] == 'APROBADO'
        assert 'relacion_excel' not in coverage['not_verifiable']
        assert coverage['review_causes'] == []
