from copy import deepcopy
import pytest
from app.services.arco_validation import assess_arco
from app.services.arco_applicability import apply_arco_scope
from app.services.context_evidence_policy import obsolete_listening_lifecycle,unresolved_dependencies
from app.services.quality_decision import evaluate_quality


def scoped(text,contact='TITULAR',unknown=False):
    return apply_arco_scope(assess_arco(text,email_given='privacidad@bradesco.com.mx'in text),text,[],contact,unknown)


def test_holder_does_not_require_unknown_debtor_documents():
    r=scoped('Titular: Quiero cancelar mi tarjeta. Gestor: Puede hacerlo en sucursal.')
    assert not r['applies']and not r['holder_rights_request']and r['reasons']==[]
    assert r['unknown_procedure_assessment_reasons']


def test_holder_rights_request_requires_channel_not_unknown_debtor_script():
    text=('Titular: Deseo ejercer mis derechos ARCO. '
          'Gestor: Para atender su solicitud, envíe su solicitud al correo privacidad@bradesco.com.mx.')
    r=scoped(text)
    assert r['holder_rights_request']and r['holder_rights_valid']and not r['applies']
    assert not r['both_documents_requested']and r['reasons']==[]
    assert not scoped('Titular: Deseo ejercer mis derechos ARCO.')['holder_rights_valid']


def test_unknown_debtor_keeps_all_original_obligations():
    r=scoped('Interlocutor: No conozco a esa persona. Gestor: Para solicitar la baja envíe su INE.',contact='NO CONOCEN A DEUDOR',unknown=True)
    assert r['applies']and not r['complete_procedure']and r['reasons']


def resolved_context():
    return {'contact_validation':{'confirmed':True,'source':'PRIMARY_TRANSCRIPT'},
        'context_audio_validation':{'present':True,'valid':True,'review_required':True,
            'required_findings':['UNIDENTIFIED_CONTACT'],'third_listening_insufficient':['holder']}}


def test_valid_but_insufficient_reading_is_not_an_extra_block_when_primary_identity_is_sufficient():
    m=resolved_context();assert obsolete_listening_lifecycle(m)
    d=evaluate_quality(m,100,80,90,{'missing_excel_relation':False,'tiene_nombre_final':True,'estatus_autorizado':True})
    assert not any(f['code']in{'CONTEXT_AUDIO_THIRD_INSUFFICIENT','CONTEXT_AUDIO_UNVERIFIED'}for f in d['decision_findings'])


@pytest.mark.parametrize('change',[{'risks':[{'type':'INFORMACION_PROTEGIDA_SIN_VOZ_CONFIRMADA'}]},
    {'contradictory_fact_rules':['AMOUNT']},{'primary_conflicting_fact_rules':['financial']},
    {'required_findings':['UNIDENTIFIED_CONTACT','UNKNOWN_NEW_SAFETY_RULE']}])
def test_independent_risks_and_unknown_requirements_cannot_be_closed(change):
    m=resolved_context();m['context_audio_validation'].update(change)
    assert not obsolete_listening_lifecycle(m)


def test_acoustic_identity_itself_cannot_close_its_own_pending_listening():
    m=resolved_context();m['contact_validation']['source']='LOCAL_AUDIO_CONTEXT'
    assert not obsolete_listening_lifecycle(m)


def test_fulfilled_holder_rights_request_closes_its_original_dependency_only():
    m={'arco_validation':{'holder_rights_request':True,'holder_rights_valid':True},
       'context_audio_validation':{'present':True,'valid':False,'required_findings':['ARCO_HOLDER_REQUEST_PENDING']}}
    assert unresolved_dependencies(m)==[]
    m['context_audio_validation']['required_findings'].append('CARD_REFERENCE')
    assert unresolved_dependencies(m)==['CARD_REFERENCE']


def test_phone_for_receipt_is_not_financial_amount_and_full_readback_is_independent():
    from app.services.payment_reference_validation import callback_numbers
    text=('Le proporciono un número de teléfono para que nos comparta el comprobante de pago, '
          'perdón, 122-0334-56, corrobora, 11-22-0334-56, ¿correcto? Correcto.')
    assert [x['digits']for x in callback_numbers(text)]==['1122033456']
    assert callback_numbers('Le proporciono un número de teléfono para el comprobante de pago: 122-0334-56.')==[]
    assert callback_numbers('Le dicto la referencia de tarjeta, confirmo, 11-22-0334-56.')==[]


def test_new_undated_payment_intent_does_not_become_followup_of_old_payment():
    from app.services.analytics_service import AnalyticsService as A
    from app.models.transcriptions import TranscriptionModel
    text=('¿Me puede comunicar con Persona Ejemplo? Sí, soy yo. Habla MRS. '
          'Ya pagué 500 pesos el mes pasado. El banco solicita un pago mínimo de 900 pesos. '
          'Voy a pagar 900 pesos. Le voy a enviar mi comprobante.')
    m=A.analyze_transcription(TranscriptionModel.from_dict({'archivo':'synthetic.ogg','texto':text,
        'duracion_segundos':120,'segmentos':[]}),{'asignacion':'4PV','pago_minimo':900,
        'saldo_total':5000,'fecha':'2026-11-20','estatus_grabacion':'NO DEFINE FECHA DE PAGO'}).metadata
    assert not m['negotiation_validation']['payment_confirmation_case']
    assert m['status_validation']['detected_status']=='NO DEFINE FECHA DE PAGO'
    assert m['negotiation_validation']['promise_date']is None


def test_final_own_amount_replaces_rejected_offer_without_combining_historical_payment():
    from app.services.negotiation_resolution import resolve_negotiation
    s=('Ya pagué 900 pesos. Le ofrecemos un pago mínimo de 1200 pesos hoy. '
       'No voy a poder pagar 1200, pero yo lunes pago 1000 pesos.')
    p=resolve_negotiation(s)
    assert p['single_terms']['amount']==1000
    assert '1200'not in p['plan_text']and '900'not in p['plan_text']


@pytest.mark.parametrize('s',['Gestor: Yo lunes pago 1000 pesos.','Tercero: Yo lunes pago 1000 pesos.',
    'Si consigo dinero voy a pagar 1000 pesos mañana.','Me dijeron que voy a pagar 1000 pesos mañana.'])
def test_own_amount_binding_does_not_invent_recipient_acceptance(s):
    from app.services.payment_lifecycle import own_payment_terms
    assert own_payment_terms(s)==[]


def test_later_payment_instruction_cannot_ignore_a_different_own_confirmed_amount():
    from app.services.current_payment_amounts import explicit_current_amounts,instruction_amount_conflicts
    s=('Titular: Voy a pagar 900 pesos mañana. '
       'Gestor: En la aplicación del banco, ingrese un monto de 1500 pesos.')
    conflicts=instruction_amount_conflicts(explicit_current_amounts(s))
    assert conflicts and conflicts[0]['accepted_amount']==900 and conflicts[0]['instruction_amount']==1500


def test_filename_case_only_keeps_bound_readings_but_account_and_hash_guards_remain(tmp_path):
    from test_r70_context_and_runtime import collect,PLAN,REL
    from app.services.context_audio_recovery import validate
    path,data,record,_=collect(tmp_path,[PLAN]*3)
    assert validate(record,data,REL,path)['valid']
    import os
    alias=path.with_name(path.name.upper())
    if os.name!='nt':path.rename(alias)  # Windows resolves both spellings to the same existing file.
    assert validate(record,data,REL,alias)['valid']
    assert not validate(record,data,dict(REL,pago_minimo=9999),alias)['valid']
    other=alias.with_name('other-recording.ogg');alias.rename(other)
    assert not validate(record,data,REL,other)['valid']
    other.rename(alias);alias.write_bytes(b'changed audio fixture')
    invalid=validate(record,data,REL,alias)
    assert not invalid['valid']and 'AUDIO_SHA256_DISTINTO'in invalid['invalid_reason_codes']
