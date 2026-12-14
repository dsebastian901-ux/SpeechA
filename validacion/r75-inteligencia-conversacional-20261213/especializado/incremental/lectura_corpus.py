"""Anotaciones textuales privadas. Sin acceso a Excel ni a predicciones."""
from hechos import *
from app.conversation_core.datasets import normalized

# actor, intención, acción, tiempo, condición, aceptación, negación
TYPES={
'O':'GESTOR NEGOCIAR OFERTA FUTURO PREGUNTA NO_APLICA NO',
'X':'TITULAR INFORMAR PAGO_NEGADO PASADO NINGUNA NO_APLICA SI',
'Q':'GESTOR ACLARAR OTRO PASADO PREGUNTA NO_APLICA NO',
'K':'GESTOR CONTACTAR COMPROBANTE PRESENTE NINGUNA NO_APLICA NO',
'V':'GESTOR CONTACTAR OTRO PRESENTE PREGUNTA NO_APLICA NO',
'Z':'DESCONOCIDO OTRO OTRO PRESENTE INCIERTA DUDOSA DUDOSA',
'L':'GESTOR INFORMAR MORA_DETALLADA PRESENTE NINGUNA NO_APLICA NO',
'B':'TERCERO LOCALIZAR AUSENCIA PRESENTE NINGUNA NO_APLICA SI',
'D':'TERCERO IDENTIFICAR DESCONOCIMIENTO PRESENTE NINGUNA NO_APLICA SI',
'P':'TITULAR INFORMAR PAGO_PREVIO PASADO NINGUNA NO_APLICA NO',
'N':'TITULAR NEGOCIAR RECHAZO FUTURO NINGUNA NO SI',
'C':'TITULAR NEGOCIAR COMPROMISO FUTURO NINGUNA SI NO',
'T':'TITULAR NEGOCIAR TENTATIVA FUTURO CONDICIONAL DUDOSA DUDOSA',
'R':'TERCERO CONTACTAR RECADO_ACEPTADO FUTURO NINGUNA SI NO',
'A':'FAMILIAR CONTACTAR RECADO_ACEPTADO FUTURO NINGUNA SI NO',
'F':'FAMILIAR IDENTIFICAR IDENTIDAD PRESENTE NINGUNA NO_APLICA NO',
'I':'TITULAR IDENTIFICAR IDENTIDAD PRESENTE NINGUNA NO_APLICA NO',
'G':'GESTOR IDENTIFICAR IDENTIDAD PRESENTE NINGUNA NO_APLICA NO',
'M':'GESTOR CONTACTAR RECADO_PROPUESTO PRESENTE PREGUNTA NO_APLICA NO',
}


def load(folder,part):
    result=list(rows(folder/(part+'.jsonl')))
    for r in result:
        require(sha(normalized(r['text']))==r['key'],'Huella inválida')
    return result


def bind(folder,part,spec,out):
    data=load(folder,part)
    records=[]
    for line in spec.read_text().splitlines():
        tag,*pairs=line.split()
        for pair in pairs:
            n,i=map(int,pair.split('.'))
            r=data[n]
            text=r['text']
            fields=dict(zip(FIELDS,TYPES[tag].split(),strict=True))
            item=dict(key=r['key'],text_sha256=sha(text),fields=fields,evidence=evidence(text,i),
                      origin='BLIND_TEXT_HYPOTHESIS',part=part,human_verified=False)
            checked(item,text)
            records.append(item)
    require(len({(r['key'],r['evidence']['index']) for r in records})==len(records),'Duplicado')
    save(out,records)


if __name__=='__main__':
    bind(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]),Path(sys.argv[4]))
