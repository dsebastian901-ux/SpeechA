"""Anonymized operational regressions; no private acceptance transcripts."""
from datetime import date
from copy import deepcopy
import pytest
from app.services.analytics_service import AnalyticsService as A
from app.services.conversation_timeline import turns,role_evidence
from app.services.context_evidence_policy import unresolved_dependencies
from app.services.payment_reference_validation import find_reference
from app.services.context_rules import announced_hangup
from app.services.conversation_evidence import assess_privacy,assess_home_recovery_warning
from app.services.message_workflow import receipt_events
from app.services.validation_exchange import financial_validation_events
from app.services.accepted_schedule_evidence import accepted_two_part_schedule
from test_r66_listening_and_deadlines import analysis,REL,CLOSE


def test_validation_reply_enters_negotiation_before_financial_checks():
    a=analysis('Habla MRS. Soy yo. Le paso al área de validación. '
        'Indíqueme cuál es el pago que estaría aplicando y la fecha por favor. El día de mañana 700 pesos.'+CLOSE)
    assert a.metadata['status_validation']['detected_status']=='CONVENIO'
    assert a.metadata['negotiation_validation']['monto_detectado']==700
    assert a.metadata['negotiation_validation']['promise_date']=='2026-11-21'
    assert a.metadata['conversation_timeline']


def test_accepted_calendar_replaces_earlier_proposal_and_keeps_date_policy():
    a=analysis('Habla MRS. Soy yo. No puedo pagar todo hoy. '
        '300 el día de hoy, y el día 26 400 y el día 30 de igual forma, 500. '
        'Confirme entonces así sus pagos. Sí.'+CLOSE)
    assert a.metadata['status_validation']['detected_status']=='CONVENIO'
    d=a.metadata['shared_classification']
    assert d['clasificacion']=='FALLA_GRAVE'and d['operational_folder']=='NEGOCIACION_INVALIDA'


def test_unaccepted_calendar_is_not_a_confirmed_plan():
    text='300 el día de hoy, y el día 22 400 y el día 23 500. ¿Quiere anotar un teléfono? Sí.'
    assert not accepted_two_part_schedule(text,[],date(2026,11,20))['confirmed']


def test_second_component_can_be_completed_by_own_answer():
    text=('Es el día de mañana veintiuno de noviembre de trescientos pesos. '
          'Se registraría el día veintitrés en noviembre, en siguiente pago. Sí, de 700. Sí.')
    p=accepted_two_part_schedule(text,[],date(2026,11,20))
    assert p['confirmed']and p['amounts']==[300,700]
    assert [v['date']for v in p['dates']]==['2026-11-21','2026-11-23']


@pytest.mark.parametrize('prefix',['Gestor: ','Tercero: ','Me dijeron que '])
def test_validation_does_not_take_a_collector_third_or_reported_reply(prefix):
    text='Gestor: Indíqueme el monto y la fecha por favor. '+prefix+'El día de mañana 700 pesos.'
    assert not financial_validation_events(text)


def test_dialogue_role_remains_distinct_from_acoustic_identification():
    rows=turns('Le comento que el banco le ofrece un pago. Yo no tengo dinero.')
    assert [r['contextual_role']for r in rows]==['GESTOR','INTERLOCUTOR']
    assert all(not r['acoustic_voice_confirmed']for r in rows)
    assert role_evidence('Titular: Le comento que tengo dinero.',[],10)['speaker_role']=='TITULAR'


def test_explicit_full_card_recap_does_not_guess_echoed_digits():
    expected='1234567890123456'
    text='Le dicto los 16 dígitos de su tarjeta. 12, 12, 34, 34, 56, 56, 78, 78, 90, 90. Sí, es 12, 34, 56, 78, 90, 12, 34, 56.'
    r=find_reference(text,expected)
    assert not r['requires_review']and r['detected'][0]['digits']==expected
    assert r['superseded_ambiguous_dictations']
    assert find_reference('Le dicto los 16 dígitos de su tarjeta. 12, 12, 34, 34, 56, 56, 78, 78.',expected)['requires_review']


def test_a_wrong_complete_card_is_not_erased_by_later_correct_recap():
    text='Le dicto los 16 dígitos de su tarjeta. 12, 34, 56, 78, 90, 12, 34, 99. Sí, es 12, 34, 56, 78, 90, 12, 34, 56.'
    assert find_reference(text,'1234567890123456')['incorrect']


def test_remaining_amount_disclosed_by_collector_to_spouse_is_not_a_payment_report():
    text='Soy su esposa. Le corroboro, queda un restante a cubrir por la cantidad de 800 para cubrir dos mensualidades en atraso.'
    p=assess_privacy(text,third_party_confirmed=True)
    assert p['confirmed_disclosure']
    assert any((e.get('role_evidence')or{}).get('attribution_source')=='CONTEXTUAL_DIALOGUE'for e in p['evidence'])
    assert not assess_privacy('Familiar: Yo pagué 800 pesos ayer.',third_party_confirmed=True)['confirmed_disclosure']


def test_current_asset_seizure_threat_is_detected_without_claiming_acoustic_voice():
    v=assess_home_recovery_warning('Le retiro el beneficio y se le cobre el monto total al domicilio.',mora='C2')
    assert v['confirmed']
    assert not any((e.get('role_evidence')or{}).get('acoustic_voice_confirmed')for e in v['evidence'])
    assert not assess_home_recovery_warning('Titular: Me dijeron que se le cobre el monto total al domicilio.',mora='C2')['confirmed']


def test_announced_termination_needs_current_collector_task_context():
    assert announced_hangup('Lamentablemente voy a terminar la llamada. Mi finalidad de la llamada es solicitarle pago.')['unilateral']
    assert not announced_hangup('Voy a terminar la llamada. Estoy ocupado.')['unilateral']
    assert not announced_hangup('Me dijeron que voy a terminar la llamada. Mi finalidad de la llamada es solicitarle pago.')['unilateral']


def test_own_request_for_contact_to_relay_is_reception_not_promise_of_payment():
    text=('Es importante que el titular se ponga en contacto. Si quiere denme el número para avisarle. '
          'Sí, claro, es el 5550001122 para que él se comunique. Sí.')
    assert any(e['method']=='RECEPCION_INICIADA_POR_TERCERO_CON_RETORNO_DISPONIBLE'for e in receipt_events(text))
    assert not any(e['method']=='RECEPCION_INICIADA_POR_TERCERO_CON_RETORNO_DISPONIBLE'for e in receipt_events('Gestor: Denme el número para avisarle. Es el 5550001122 para que él se comunique.'))


def test_generic_lifecycle_closes_only_when_all_concrete_facts_are_independently_resolved():
    m={'context_audio_validation':{'present':True,'valid':False,'required_findings':['STATUS_INVALID']},
       'context_recovery_requirements':['CONTEXT_AUDIO_UNVERIFIED','CONTEXT_AUDIO_THIRD_INSUFFICIENT'],
       'status_validation':{'detection_confidence':'ALTA','evidence':'explicit own response'}}
    assert unresolved_dependencies(m)==[]
    bad=deepcopy(m);bad['status_validation']['evidence']=''
    assert 'STATUS_INVALID'in unresolved_dependencies(bad)
    assert 'CONTEXT_AUDIO_UNVERIFIED'in unresolved_dependencies(bad)


def test_stale_arco_unknown_debtor_requirement_does_not_apply_to_identified_holder():
    m={'context_audio_validation':{'present':True,'valid':False,'required_findings':['ARCO_INCOMPLETE']},
       'arco_validation':{'applies':False,'holder_rights_request':False}}
    assert not unresolved_dependencies(m)
    a=analysis('Habla MRS. Soy yo. Quiero acceso a mi aplicación. No tengo dinero hoy.')
    assert a.metadata['arco_validation']['workflow']=='NO_APLICA'
    assert not a.metadata['arco_validation']['holder_rights_request']


def test_explained_partial_does_not_receive_penalty_for_omitted_explanation():
    a=analysis('Habla MRS. Soy yo. Indíqueme cuál es el pago y la fecha por favor. El día de mañana 100 pesos. '
        'Le confirmo el pago parcial; sigue generando interés y no libera la cuenta de cobranza.'+CLOSE)
    assert a.metadata['negotiation_validation']['partial_explanation']
    assert not any(p['id']=='PEN015'for p in a.metadata['penalties'])


def test_payment_enumeration_after_es_en_is_not_lost():
    a=analysis('Habla MRS. Soy yo. Me comprometo a pagar 700 pesos mañana. '
        'Le menciono las tiendas donde puede pasar a cubrir su pago. Es en Farmacias del Ahorro y Chedraui. Envíe el comprobante por WhatsApp.')
    assert a.metadata['convenio_payment_validation']['minimum_places_met']


def test_physical_choice_does_not_require_details_of_an_unselected_transfer():
    from app.services.payment_instruction_validation import transfer_is_option_listing
    text='Puede pagar en Farmacias del Ahorro o mediante transferencia desde Santander. Voy a ir a la tienda directa.'
    assert transfer_is_option_listing(text,[],['FARMACIAS DEL AHORRO'])
    assert not transfer_is_option_listing('Transfiera a la cuenta bancaria 123456. '+text,[],['FARMACIAS DEL AHORRO'])


@pytest.mark.parametrize('source_answer,expected_confirmed',[('No se entiende.',True),('No.',False)])
def test_medium_joint_reply_is_bound_and_consumed_without_voting_away_a_source_refusal(tmp_path,source_answer,expected_confirmed):
    from app.services import context_audio_recovery as C
    from app.services.context_evidence_policy import confirmed_fact
    from test_r66_listening_and_deadlines import collect,PLAN
    parts=['Habla MRS. Soy yo.','Indíqueme cuál es el pago y la fecha por favor.',source_answer,CLOSE]
    data={'archivo':'sample.wav','ruta_audio':str(tmp_path/'sample.wav'),'texto':' '.join(parts),'duracion_segundos':120,
        'segmentos':[{'texto':v,'inicio':a,'fin':b}for v,a,b in zip(parts,[0,10,20,45],[8,19,30,80])],'modelo':'small'}
    path,data,record,_=collect(tmp_path,[PLAN]*64,data=data)
    read='Indíqueme cuál es el pago y la fecha por favor. El día de mañana 700 pesos.'
    record['groups']=[{'purpose':'financial','primary_text':source_answer,'attempts':[
        {'text':read,'segments':[],'start':10 if beam==5 else 8,'end':35 if beam==5 else 37,'beam_size':beam}for beam in[5,10]]}]
    record['record_sha256']=C.record_digest(record)
    a=analysis(data['texto'],path=path,record=record,segments=data['segmentos'])
    if expected_confirmed:
        assert confirmed_fact(a.metadata['context_audio_validation'],'AMOUNT')
        assert a.metadata['negotiation_validation']['reviewed_payment_plan']
        assert a.metadata['status_validation']['detected_status']=='CONVENIO'
    else:
        assert not a.metadata['negotiation_validation']['reviewed_payment_plan']
        assert not a.metadata['shared_classification']['aprobado']


def test_timeline_excel_keeps_attribution_and_literal_text_without_formula_execution():
    from openpyxl import Workbook
    from app.services.conversation_timeline import add_timeline_sheet
    book=Workbook();rows=turns('Le comento que el banco ofrece un pago. Yo no tengo dinero.')
    rows.append(dict(rows[0],text='=cmd()'))
    sheet=add_timeline_sheet(book,[{'file_name':'sample.wav','analytics_metadata':{'conversation_timeline':rows}}])
    assert sheet.max_row==4
    assert sheet.cell(4,12).value=='=cmd()'and sheet.cell(4,12).data_type=='s'
    assert not any(sheet.cell(n,11).value for n in range(2,5))


def test_bank_service_complete_readback_is_counted_without_collapsing_echoes():
    from app.services.bank_service_evidence import bank_service_payment
    t=('Vamos a hacer con la de BBVA. Ahí selecciona pago de un servicio y utiliza el número de convenio. '
       'Convenio es 10 42 10 42 37 37 8, me lo confirma por favor 10 42 37 8 correcto.')
    v=bank_service_payment(t)
    assert v['authorized_banks']==['BBVA']and not v['review_required']


def test_wrong_complete_bank_code_is_not_forgiven_by_a_correct_readback():
    from app.services.bank_service_evidence import bank_service_payment
    t=('Vamos a hacer con la de BBVA. Seleccione pago de un servicio. Convenio es 1042399. '
       'Me lo confirma por favor 10 42 37 8 correcto.')
    assert bank_service_payment(t)['review_required']


def test_company_phonetic_variant_requires_institutional_presentation():
    from app.services.operational_script_evidence import company_alias_evidence
    assert company_alias_evidence('Me comunico de Jurídico, me rees en representación del banco.')
    assert not company_alias_evidence('Me rees de lo que me pasó.')


def test_medium_fields_preserve_conflict_with_an_explicit_amount_even_when_followed_by_date():
    from app.services.context_financial_fields import joint_fields_from_reading
    parts=['Indíqueme cuál es el pago y la fecha por favor.','La cantidad es de 650 pesos, el día de mañana.']
    data={'texto':' '.join(parts),'segmentos':[{'texto':v,'inicio':a,'fin':b}for v,a,b in zip(parts,[10,20],[19,30])]}
    read={'text':parts[0]+' El día de mañana 700 pesos.','start':8,'end':35}
    fields=joint_fields_from_reading(data,read,REL)
    assert any(f['rule']=='AMOUNT'and f['source_conflict']for f in fields)
