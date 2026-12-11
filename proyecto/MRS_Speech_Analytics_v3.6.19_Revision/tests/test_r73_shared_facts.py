"""Structural regressions: evidence lifetime, independent status, recovery routing."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import date
import pytest
from app.services.conversation_cache import evaluation_cache, current_cache
from app.services.conversation_facts import shared_evidence, ledger, metrics
from app.services.recovery_requests import requests
from app.services.context_audio_recovery import needs_recovery, _focused_windows, collect
from app.services.analytics_service import AnalyticsService as A
from test_r66_listening_and_deadlines import analysis, REL, CLOSE


def test_shared_evidence_is_content_bound_mutation_safe_and_not_an_acoustic_vote():
    count = []
    @shared_evidence
    def extract(text, segments=(), day=None):
        count.append(1)
        return {'nested': [{'role': segments[0]['speaker_role'], 'day': str(day)}]}
    @evaluation_cache
    def run():
        source = [{'speaker_role': 'GESTOR'}]
        first = extract('same', source, date(2026, 11, 20))
        first['nested'][0]['role'] = 'TITULAR'
        assert extract('same', deepcopy(source), day=date(2026, 11, 20))['nested'][0]['role'] == 'GESTOR'
        source[0]['speaker_role'] = 'TERCERO'
        assert extract('same', source, date(2026, 11, 20))['nested'][0]['role'] == 'TERCERO'
        assert extract('same', source, date(2026, 11, 21))['nested'][0]['day'] == '2026-11-21'
        assert metrics()['independent_acoustic_sources_added'] == 0
    run()
    assert len(count) == 3
    assert current_cache() is None
    run()
    assert len(count) == 6  # No evidence shared with another call/account.


def test_nested_evaluations_join_but_threads_do_not_share_facts():
    @shared_evidence
    def extract(text):
        return {'text': text}
    @evaluation_cache
    def inner(text):
        return extract(text)
    @evaluation_cache
    def outer(text):
        extract(text)
        assert inner(text)['text'] == text
        m = metrics()
        assert sum(r['computed'] for r in m['extractors'].values()) == 1
        assert sum(r['reused'] for r in m['extractors'].values()) == 1
        return text
    with ThreadPoolExecutor(max_workers=3) as pool:
        assert list(pool.map(outer, ['one', 'two', 'three'])) == ['one', 'two', 'three']
    assert current_cache() is None


def test_cache_is_released_after_extractor_error():
    @evaluation_cache
    def broken():
        raise RuntimeError('controlled error')
    with pytest.raises(RuntimeError):
        broken()
    assert current_cache() is None


@pytest.mark.parametrize('label', ['', 'CONVENIO', 'RECADO REF1', 'ACLARACION', 'NO CONOCEN A DEUDOR'])
def test_holder_outcome_and_quality_do_not_come_from_spreadsheet_label(label):
    text = 'Habla MRS. Soy yo. Me comprometo a pagar 900 pesos el día 21 de noviembre.' + CLOSE
    a = analysis(text, dict(REL, estatus_grabacion=label))
    status = a.metadata['status_validation']
    assert a.metadata['quality_contact_type'] == 'TITULAR'
    assert status['detected_status'] == 'CONVENIO'
    assert status['conversation_outcome']['detected_status'] == 'CONVENIO'
    assert a.compliance_score == 100
    decision = a.metadata['shared_classification']
    assert decision['calidad_aprobada']
    assert decision['clasificacion'].startswith('APROBADO')
    assert not status.get('recado_evidence')
    m = a.metadata['conversation_fact_metrics']['extractors']
    assert m['payment_lifecycle.payment_decision_events']['computed'] == 1
    assert m['payment_lifecycle.payment_decision_events']['reused'] >= 1


def test_acl_label_does_not_exempt_missing_collection_without_an_actual_dispute():
    text = 'Habla MRS. Soy yo. Le llamo por su cuenta. Que tenga buen día.'
    results = [analysis(text, dict(REL, estatus_grabacion=label)) for label in ['ACLARACION', 'CONVENIO']]
    for a in results:
        assert 'PEN_SIN_INTENTO_NEGOCIACION' in {p['id'] for p in a.metadata['penalties']}
    assert results[0].compliance_score == results[1].compliance_score


def test_later_accepted_payment_stays_separate_from_route_uncertainty():
    text = ('Gestor: Habla MRS. Titular: Soy yo. No puedo pagar hoy. '
            'Me comprometo a pagar 900 pesos el día 21 de noviembre. '
            'Creo que lo voy a realizar por transferencia.')
    a = analysis(text + CLOSE)
    assert a.metadata['status_validation']['detected_status'] == 'CONVENIO'
    assert a.metadata['negotiation_validation']['amount_confirmed']
    shared = a.metadata['conversation_facts']
    assert shared['active_negotiation']['commitment']['accepted']
    assert any(f['intention'] == 'REJECTION' for f in shared['facts'])
    assert any(f['intention'] == 'ACCEPTANCE' for f in shared['facts'])
    assert all(not f['acoustic_voice_confirmed'] for f in shared['facts'])
    ids = {f['id'] for f in shared['facts']}
    assert all(r['fact'] in ids for f in shared['facts'] for r in f['relations'])


@pytest.mark.parametrize('code', ['ACCOUNT_SOURCE', 'MISTREATMENT_REPORT', 'WAIT_WITHOUT_RESUMPTION',
                                  'FAMILY_CONFIRMATION', 'CONTEXT_AUDIO_CONTRADICTION'])
def test_non_asr_uncertainty_preserves_classification_without_wasting_decoder(tmp_path, code):
    m = {'shared_classification': {'clasificacion': 'REVISAR', 'decision_findings': [
        {'code': code, 'severity': 'REVIEW'}]}, 'quality_contact_type': 'TITULAR'}
    before = deepcopy(m)
    assert not needs_recovery(m)
    assert not _focused_windows({'duracion_segundos': 90}, m)
    def forbidden(*args):
        raise AssertionError('Decoder must not run for external or human validation')
    assert collect(tmp_path / 'absent.wav', {'duracion_segundos': 90}, {}, m, forbidden, 'medium') is None
    assert m == before
    assert requests(m)[0]['classification_preserved'] == 'REVISAR'


def test_external_problem_does_not_suppress_independent_acoustic_privacy_alert():
    m = {'shared_classification': {'clasificacion': 'REVISAR', 'decision_findings': [
        {'code': 'ACCOUNT_SOURCE', 'severity': 'REVIEW'},
        {'code': 'UNCERTAIN_DISCLOSURE', 'severity': 'REVIEW'}]}, 'quality_contact_type': 'TITULAR'}
    assert needs_recovery(m) == {'safety'}


def test_invalid_saved_recovery_never_enters_fact_ledger_as_corroborated():
    raw = {'valid': False, 'fact_validations': [{'rules': [{'rule': 'PAYMENT_PLAN', 'state': 'CONFIRMADO'}]}]}
    assert not ledger('Titular: No puedo pagar.', context_validation=raw)['corroborated_audio_groups']
    assert ledger('Titular: No puedo pagar.', context_validation=dict(raw, valid=True))['corroborated_audio_groups']


def test_export_facts_and_recovery_are_the_actual_checkpoint_sources_and_not_formulas(tmp_path):
    from openpyxl import Workbook, load_workbook
    from app.services.conversation_fact_report import add_fact_sheet, add_recovery_route_sheet
    a = analysis('Gestor: Habla MRS. Titular: Soy yo. No puedo pagar hoy. Me comprometo a pagar 900 pesos el día 21 de noviembre.' + CLOSE)
    item = {'file_name': '=unsafe.wav', 'analytics_metadata': a.metadata}
    wb = Workbook(); add_fact_sheet(wb, [item]); add_recovery_route_sheet(wb, [item])
    path = tmp_path / 'proof.xlsx'; wb.save(path)
    loaded = load_workbook(path)
    facts = a.metadata['conversation_facts']['facts']
    rows = list(loaded['HECHOS_CONVERSACION'].iter_rows(min_row=2, values_only=True))
    assert len(rows) == len(facts)
    assert [r[17] for r in rows] == [f['text_evidence'] for f in facts]
    assert all(not r[8] for r in rows)
    assert loaded['HECHOS_CONVERSACION']['A2'].data_type == 's'
    timing = a.metadata['analysis_stage_seconds']
    assert timing['total'] >= 0
    assert sum(timing[k] for k in ['preparation', 'evidence_validation', 'compliance', 'decision_and_trace']) == pytest.approx(timing['total'])


def test_direct_compliance_has_the_same_shared_evidence_lifetime():
    a = A.calculate_basic_compliance('Habla MRS. Soy yo. Me comprometo a pagar 900 pesos el día 21 de noviembre.' + CLOSE, REL)
    assert a['score'] == 100
    assert current_cache() is None


def test_interrupted_streaming_checkpoint_keeps_last_valid_snapshot_and_backup(tmp_path, monkeypatch):
    import json
    from app.services.batch_service import BatchService
    batch = BatchService()
    monkeypatch.setattr(batch, '_runtime_context', lambda: {})
    audio = tmp_path / 'sample.ogg'; audio.write_bytes(b'not decoded in persistence test')
    batch.set_files([audio])
    path = batch._save_checkpoint(tmp_path / 'project')
    from pathlib import Path
    target = Path(path); first = target.read_bytes()
    batch.items[0]['message'] = 'segundo guardado válido'
    batch._save_checkpoint(tmp_path / 'project')
    current = target.read_bytes(); backup = target.with_name('batch_checkpoint_backup.json')
    assert backup.read_bytes() == first
    original = json.dump
    def interrupted(payload, stream, **kwargs):
        stream.write('{"interrupted":')
        raise OSError('controlled interrupted disk write')
    monkeypatch.setattr(json, 'dump', interrupted)
    with pytest.raises(OSError):
        batch._save_checkpoint(tmp_path / 'project')
    assert target.read_bytes() == current
    assert backup.read_bytes() == first
    monkeypatch.setattr(json, 'dump', original)
    batch._save_checkpoint(tmp_path / 'project')
    assert json.loads(target.read_text())['items'][0]['message'] == 'segundo guardado válido'


@pytest.mark.parametrize('label', ['', 'ACLARACION', 'NO DEFINE FECHA DE PAGO', 'RECADO REF1'])
def test_documentary_cancellation_followup_is_not_a_missing_collection_attempt(label):
    text = ('Gestor: Habla MRS. Titular: Soy yo. Mi tarjeta ya está cancelada. '
            'Gestor: ¿Tiene un número de folio de cancelación? Titular: Sí, 123456. '
            'Gestor: Lo estoy poniendo aquí en sistema para que ya no le generen más llamadas.')
    a = analysis(text, dict(REL, estatus_grabacion=label))
    assert a.metadata['clarification_validation']['cancellation_followup']
    assert a.metadata['status_validation']['detected_status'] == 'ACLARACION'
    assert 'PEN_SIN_INTENTO_NEGOCIACION' not in {p['id'] for p in a.metadata['penalties']}


def test_new_prohibited_settlement_is_not_excused_by_an_earlier_documentary_followup():
    text = ('Habla MRS. Soy yo. Mi tarjeta ya está cancelada. '
            '¿Tiene un número de folio de cancelación? Sí, 123456. '
            'Lo estoy poniendo aquí en sistema para que ya no le generen más llamadas. '
            'Quiero cancelar. ¿Va a liquidar el total? Sí, voy a liquidar el total. '
            'Me comprometo a pagar 2000 pesos el día 21 de noviembre.') + CLOSE
    a = analysis(text)
    assert a.metadata['shared_classification']['clasificacion'] == 'FALLA_GRAVE'


def test_shared_alignment_invalidates_after_in_place_role_and_timing_correction():
    from app.services.conversation_evidence import sentence_evidence, _role_at
    from app.services.payment_lifecycle import frames
    from app.services.conversation_timeline import turns
    @evaluation_cache
    def run():
        text = 'Le informo un pago de 800 pesos.'
        segments = [{'text': text, 'speaker_role': 'GESTOR', 'start': 1, 'end': 7}]
        assert _role_at(text, segments, 4) == 'GESTOR'
        assert frames(text, segments)[0]['role'] == 'GESTOR'
        assert turns(text, segments)[0]['segment_start'] == 1
        segments[0].update(speaker_role='TITULAR', start=2, end=8)
        assert _role_at(text, segments, 4) == 'TITULAR'
        assert frames(text, segments)[0]['role'] == 'TITULAR'
        assert sentence_evidence(text, segments)[0]['start'] == 2
        assert turns(text, segments)[0]['segment_start'] == 2
    run()


@pytest.mark.parametrize('action', ['me puede hacer llegar', 'envíeme', 'necesito que me mande', 'comparta'])
def test_document_requests_share_delivery_intent_for_multiple_document_objects(action):
    from app.services.document_request_facts import document_requests, DEATH_DOCUMENT
    for pattern, name in [(DEATH_DOCUMENT, 'el acta de defunción'), ('comprobante de pago', 'el comprobante de pago')]:
        result = document_requests('Gestor: Por favor, '+action+' '+name+'.', [], pattern)
        assert result
        assert all(not e['acoustic_voice_confirmed'] for e in result)
        assert all(e['position'] < e['end_position'] for e in result)


@pytest.mark.parametrize('prefix', ['Titular: ', 'Tercero: ', 'Me dijeron que ', 'Por ejemplo, ', 'No necesito que ', 'No '])
def test_document_delivery_is_not_inferred_from_other_speaker_quotes_or_negations(prefix):
    from app.services.document_request_facts import document_requests
    assert not document_requests(prefix+'me envíe el acta de defunción.')


def test_death_followup_consumes_delivery_intent_but_still_requires_report_and_contact():
    from app.services.death_followup_evidence import death_followup
    text = ('Tercero: Ya falleció hace dos meses. Gestor: Le dejo el número de WhatsApp 5551234567 '
            'para que me pueda hacer llegar el acta de defunción. Tercero: Sí, a ese número le mando los documentos.')
    result = death_followup(text)
    assert result['valid'] and result['document_request_facts']
    assert not death_followup(text.replace('Ya falleció hace dos meses.', 'No sé si falleció.'))['valid']
    assert not death_followup(text.replace('5551234567', ''))['valid']


@pytest.mark.parametrize('kin', ['pariente', 'familiar', 'prima'])
def test_declared_generic_kinship_does_not_depend_on_original_label(kin):
    from app.services.conversation_evidence import assess_recado
    assert assess_recado('Gestor: ¿Qué es usted del titular? Tercero: Es mi '+kin+'.')['family']


@pytest.mark.parametrize('relative', ['esposo', 'hermana', 'madre'])
def test_someone_speaking_next_to_recipient_is_not_the_credit_holder(relative):
    from app.services.conversation_evidence import assess_recado
    text = 'Es mi '+relative+' que está diciendo eso, pero yo no soy esa persona.'
    assert not assess_recado(text)['family']
    assert assess_recado('Es mi '+relative+'.')['family']


def test_message_receipt_survives_callback_uncertainty_without_approving_quality():
    text = ('Habla MRS. Soy su hermana. ¿Le puedo dejar un recado? Sí, claro. '
            'Dígale que se comunique con nosotros. Le dejo el número 555123456.')
    a = analysis(text, dict(REL, estatus_grabacion='MENSAJE CON FAMILIAR'))
    m = a.metadata
    assert m['message_workflow_validation']['message_received']
    assert not m['message_workflow_validation']['callback_available']
    assert m['status_validation']['detected_status'] == 'MENSAJE CON FAMILIAR'
    assert not m['shared_classification']['calidad_aprobada']
    assert m['shared_classification']['clasificacion'] == 'REVISAR'
    assert any('CALLBACK' in f['code'] for f in m['shared_classification']['decision_findings'])


@pytest.mark.parametrize('instruction', [
    'En la tienda tienen que mencionar vengo a hacer un pago de servicios, le hago un pago de servicios y le van a pedir la referencia.',
    'Le va a indicar que yo voy a pagar 900 pesos mañana y le darán el folio.',
    'Dígale que mi cuenta tiene un pago pendiente y voy a pagar mañana.',
])
def test_rehearsal_does_not_identify_holder_or_invent_commitment(instruction):
    from app.services.conversation_evidence import holder_confirmation, payment_commitment
    text = '¿Me puede comunicar con Persona Ejemplo? Le puedo dejar un recado para cuando regrese. Claro. '+instruction
    assert not holder_confirmation(text)['confirmed']
    assert not payment_commitment(text)['accepted']
    a = analysis('Habla MRS. '+text)
    assert not a.metadata['shared_classification']['calidad_aprobada']


def test_real_later_own_statement_survives_an_earlier_rehearsal():
    from app.services.conversation_evidence import payment_commitment
    text = ('Gestor: En caja tiene que mencionar voy a pagar 500 pesos mañana. '
            'Titular: No, yo me comprometo a pagar 900 pesos el día 21 de noviembre.')
    commitment = payment_commitment(text)
    assert commitment['accepted'] and '900' in commitment['evidence']
    a = analysis('Gestor: Habla MRS. Titular: Soy yo. '+text+CLOSE)
    assert a.metadata['negotiation_validation']['monto_detectado'] == 900
    assert a.metadata['status_validation']['detected_status'] == 'CONVENIO'


@pytest.mark.parametrize('receiver', ['usted', 'con usted', 'para usted'])
def test_accepted_relay_offer_identifies_intermediary_without_family_or_excel(receiver):
    text = ('Habla MRS. ¿Me puede comunicar con Persona Ejemplo? '
            '¿Le puedo dejar '+receiver+' el recado para que cuando se encuentre se lo pueda proporcionar? Claro. '
            'Dígale que se comunique con nosotros. El número telefónico es 5551234567. '
            'En caja tienen que mencionar vengo a hacer un pago de servicios.')
    from app.services.contact_dialogue_resolution import declared_intermediary
    from app.services.message_workflow import absent_message_offer_events
    event = absent_message_offer_events(text)[0]
    assert not event['contact_digits_verified'] and not event['acoustic_voice_identified']
    assert declared_intermediary(text)['confirmed']
    a = analysis(text, dict(REL, estatus_grabacion='MENSAJE CON FAMILIAR'))
    assert a.metadata['quality_contact_type'] == 'TERCERO'
    assert a.metadata['status_validation']['detected_status'] == 'MENSAJE CON TERCERO'
    assert not a.metadata['status_validation']['recado_evidence']['family_phrases']


def test_relay_fact_does_not_override_later_explicit_connection_to_holder():
    from app.services.contact_dialogue_resolution import declared_intermediary
    text = ('Gestor: ¿Le puedo dejar con usted el recado para que cuando regrese se lo pueda proporcionar? '
            'Tercero: Claro. Le paso al titular. Titular: Soy yo, voy a pagar 900 pesos mañana.')
    assert not declared_intermediary(text)['confirmed']


def test_background_speaker_is_not_kinship_proof_or_single_recipient_identity():
    from app.services.conversation_evidence import holder_confirmation, assess_recado
    text = ('¿Me puede comunicar con Persona Ejemplo? Sí. '
            'Es mi esposo que está hablando, yo ya hice el pago de mi cuenta.')
    assert not assess_recado(text)['family']
    assert not holder_confirmation(text)['confirmed']


@pytest.mark.parametrize('inline', [False, True])
def test_real_role_boundary_ends_rehearsal_even_without_sentence_punctuation(inline):
    from app.services.conversation_evidence import payment_commitment
    first = 'En caja tiene que mencionar voy a pagar 500 pesos mañana'
    second = 'Yo me comprometo a pagar 900 pesos el día 21 de noviembre'
    if inline:
        text = 'Gestor: '+first+' Titular: '+second
        segments = []
    else:
        text = first+' '+second
        segments = [{'text':first,'speaker_role':'GESTOR','start':0,'end':8},
                    {'text':second,'speaker_role':'TITULAR','start':8,'end':15}]
    result = payment_commitment(text, segments)
    assert result['accepted'] and '900' in result['evidence']


def test_timeline_cache_cannot_be_changed_by_another_consumer():
    from app.services.conversation_timeline import turns
    @evaluation_cache
    def run():
        text = 'Le comento que el banco le ofrece un pago.'
        a = turns(text); assert a[0]['contextual_role'] == 'GESTOR'
        a[0]['contextual_role'] = 'TITULAR'; a[0]['anchors'].append('not source evidence')
        b = turns(text)
        assert b[0]['contextual_role'] == 'GESTOR'
        assert 'not source evidence' not in b[0]['anchors']
    run()


def test_completed_matching_words_without_actor_route_to_human_and_not_another_asr():
    m = {'shared_classification': {'clasificacion':'REVISAR','decision_findings':[
        {'code':'UNCERTAIN_DISCLOSURE','severity':'REVIEW'}]},
        'context_audio_validation':{'valid':True,'fact_validations':[{'rules':[
            {'rule':'DISCLOSURE','state':'SIN_ATRIBUCION','matching_evidence':[{'listening_index':1},{'listening_index':2}]}]}]}}
    assert requests(m)[0]['action'] == 'HUMAN_ATTRIBUTION'
    assert not needs_recovery(m)
    m['context_audio_validation']['third_listening_pending'] = True
    assert requests(m)[0]['action'] == 'ASR_CANDIDATE'


def test_report_does_not_request_a_medium_model_for_non_asr_validation():
    from app.services.medium_review_plan import plan_for_item
    item = {'file_name':'sample.wav','result':{'texto':'Revisar cuenta.','duracion_segundos':90},
        'analytics_metadata':{'shared_classification':{'clasificacion':'REVISAR','decision_findings':[
            {'code':'ACCOUNT_SOURCE','severity':'REVIEW','reasons':['Cotejar cuenta externa.']}]}}}
    plan = plan_for_item(item)
    assert plan and all(p['required_model'] is None and p['required_action']=='EXTERNAL_VALIDATION' for p in plan)
    assert all(p['execution']=='NO_ASR_EXTERNAL_VALIDATION' for p in plan)


def test_rehearsal_is_preserved_as_an_intention_without_becoming_a_payment():
    facts = ledger('Gestor: En caja tienen que mencionar voy a pagar 500 pesos mañana.')['facts']
    assert any(f['intention']=='INSTRUCTION_REHEARSAL' for f in facts)
    assert not any(f['kind']=='PAYMENT_DECISION' and f['intention']=='ACCEPTANCE' for f in facts)


def test_literal_row_writer_does_not_read_dimensions_and_preserves_cell_types(tmp_path, monkeypatch):
    from openpyxl import Workbook, load_workbook
    from openpyxl.worksheet.worksheet import Worksheet
    from app.services.excel_rows import append_literal_row
    wb = Workbook(); sheet = wb.active
    def forbidden(*args):
        raise AssertionError('No growing-sheet dimension scan is permitted while appending evidence')
    with monkeypatch.context() as patched:
        patched.setattr(Worksheet, 'max_row', property(forbidden))
        patched.setattr(Worksheet, 'max_column', property(forbidden))
        for n in range(1000):
            append_literal_row(sheet, ['=untrusted text', 'Ñ acento', n, True, None], text_format=True)
    path = tmp_path / 'literal.xlsx'; wb.save(path)
    book = load_workbook(path)
    assert book.active.max_row == 1000
    assert book.active['A1000'].value == '=untrusted text'
    assert book.active['A1000'].data_type == 's'
    assert book.active['A1000'].number_format == '@'
    assert book.active['C1000'].value == 999
    assert book.active['D1000'].value is True
