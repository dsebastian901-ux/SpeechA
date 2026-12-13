"""Typed plan facts enter existing MRS date policy, never model-made penalties.

This first adapter supports an unambiguous single amount/date. Multi-part
financial validation remains with the legacy evaluator until a richer typed
schedule has independent acceptance; no guessed totals or lost exceptions.
"""
from copy import deepcopy
from app.services.reported_payment_amounts import money_value
from app.services.grave_date_policy import confirmed_grave_payment_date


def evaluate_plan(outcome,metadata,context):
    from app.services.analytics_service import AnalyticsService as A
    plan=outcome.get('active_plan')
    if not plan:return {'state':'NO_ACTIVE_ACCEPTED_PLAN','critical':None}
    if len(plan['amounts'])!=1 or len(plan['dates'])!=1 or plan['counts']:
        return {'state':'MULTIPART_TYPED_POLICY_NOT_YET_VALIDATED','critical':None}
    amount=money_value(plan['amounts'][0]);literal=plan['dates'][0]
    call=A._parse_context_date(context.get('fecha'))
    promise=A._parse_context_date(literal)or A._extract_payment_promise_date('pago el '+literal,context.get('fecha'))
    if not amount or not call or not promise:
        return {'state':'UNRESOLVED_LITERAL_AMOUNT_OR_DATE','critical':None}
    if abs((promise-call).days)>90 and str(promise.year)not in literal:
        return {'state':'AMBIGUOUS_YEAR_NOT_A_CONFIRMED_FAILURE','critical':None}
    n=deepcopy(metadata.get('negotiation_validation')or{})
    policy=n.get('mora_payment_policy')or{}
    if policy.get('mode')not in {'MES_DE_LLAMADA','CORTE_Y_VENCIMIENTO'}:
        return {'state':'MRS_SOURCE_POLICY_UNAVAILABLE','critical':None}
    uncertainty=any(u['topic']in{'PAYMENT','TRANSCRIPT','IDENTITY','ACTOR'}for u in outcome['uncertainties'])
    from app.services.context_evidence_policy import unresolved_dependencies
    pending=unresolved_dependencies(metadata)
    if any(any(term in str(code).upper()for term in ['PAYMENT','NEGOTIATION','AMOUNT','DATE','COMMITMENT'])for code in pending):
        return {'state':'EXISTING_FINANCIAL_LISTENING_NOT_RESOLVED','critical':None,
            'pending_dependencies':pending}
    # Instrument uncertainty is independent of acceptance/date. Existing source
    # conflicts and year/amount safeguards are deliberately NOT cleared.
    n.update(financial_validation_applicable=True,commitment_confirmed=True,
        amount_confirmed=True,agreement_amount_confirmed=True,payment_date_confirmed=True,
        payment_confirmation_case=False,commitment_evidence={'accepted':True,'source_event_ids':plan['evidence']},
        promise_date=promise.isoformat(),review_required=uncertainty,
        installment_window={'applies':False,'valid':False,'reasons':[]})
    expected_total=n.get('saldo_total_esperado')
    if expected_total and amount>float(expected_total):n['datos_saldo_inconsistentes']=True
    critical=confirmed_grave_payment_date(n)
    return {'state':'EVALUATED_BY_EXISTING_MRS_POLICY','critical':critical,
        'normalized_amount':amount,'normalized_date':promise.isoformat(),
        'negotiation_input':n,'new_penalty_points_added':0}
