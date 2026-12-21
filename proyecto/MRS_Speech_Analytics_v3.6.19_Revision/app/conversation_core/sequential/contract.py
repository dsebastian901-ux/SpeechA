"""Unchanged semantic field contract for the frozen specialized model."""
import hashlib,json
from app.conversation_core.specialized import units

FIELDS={
    'actor':'GESTOR TITULAR FAMILIAR TERCERO DESCONOCIDO',
    'intencion':'IDENTIFICAR NEGOCIAR INFORMAR LOCALIZAR ACLARAR CONTACTAR OTRO',
    'accion':'IDENTIDAD DESCONOCIMIENTO AUSENCIA OFERTA COMPROMISO TENTATIVA RECHAZO RETRACTACION PAGO_PREVIO PAGO_NEGADO COMPROBANTE MEDIO RECADO_PROPUESTO RECADO_ACEPTADO RECADO_RECHAZADO AVISO_GENERAL IMPORTE MORA_DETALLADA CONSENTIMIENTO TRANSFERENCIA QUEJA ARCO PRESION OTRO',
    'tiempo':'PASADO PRESENTE FUTURO INCIERTO',
    'condicion':'NINGUNA CONDICIONAL PREGUNTA INCIERTA',
    'aceptacion':'SI NO NO_APLICA DUDOSA',
    'negacion':'SI NO DUDOSA',
}
FIELDS={k:v.split() for k,v in FIELDS.items()}
NAMES=list(FIELDS)


def require(ok,why):
    if not ok:
        raise ValueError(why)


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def digest(x):
    return sha(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')))


def validate(fields):
    require(set(fields)==set(FIELDS),'Campos semánticos incorrectos')
    for name,values in FIELDS.items():
        require(fields[name] in values,'Valor inválido en '+name)
    a,i,k,t,c,y,n=(fields[f] for f in FIELDS)
    if k=='COMPROMISO':
        require(t=='FUTURO' and y=='SI' and n=='NO' and c=='NINGUNA' and a!='GESTOR',
                'Un compromiso requiere aceptación futura sin condición')
    if k in ('PAGO_PREVIO','PAGO_NEGADO'):
        require(t=='PASADO' and y=='NO_APLICA' and n==('SI' if k=='PAGO_NEGADO' else 'NO'),
                'Inconsistencia en pago histórico')
    if k in ('RECHAZO','RETRACTACION','RECADO_RECHAZADO'):
        require(y=='NO' and c!='PREGUNTA','Rechazo sin respuesta negativa')
    if k=='RECADO_ACEPTADO':
        require(y=='SI' and a!='GESTOR' and c!='PREGUNTA','Falta aceptación del interlocutor')
    if k in ('RECADO_PROPUESTO','OFERTA','MEDIO') or c=='PREGUNTA':
        require(y in ('NO_APLICA','DUDOSA'),'Pregunta u oferta no acredita aceptación')
    if k=='TENTATIVA':
        require(y!='SI','Una tentativa no implica aceptación firme')
