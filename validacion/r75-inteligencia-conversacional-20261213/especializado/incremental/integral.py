"""Single local experimental run. Status and notes cannot enter the input to MRS."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import argparse,json
from hechos import require,sha,units,validate
from citas import claims as locate_claims
from indice_hechos import evidence_index
from priorizar import Detector,decode
from memoria import attach_terms,reconstruct,slots,_AMOUNT,_DATE
from integracion_calidad import gate_duration,learned_metadata
from app.conversation_core.acoustics import WhisperRecognizer,transcription_quality
from app.conversation_core.financial_policy import evaluate_plan
from app.services.analytics_service import AnalyticsService
from app.services.arco_context_evidence import positive_knowledge_denial
from app.services.message_contact_evidence import message_contact_evidence
from app.services.conversation_evidence import normalize
from app.services.negotiation_chronology import payment_method_only

ALLOWED=('fecha','campana','fecha_asignacion','vencimiento','corte','mora','pago_minimo',
         'saldo_total','asignacion','numero_de_tarjeta')
PAY={'COMPROMISO','RECHAZO','RETRACTACION','TENTATIVA','PAGO_PREVIO','PAGO_NEGADO'}
NAMES={'ACEPTADO':'FIRME','CONDICIONADO':'TENTATIVO','PROPUESTO':'TENTATIVO',
       'INCOMPLETO':'TENTATIVO','RECHAZADO':'RECHAZO','REVOCADO':'TENTATIVO',
       'PAGO_PREVIO':'REPORTADO'}
STATUS={'FIRME':'CONVENIO','TENTATIVO':'NO DEFINE FECHA DE PAGO','RECHAZO':'NEGATIVA DE PAGO',
        'DESCONOCE':'NO CONOCEN A DEUDOR','NORECADO':'SE NIEGAN A TOMAR RECADO'}


def operational(context):
    sheet=context.get('datos_excel_original') or {}
    return {k:context.get(k,sheet.get(k)) for k in ALLOWED if k in context or k in sheet}


def role_from_status(status,contact):
    if 'FAMILIAR' in status:return 'FAMILIAR'
    if 'TERCERO' in status or 'TRABAJO' in status or 'NO CONOCEN' in status:return 'TERCERO'
    if 'TITULAR' in contact:return 'TITULAR'
    if 'TERCERO' in contact:return 'TERCERO'
    return 'DESCONOCIDO'


def state(raw):
    status=raw['status']
    if 'MENSAJE' in status or status.startswith('RECADO'):return 'RECADO'
    if 'NIEGAN A TOMAR' in status:return 'NORECADO'
    if 'NO CONOCEN' in status:return 'DESCONOCE'
    if raw['firm']:return 'FIRME'
    if raw['past']:return 'REPORTADO'
    if 'NEGATIVA' in status:return 'RECHAZO'
    if 'NO DEFINE' in status:return 'TENTATIVO'
    return 'INCIERTO'


def norm(t,context):
    # Preserve ASR containers. Exclude filenames, saved decisions, reviewer metadata and Excel label.
    clean=replace(deepcopy(t),file_name='audio.wav',audio_path='',metadata={},txt_path='',json_path='')
    r=AnalyticsService.analyze_transcription(clean,operational(context))
    m=r.metadata
    n=m.get('negotiation_validation') or {}
    sv=m.get('status_validation') or {}
    status=sv.get('detected_status') or ''
    active=n.get('active_negotiation') or {}
    firm=bool(n.get('commitment_confirmed') and n.get('agreement_amount_confirmed')
              and n.get('payment_date_confirmed') and not active.get('channel_only_intention'))
    result=dict(status=status,role=role_from_status(status,m.get('quality_contact_type') or ''),
                quality=m['shared_classification']['clasificacion'],score=r.compliance_score,
                firm=firm,past=bool(n.get('payment_already_made')),kind=active.get('kind'))
    result['intent']=state(result)
    return result,m


def align(text,spans,facts):
    # Translate normalized offsets back to exact ASR slices without choosing arbitrary repetitions.
    src=normalize(text)
    start=0
    for s in spans:
        piece=normalize(text[s['lo']:s['hi']])
        at=src.find(piece,start)
        if at<0 or src[start:at].strip():
            raise ValueError('No se pudo alinear la fuente')
        start=at+len(piece)
        yield [x for x in facts if isinstance(x.get('position'),int) and at<=x['position']<start]


def evidence_indices(text,spans,facts):
    return [i for i,group in enumerate(align(text,spans,facts))
            if any(x['kind']!='UTTERANCE' and normalize(x['text_evidence']) and
                   normalize(text).startswith(normalize(x['text_evidence']),x['position']) for x in group)]


def interpret(model,text,facts,features=None,prior=()):
    x,spans=features if features is not None else model.features(text)
    initial=decode(model.runtime.run(None,{'x':x})[0])
    events=[]
    revisions=[]
    # Map structured MRS observations back to their source. Repeated fragments remain ambiguous.
    source=normalize(text)
    contact=message_contact_evidence(text)
    denial=positive_knowledge_denial(text)
    contact['denial']=[{'text':denial['evidence']}] if denial['confirmed'] else []
    observations={}
    cursor=0
    offsets=[]
    for s in spans:
        fragment=normalize(text[s['lo']:s['hi']])
        start=source.find(fragment,cursor)
        require(start>=0,'Fuente desalineada')
        cursor=start+len(fragment)
        offsets.append((start,cursor))
    for kind,items in contact.items():
        for item in items:
            q=normalize(item['text'])
            if q and source.count(q)==1:
                end=source.index(q)+len(q)-1
                for j,(a,b) in enumerate(offsets):
                    if a<=end<b:
                        observations.setdefault(j,[]).append(kind)
                        break
    anchor=None
    speaker=None
    suspended={}
    for i,(s,group) in enumerate(zip(spans,align(text,spans,facts),strict=True)):
        fields,gaps,ok=initial[i]
        f=dict(fields)
        quote=text[s['lo']:s['hi']]
        ev=dict(index=i,evidence=dict(start=s['lo'],end=s['hi'],quote=quote),initial=fields,
                fields=f,margin=gaps,coherent=ok)
        events.append(ev)
        question='?' in quote or '¿' in quote
        people={r['speaker_role'] for r in group if r['kind']=='UTTERANCE'}-{'NO DETERMINADO'}
        evidence=[r for r in group if r['kind'] in ('PAYMENT_DECISION','PAYMENT_RESPONSE')
                  and r['object']=='PAYMENT' and r.get('validity')!='INVALID']
        turns=[r for r in group if r['kind']=='UTTERANCE']
        channel=payment_method_only(quote)
        terms=bool(slots(ev,_AMOUNT) or slots(ev,_DATE))
        kinds={r['intention'] for r in evidence if r['intention'] in
               ('REJECTION','ACCEPTANCE','CONDITIONAL') and r['speaker_role']!='GESTOR'}
        ev.update(contact=observations.get(i,[]),channel=channel,question=question,conditional=any(r['conditional'] for r in evidence),
                  message_receipt=any(r['kind']=='MESSAGE_RECEIPT' and r.get('validity')!='INVALID' for r in group),
                  prior_match=any(normalize(p) in normalize(quote) for p in prior if isinstance(p,str) and normalize(p)))
        if len(kinds)==1 and not channel:
            ev['payment_response']=next(iter(kinds))
        if len(kinds)>1:
            ev['disputed']=True
        if len(people)==1 and next(iter(people)) in ('GESTOR','TITULAR','FAMILIAR','TERCERO'):
            f['actor']=next(iter(people))
        if f['accion']=='TRANSFERENCIA' and not question:
            if anchor is not None and speaker=='TITULAR':
                suspended[speaker]=anchor
            anchor=speaker=None
        if f['accion']=='IDENTIDAD' and f['actor'] in ('TITULAR','FAMILIAR','TERCERO') and not question:
            if speaker and f['actor']!=speaker:
                if anchor is not None and speaker=='TITULAR':
                    suspended[speaker]=anchor
                anchor=None
            speaker=f['actor']
            if speaker in suspended and anchor is None:
                anchor=suspended.pop(speaker)
        if ev.get('payment_response') and not question and not ev.get('disputed'):
            if anchor is not None and anchor<i:
                ev['response_to']=anchor
            if (ev['payment_response']=='ACCEPTANCE' and f['actor']=='TITULAR'
                    and f['accion'] not in ('PAGO_PREVIO','RECHAZO','RETRACTACION','TENTATIVA')
                    and not ev['conditional'] and (anchor is not None or terms)
                    and not any(t['intention'] in ('HISTORY','INSTRUCTION_REHEARSAL','QUOTED_OR_HYPOTHETICAL')
                                for t in turns)):
                f.update(accion='COMPROMISO',intencion='NEGOCIAR',tiempo='FUTURO',
                         condicion='NINGUNA',aceptacion='SI',negacion='NO')
        if channel or question and f['accion'] in PAY:
            f.update(accion='OTRO',aceptacion='NO_APLICA',condicion='PREGUNTA' if question else 'INCIERTA')
        if question and terms and not ev['prior_match'] and not channel and (f['actor']=='GESTOR' or people=={'GESTOR'}):
            f.update(accion='OFERTA',actor='GESTOR',intencion='NEGOCIAR',condicion='PREGUNTA',aceptacion='NO_APLICA')
        if f['accion']=='OFERTA' and f['actor']=='GESTOR':
            anchor=i
            if speaker=='TITULAR':
                suspended.pop(speaker,None)
        elif anchor is not None and not question and not channel and f['actor']!='GESTOR':
            history=reconstruct(events[:-1],include_financial=False)
            if history['negotiating'] is None:
                anchor=None
            else:
                plan=history['plans'][history['negotiating']]
                ev['prior_plan']=dict(state=plan['state'],terms=plan['history'],conditions=plan['conditions'])
                anchor=plan['history'][0] if plan['state'] not in ('RECHAZADO','REVOCADO') else None
        if anchor is not None and anchor<i and not question and not channel and f['actor']!='GESTOR':
            # Reuse the frozen head with the live antecedent, even after a long interruption.
            pair=decode(model.runtime.run(None,{'x':x[[anchor,i]]})[0])[-1]
            proposed,_,consistent=pair
            ev.update(antecedent=anchor,context_prediction=proposed)
            response={r['intention'] for r in evidence}
            if consistent and proposed['accion'] in PAY and proposed['actor'] in ('TITULAR','FAMILIAR'):
                if proposed['accion']=='COMPROMISO':
                    permit=not plan['conditions'] and response=={'ACCEPTANCE'} and not any(r['conditional'] for r in turns+evidence)
                else:
                    permit=proposed['accion']==f['accion'] or (proposed['accion']=='TENTATIVA' and 'CONDITIONAL' in response)
                if permit and (speaker is None or proposed['actor']==speaker):
                    f.update(proposed)
            if f['accion'] in ('RECHAZO','RETRACTACION'):
                anchor=None
        if any(r['contradictions'] for r in evidence):
            f.update(accion='OTRO',aceptacion='DUDOSA',condicion='INCIERTA')
            ev['disputed']=True
        if f['accion']=='COMPROMISO' and (not ok or not any(r['intention']=='ACCEPTANCE' for r in evidence)
                or any(r['conditional'] or r['negated'] for r in evidence)):
            f.update(accion='OTRO',aceptacion='DUDOSA',condicion='INCIERTA')
        try:
            validate(f)
            ev['coherent']=True
        except ValueError:
            ev['coherent']=False
            ev['fields']=dict(f,accion='OTRO',aceptacion='DUDOSA')
        if fields!=ev['fields']:
            revisions.append(dict(index=i,previous=fields,current=ev['fields'],antecedent=ev.get('antecedent')))
    before=[dict(e['fields']) for e in events]
    attach_terms(events)
    for e,old in zip(events,before,strict=True):
        if e['fields']!=old:
            try:
                validate(e['fields'])
            except ValueError:
                e['coherent']=False
            revisions.append(dict(index=e['index'],previous=old,current=e['fields'],
                                  antecedent=e.get('response_to'),source='MARCO_FINANCIERO'))
    mem=reconstruct(events)
    for e,row in zip(events,mem['events'],strict=True):
        if e.get('response_to') is not None and e['response_to'] not in row['links']:
            row['links'].append(e['response_to'])
    for p in mem['plans']:
        for a,b in zip(p['history'],p['history'][1:]):
            revisions.append(dict(previous_event=a,new_event=b,old=mem['events'][a]['state'],new=mem['events'][b]['state']))
    return dict(events=events,memory=mem,revisions=revisions,source=sha(text),model=model.model_id)


def resolve(trace,meta,base):
    """Contrast ordered source-bound decisions with semantic events. No policy authority."""
    mem=trace['memory']
    events=trace['events']
    role=base['role']
    facts=[e for e in events if e['coherent'] and not e.get('disputed')]
    def action(e):
        return e['fields']['accion']
    def actor(e):
        return e['fields']['actor']
    def response(e):
        return e.get('payment_response')
    identity=[e for e in facts if action(e)=='IDENTIDAD' and actor(e) in ('TITULAR','FAMILIAR','TERCERO')
              and '?' not in e['evidence']['quote']]
    payer=[e for e in facts if actor(e)=='TITULAR' and action(e) in PAY
           and not e.get('question') and not e.get('channel')]
    offers=[e for e in facts if actor(e)=='GESTOR' and action(e)=='OFERTA']
    decisions=[e for e in events if response(e) and not e.get('disputed') and not e.get('channel')
               and not e.get('secondary') and not (e.get('elliptical') and not e['coherent'])]
    messages=[e for e in facts if action(e) in ('RECADO_ACEPTADO','RECADO_RECHAZADO','DESCONOCIMIENTO')
              and actor(e) in ('TERCERO','FAMILIAR') and not e.get('question')]
    received=[e for e in events if 'acceptance' in e['contact']]
    family=[e for e in events if 'family' in e['contact']]
    relation=[e for e in events if 'third_party_relationships' in e['contact'] or 'work_relationships' in e['contact']]
    knowledge=[e for e in events if 'denial' in e['contact']]
    requests=[e for e in facts if action(e)=='RECADO_PROPUESTO' and actor(e)=='GESTOR']
    handovers=[e['index'] for e in facts if action(e)=='TRANSFERENCIA' and not e['question']]
    if handovers:
        # Do not bind delivery to a prior voice.
        received=[e for e in received if e['index']>handovers[-1]]
        family=[e for e in family if e['index']>handovers[-1]]
        relation=[e for e in relation if e['index']>handovers[-1]]
        knowledge=[e for e in knowledge if e['index']>handovers[-1]]
        requests=[e for e in requests if e['index']>handovers[-1]]
        messages=[e for e in messages if e['index']>handovers[-1]]
    prior=[e for e in payer if action(e)=='PAGO_PREVIO']
    reports=[e for e in events if e.get('prior_match')]
    support=[]
    reason='SIN_RESPALDO'
    intent='INCIERTO'
    plan=mem['plans'][mem['active']] if mem['active'] is not None else None
    scoped=plan and plan['actor']=='TITULAR' and not plan['conditions']
    # The final addressee of a message need not be the person negotiating.
    contact_scope=bool(family or relation or knowledge or
                       base['role'] in ('TERCERO','FAMILIAR') and (received or requests or messages))
    holder_identity=any(actor(e)=='TITULAR' and e['margin']['actor']>.12 for e in identity)
    holder=role=='TITULAR' or (holder_identity and bool(decisions or payer) and not contact_scope)
    previous=bool((base['past'] and (reports or prior)) or (reports and prior))
    if previous and reports and role=='DESCONOCIDO' and not (family or relation or received or knowledge):
        holder=True
    if role=='DESCONOCIDO' and not contact_scope and (previous and prior or decisions and payer):
        holder=True
    if role=='DESCONOCIDO' and not contact_scope and offers and any(e['index']>offers[0]['index'] and
            action(e)=='TENTATIVA' and e['margin']['accion']>.15 for e in payer) and not (family or relation):
        holder=True
    if not contact_scope and role=='DESCONOCIDO' and (prior or payer) and any(
            e['margin']['actor']>.15 and e['margin']['accion']>.15 for e in payer):
        holder=True
    if contact_scope and not decisions and not previous:
        holder=False
    if role=='DESCONOCIDO' and not contact_scope and decisions and offers and any(
            e.get('response_to') is not None and actor(e)=='TITULAR' for e in decisions):
        holder=True
    if holder:
        role='TITULAR'
    elif family and not relation:
        role='FAMILIAR'
    elif relation and not family:
        role='TERCERO'
    last=decisions[-1] if decisions else None
    latest=response(last) if last else None
    conflict=any(e.get('disputed') for e in events) or bool(mem['contradictions'])
    contextual=bool(offers or payer or identity and holder)
    when=last['index'] if last else -1
    later=[e for e in payer if e['index']>when and action(e) in ('TENTATIVA','RETRACTACION','RECHAZO')
           and e['margin']['accion']>.15]
    if previous and not (family or relation or received) and not (last and any(r['index']<when for r in reports+prior)
                                    and latest in ('ACCEPTANCE','REJECTION','CONDITIONAL')
                                    and (last.get('response_to') is not None or base['firm'])):
        intent='REPORTADO'
        support=reports+prior
        reason='PAGO_ANTERIOR'
    elif holder and last and contextual:
        support=[last]
        if last.get('response_to') is not None:
            support.append(events[last['response_to']])
        if latest=='REJECTION':
            intent='RECHAZO' if base['intent']=='RECHAZO' or action(last)=='RECHAZO' else 'TENTATIVO'
            reason='NEGATIVA_O_FALTA_DE_FECHA'
        elif latest=='ACCEPTANCE':
            # Never manufacture terms from a courtesy, channel, past receipt or an isolated yes.
            confirmed=not conflict and not later and not last.get('conditional') and not contact_scope
            # Parcialidades/reestructuras: un plan aceptado puede tener
            # varios importes/fechas; lo estructural es que existan
            # términos, la aceptación esté vinculada a la oferta y el
            # actor sea el titular. Una aceptación elíptica («sí») no
            # necesita que el clasificador la etiquete COMPROMISO.
            terms=bool(plan and plan['amounts'] and plan['dates'])
            complete=scoped and terms and plan['state']=='ACEPTADO' and when in plan['history']
            bound=complete and last.get('response_to') in plan['history']
            if confirmed and complete and bound and actor(last)=='TITULAR':
                intent='FIRME'
                reason='ACEPTACION_CON_TERMINOS'
            else:
                intent='TENTATIVO'
                reason='ACEPTACION_INCOMPLETA_O_CONDICIONADA'
        else:
            intent='TENTATIVO'
            reason='CONDICION'
        support+=later
    elif holder and (payer or offers or plan) and (base['intent'] in ('TENTATIVO','RECHAZO','FIRME')
                                                  or any(action(e)=='TENTATIVA' for e in payer)):
        support=(payer or offers)[-1:]
        intent='RECHAZO' if (base['intent']=='RECHAZO' and support and action(support[-1])=='RECHAZO') else 'TENTATIVO'
        reason='NEGOCIACION_SIN_CIERRE'
    elif not holder and (messages or received or knowledge or family or relation or requests):
        denied=[e for e in messages if action(e)=='DESCONOCIMIENTO']
        refused=[e for e in messages if action(e)=='RECADO_RECHAZADO']
        accepted=[e for e in messages if action(e)=='RECADO_ACEPTADO']
        linked=[e for e in accepted if any(q['index']<e['index'] for q in requests)
                and e['margin']['accion']>.08]
        if (knowledge or denied and base['intent']=='DESCONOCE') and not (family or relation):
            support=knowledge+denied
            intent='DESCONOCE'
            role='TERCERO'
        elif refused and base['intent']=='NORECADO':
            support=refused
            intent='NORECADO'
        elif (received or accepted or ((family or relation or requests) and base['intent']=='RECADO')
              or any(e['message_receipt'] for e in events)) and (
                base['intent']=='RECADO' or ((received and (accepted or requests or family or relation)
                                             or linked and (family or relation)) and not denied and not refused)):
            support=received+accepted+family+relation+requests+[e for e in events if e['message_receipt']]
            intent='RECADO'
            if role not in ('FAMILIAR','TERCERO'):
                role=actor(accepted[-1]) if accepted else 'TERCERO'
        reason='CONTACTO' if support else reason
    if intent=='INCIERTO' and not conflict and not previous and holder and offers and not contact_scope:
        intent='TENTATIVO'
        reason='PROPUESTA_SIN_ACEPTACION'
        support=[offers[-1]]
    if conflict and intent in ('REPORTADO','FIRME'):
        intent='INCIERTO'
        reason='CONTRADICCION'
    if role=='DESCONOCIDO' and not contact_scope and identity and identity[-1]['margin']['actor']>.15:
        role=actor(identity[-1])
    indices=sorted({e['index'] for e in support})
    if intent in ('FIRME','RECHAZO','TENTATIVO') and plan:
        indices=sorted(set(indices+plan['history']+plan['conditions']))
    blockers=[]
    if intent!='FIRME':
        if latest!='ACCEPTANCE':
            blockers.append('ACEPTACION_NO_VIGENTE')
        if not plan or not plan['amounts']:
            blockers.append('IMPORTE_AUSENTE')
        if not plan or not plan['dates']:
            blockers.append('FECHA_AUSENTE')
        if plan and plan['conditions']:
            blockers.append('CONDICIONES_PENDIENTES')
        if conflict:
            blockers.append('CONTRADICCION')
        if role!='TITULAR' or contact_scope:
            blockers.append('ATRIBUCION_NO_ACREDITADA')
        if not blockers:
            blockers.append('VINCULO_NO_ACREDITADO')
    return dict(role=role,intent=intent,firm_blockers=blockers,principal='NEGOCIAR' if holder and intent in
                ('FIRME','TENTATIVO','RECHAZO') else 'ACLARAR_PAGO' if intent=='REPORTADO'
                else 'CONTACTAR' if intent in ('DESCONOCE','RECADO','NORECADO') else 'INCIERTO',
                evidence=indices,reason=reason,baseline=base['intent'],memory=mem['closing'],
                conflict=conflict,authority=False)


def decision(trace,meta,context,duration,base):
    mem=trace['memory']
    resolution=resolve(trace,meta,base)
    trace['resolution']=resolution
    role,intent=resolution['role'],resolution['intent']
    plan=mem['plans'][mem['active']] if mem['active'] is not None else None
    status=STATUS.get(intent,'')
    if intent=='RECADO':status='MENSAJE CON '+role
    typed=None
    if intent=='FIRME' and plan and plan['state']=='ACEPTADO':
        typed=dict(amounts=[s['quote'] for s in plan['amounts']],dates=[s['quote'] for s in plan['dates']],
                   counts=[],evidence=plan['history'])
    policy=evaluate_plan(dict(active_plan=typed,uncertainties=[]),meta,operational(context))
    decision=meta['shared_classification']
    # Integración efectiva: la evidencia aprendida (rol, intención,
    # negociación y estatus resueltos con evidencia vinculada) entra a
    # la misma puerta de calidad MRS en vez de copiar la clasificación
    # r74. Antes solo se actualizaba el estatus si coincidía con Excel
    # y la negociación quedaba con los bloqueos r74, así que la calidad
    # salía idéntica aunque la comprensión mejorara; además el
    # histórico pasaba duración 0 y la puerta marcaba INVALID_DURATION
    # en las 737. No se alteran reglas, penalizaciones ni ponderaciones:
    # los bloqueos de seguridad (privacidad, ARCO, tarjeta, trato,
    # escuchas, fallas críticas) se conservan, la ausencia de Excel no
    # se penaliza ni se inventa coincidencia, y sin evidencia
    # suficiente o con contradicción no se propaga nada.
    context_present=bool(operational(context))
    combined,integration=learned_metadata(
        meta,resolution,plan,status,role,intent,
        policy_negotiation_input=policy.get('negotiation_input'),
        context_present=context_present)
    duration_gate=gate_duration(duration)
    integration.update(duration_unknown=duration_gate is None,
                       quality_before=decision['clasificacion'])
    if integration['propagated']:
        decision=AnalyticsService.shared_quality_decision(combined,decision['score'],
            duration_seconds=duration_gate)
    integration.update(
        quality_after=decision['clasificacion'],
        quality_changed=decision['clasificacion']!=integration['quality_before'],
        blocking_codes=[f.get('code') for f in
                        decision.get('decision_findings') or []
                        if f.get('severity') in ('REVIEW','CRITICAL')],
        quality_basis=('CON_CONTEXTO_EXCEL' if context_present
                       else 'SIN_CONTEXTO_EXCEL'))
    trace['integration']=integration
    return dict(quality=decision['clasificacion'],intent=intent,role=role,firm=intent=='FIRME',status=status,policy=policy['state'],
                policy_alert=bool(policy.get('critical')),closing=mem['closing'],
                integration=integration)


def notes(note,text,decision,trace):
    # Only exact assertions are attestable here. Literal occurrence cannot certify truth.
    if not isinstance(note,str) or not note.strip():return dict(state='SIN_NOTA',claims=[])
    claims=[]
    for q,links in locate_claims(note,text,trace.get('events',[])):
        hit=len(links)==1
        match=links[0] if hit else {}
        claimed=next((name for name,status in STATUS.items() if normalize(status)==normalize(q.strip('. '))),None)
        mem=trace['memory']
        related=[]
        if claimed and mem['active'] is not None:
            related=mem['plans'][mem['active']]['history']
        verdict='CITA_AMBIGUA' if links else 'SIN_SUSTENTO_LITERAL'
        if hit:
            verdict='CITA_LOCALIZADA' if match['source']==q else 'CITA_NORMALIZADA'
        if related and claimed:
            if decision['intent']==claimed:verdict='COINCIDENCIA_PROPUESTA'
            elif {claimed,decision['intent']}=={'FIRME','RECHAZO'}:verdict='CONFLICTO_PROPUESTO'
            else:verdict='INCIERTA'
        claims.append(dict(quote=q,start=match.get('start'),end=match.get('end'),
                           matches=links,
                           result=verdict,events=related))
    return dict(state='REQUIERE_VALIDACION',claims=claims,authority=False)


def run(t,context,model=None,note=None,*,paired=False):
    base,meta=norm(t,context)
    facts=meta['conversation_facts']['facts']
    spans=units(t.text)
    if model is None:
        return dict(result=base,evidence=evidence_indices(t.text,spans,facts),
                    privacy=deepcopy(meta.get('privacy_validation') or {}))
    features=model.features(t.text)
    prior=(meta.get('negotiation_validation') or {}).get('prior_payment_evidence') or []
    trace=interpret(model,t.text,facts,features,prior)
    if getattr(model,'privacy',None):
        trace['privacy_events']=interpret(model.privacy,t.text,facts,features)['events']
    from privacidad import disclosures
    outcome=decision(trace,meta,context,t.duration_seconds,base)
    # El receptor inicial es el interlocutor resuelto con aprendizaje, no
    # solo el rol r74: si no, importes dichos al titular se contaban como
    # atribución pendiente y se inflaban las falsas alertas.
    trace['privacy']=disclosures(trace.get('privacy_events',trace['events']),
                                 outcome['role'] if outcome['role'] in
                                 ('TITULAR','FAMILIAR','TERCERO') else base['role'])
    outcome['principal']=trace['resolution']['principal']
    outcome.update(score=base['score'],mrs_status=base['status'],
                   disagreement=outcome['status']!=base['status'],promotion=False)
    evidence=[e['index'] for e in trace['memory']['events'] if e['state'] not in
              ('OBSERVADO','OTRO_ASUNTO','PREGUNTA','SIN_ANTECEDENTE','REFERENCIA_DUDOSA')
              or e['action'] in ('RECADO_ACEPTADO','RECADO_RECHAZADO','DESCONOCIMIENTO')]
    evidence=sorted(set(evidence+trace['resolution']['evidence']))
    output=dict(result=outcome,evidence=evidence,trace=trace,index=evidence_index(trace,t.text),notes=notes(note,t.text,outcome,trace),
                acoustic=transcription_quality(t.segments or []))
    if paired:
        output['r74']=dict(result=base,evidence=evidence_indices(t.text,spans,facts))
    return output


if __name__=='__main__':
    from app.models.transcriptions import TranscriptionModel
    p=argparse.ArgumentParser()
    p.add_argument('models',type=Path)
    p.add_argument('version',type=Path)
    p.add_argument('input',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--whisper',type=Path)
    p.add_argument('--context',type=Path)
    p.add_argument('--paired',action='store_true')
    p.add_argument('--note',type=Path)
    args=p.parse_args()
    if args.whisper:
        t,acoustic=WhisperRecognizer(args.whisper).transcribe(args.input)
    else:
        t=TranscriptionModel.from_dict(json.loads(args.input.read_text(encoding='utf-8-sig')))
        acoustic={'mode':'ASR_PREVIO'}
    c=json.loads(args.context.read_text(encoding='utf-8-sig')) if args.context else {}
    data=run(t,c,Detector(args.models,args.version),args.note.read_text(encoding='utf-8-sig') if args.note else None,paired=args.paired)
    with args.output.open('x',encoding='utf8') as f:
        json.dump(dict(data,recognition=acoustic),f,ensure_ascii=False,default=str)
