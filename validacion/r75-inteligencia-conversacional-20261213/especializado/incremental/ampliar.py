"""Hand-labelled Mexican Spanish scenarios. Presence and contrast are not decisions."""
from hechos import *
ACTORS=dict(G='GESTOR',R='TERCERO',D='DESCONOCIDO',F='FAMILIAR',T='TITULAR')
LABELS=dict(
 i='IDENTIFICAR IDENTIDAD',d='IDENTIFICAR DESCONOCIMIENTO PRESENTE NINGUNA NO_APLICA SI',
 x='CONTACTAR TRANSFERENCIA FUTURO',u='LOCALIZAR AUSENCIA',c='IDENTIFICAR CONSENTIMIENTO PRESENTE NINGUNA SI',
 r='CONTACTAR RECADO_ACEPTADO FUTURO NINGUNA SI',n='CONTACTAR RECADO_RECHAZADO PRESENTE NINGUNA NO SI',
 m='CONTACTAR RECADO_PROPUESTO PRESENTE PREGUNTA',o='OTRO OTRO',p='NEGOCIAR COMPROMISO FUTURO NINGUNA SI',
 t='NEGOCIAR TENTATIVA FUTURO INCIERTA DUDOSA',N='NEGOCIAR TENTATIVA FUTURO INCIERTA DUDOSA SI',
 f='NEGOCIAR OFERTA FUTURO PREGUNTA',q='NEGOCIAR OTRO PRESENTE PREGUNTA',
 h='ACLARAR MEDIO FUTURO PREGUNTA',v='NEGOCIAR RETRACTACION PRESENTE NINGUNA NO SI',
 j='NEGOCIAR RECHAZO FUTURO NINGUNA NO SI',k='NEGOCIAR TENTATIVA FUTURO CONDICIONAL DUDOSA',
 b='INFORMAR PAGO_NEGADO PASADO NINGUNA NO_APLICA SI',a='INFORMAR PAGO_PREVIO PASADO',
 l='INFORMAR COMPROBANTE PRESENTE NINGUNA NO SI',s='INFORMAR COMPROBANTE FUTURO NINGUNA SI',
 g='INFORMAR AVISO_GENERAL',I='INFORMAR IMPORTE',y='ACLARAR ARCO',z='ACLARAR QUEJA PASADO',
 e='ACLARAR QUEJA',w='NEGOCIAR PRESION FUTURO CONDICIONAL NO_APLICA SI')
SPECIAL={'Gi':'INFORMAR IMPORTE','Gh':'INFORMAR MEDIO PRESENTE','Gd':'IDENTIFICAR IDENTIDAD PRESENTE PREGUNTA',
         'Gs':'INFORMAR COMPROBANTE FUTURO'}


def label(code):
    parts=SPECIAL.get(code,LABELS[code[1]]).split()
    defaults=['','','PRESENTE','NINGUNA','NO_APLICA','NO']
    return dict(zip(NAMES,[ACTORS[code[0]]]+parts+defaults[len(parts):],strict=True))


def generate():
    catalog={r['id']:r for r in json.loads((HERE/'criterios.json').read_text()) if r['coverage']!='control externo'}
    seen={r['text_sha256'] for name in ['semillas','dialogos'] for r in rows(HERE/(name+'.jsonl'))}
    for line in (HERE/'contrastes.txt').read_text().splitlines():
        n,q,a,b,d=line.split('|')
        ref=catalog.pop(int(n))
        for kind,answer in zip(['presencia','contraste','ambiguo'],[a,b,d]):
            code,phrase=answer.split(' ',1) if kind!='ambiguo' else (None,answer)
            text=q+' '+phrase
            span=evidence(text,len(units(text))-1)
            require(sha(text) not in seen and phrase==span['quote'],line)
            seen.add(sha(text))
            item=dict(criterion=int(n),reference=ref['latest'],origin='SYNTHETIC_MRS',kind=kind,
                      text=text,text_sha256=sha(text),evidence=span,fields=label(code) if code else None)
            if code:
                checked(item,text)
            yield item
    require(not catalog,'Faltan referencias')


if __name__=='__main__':
    save(HERE/'ampliacion.jsonl',list(generate()))


def reinforcement():
    # Distinguish acknowledgement of the audio channel from consent to payment.
    for ref,q,code,replies in [
        (21,'¿Todavía me oye del otro lado?',None,['Sí.','Ajá.','Sí, sí.']),
        (81,'¿Se alcanza a oír mi voz?',None,['Sí.','Bueno.','Mande.']),
        (112,'¿Confirma que deposita $320 mañana?','Tp',['Acepto el plan.','Sí, confirmo el pago.']),
        (66,'¿Podrá cubrir el abono?','Tk',['Dependo de que me liberen el préstamo.','Solo si me pagan la comisión.']),
        (119,'¿Sigue firme la cantidad del lunes?','Tk',['El abono sigue sujeto a que llegue el sueldo.','Depende de la nómina.']),
        (25,'¿Sigue vigente el acuerdo?','Tv',['Ya no, échelo para atrás.','No, retiro la promesa.'])]:
        for response in replies:
            text=q+' '+response
            fields=label(code) if code else dict(zip(NAMES,'DESCONOCIDO OTRO OTRO INCIERTO INCIERTA DUDOSA NO'.split()))
            r=dict(criterion=ref,origin='SYNTHETIC_MRS',text=text,text_sha256=sha(text),fields=fields,evidence=evidence(text,1))
            checked(r,text)
            yield r
