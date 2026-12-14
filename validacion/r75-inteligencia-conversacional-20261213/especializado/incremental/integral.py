"""Single local experimental run. Status and notes cannot enter the input to MRS."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import argparse,json
from hechos import require,sha,units,validate
from citas import claims as locate_claims
from indice_hechos import evidence_index
from priorizar import Detector,decode
from memoria import reconstruct,slots,_AMOUNT,_DATE
from app.conversation_core.acoustics import WhisperRecognizer,transcription_quality
from app.conversation_core.financial_policy import evaluate_plan
from app.services.analytics_service import AnalyticsService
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


def interpret(model,text,facts):
    x,spans=model.features(text)
    initial=decode(model.runtime.run(None,{'x':x})[0])
    events=[]
    revisions=[]
    anchor=None
    speaker=None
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
        if len(people)==1 and next(iter(people)) in ('GESTOR','TITULAR','FAMILIAR','TERCERO'):
            f['actor']=next(iter(people))
        if f['accion']=='TRANSFERENCIA' and not question:
            anchor=speaker=None
        if f['accion']=='IDENTIDAD' and f['actor'] in ('TITULAR','FAMILIAR','TERCERO') and not question:
            if speaker and f['actor']!=speaker: anchor=None
            speaker=f['actor']
        if f['accion'] in ('COMPROBANTE','RECADO_PROPUESTO') or channel:
            anchor=None
        if channel or question and f['accion'] in PAY:
            f.update(accion='OTRO',aceptacion='NO_APLICA',condicion='PREGUNTA' if question else 'INCIERTA')
        if question and terms and not channel and (f['actor']=='GESTOR' or people=={'GESTOR'}):
            f.update(accion='OFERTA',actor='GESTOR',intencion='NEGOCIAR',condicion='PREGUNTA',aceptacion='NO_APLICA')
        if f['accion']=='OFERTA' and f['actor']=='GESTOR':
            anchor=i
        elif anchor is not None and not question and not channel and f['actor']!='GESTOR':
            history=reconstruct(events[:-1])
            if history['active'] is None:
                anchor=None
            else:
                plan=history['plans'][history['active']]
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
    mem=reconstruct(events)
    for p in mem['plans']:
        for a,b in zip(p['history'],p['history'][1:]):
            revisions.append(dict(previous_event=a,new_event=b,old=mem['events'][a]['state'],new=mem['events'][b]['state']))
    return dict(events=events,memory=mem,revisions=revisions,source=sha(text),model=model.model_id)


def decision(trace,meta,context,duration):
    mem=trace['memory']
    actors=[r['actor'] for r in mem['events'] if r['action']=='IDENTIDAD' and r['actor'] in ('TITULAR','FAMILIAR','TERCERO')]
    role=actors[-1] if actors else 'DESCONOCIDO'
    plan=mem['plans'][mem['active']] if mem['active'] is not None else None
    intent=NAMES.get(mem['closing'],'INCIERTO')
    if plan and plan['actor'] in ('TITULAR','FAMILIAR'):
        role=plan['actor']
    msg=[r for r in mem['events'] if r['action'] in ('RECADO_ACEPTADO','RECADO_RECHAZADO','DESCONOCIMIENTO')
         and r['actor'] in ('TERCERO','FAMILIAR') and r['coherent'] and '?' not in r['evidence']['quote']]
    if msg and (not plan or msg[-1]['index']>plan['last']) and not mem['contradictions']:
        role=msg[-1]['actor']
        intent={'RECADO_ACEPTADO':'RECADO','RECADO_RECHAZADO':'NORECADO','DESCONOCIMIENTO':'DESCONOCE'}[msg[-1]['action']]
    if intent=='FIRME' and (role!='TITULAR' or not plan or plan['conditions']):
        intent='INCIERTO'
    status=STATUS.get(intent,'')
    if intent=='RECADO':status='MENSAJE CON '+role
    typed=None
    if intent=='FIRME':
        typed=dict(amounts=[s['quote'] for s in plan['amounts']],dates=[s['quote'] for s in plan['dates']],
                   counts=[],evidence=plan['history'])
    policy=evaluate_plan(dict(active_plan=typed,uncertainties=[]),meta,operational(context))
    decision=meta['shared_classification']
    if policy.get('critical'):
        combined=deepcopy(meta)
        combined.update(negotiation_validation=policy['negotiation_input'],quality_contact_type='TITULAR')
        decision=AnalyticsService.shared_quality_decision(combined,decision['score'],
            duration_seconds=duration)
    return dict(quality=decision['clasificacion'],intent=intent,role=role,firm=intent=='FIRME',status=status,policy=policy['state'],
                policy_alert=bool(policy.get('critical')),closing=mem['closing'])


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
        return dict(result=base,evidence=evidence_indices(t.text,spans,facts))
    trace=interpret(model,t.text,facts)
    outcome=decision(trace,meta,context,t.duration_seconds)
    outcome.update(score=base['score'],mrs_status=base['status'],
                   disagreement=outcome['status']!=base['status'],promotion=False)
    evidence=[e['index'] for e in trace['memory']['events'] if e['state'] not in
              ('OBSERVADO','OTRO_ASUNTO','PREGUNTA','SIN_ANTECEDENTE','REFERENCIA_DUDOSA')
              or e['action'] in ('RECADO_ACEPTADO','RECADO_RECHAZADO','DESCONOCIMIENTO')]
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
