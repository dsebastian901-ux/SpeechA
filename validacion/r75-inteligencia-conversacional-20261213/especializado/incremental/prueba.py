"""Separate lexical checks; no historical test groups, no model selection."""
from priorizar import *
# Hypotheses authored for new paraphrases. Each example is independent of customer data.
CASES=[
 ('¿Qué puede hacer por la cuenta?','El miércoles sin falta abonaré mil pesos.','COMPROMISO'),
 ('¿Le resulta viable la fecha?','Lo haría siempre y cuando mi patrón me adelante el sueldo.','TENTATIVA'),
 ('¿Está dispuesto a pagar el viernes?','Rechazo esa propuesta de pago.','RECHAZO'),
 ('Habíamos quedado en el día quince.','Ya no sostengo ese trato.','RETRACTACION'),
 ('¿Va a realizar un depósito?','Quedó pagado desde anoche.','PAGO_PREVIO'),
 ('¿Me confirma si ya pagó?','Sigue pendiente, no he hecho ningún abono.','PAGO_NEGADO'),
 ('¿Puede mandarnos su comprobante?','En un rato les hago llegar la imagen del recibo.','COMPROBANTE'),
 ('Entonces ya quedó el acuerdo.','¿Aceptan transferencias electrónicas?','MEDIO'),
 ('Salió por un momento.','¿Puedo encargarle un mensaje para él?','RECADO_PROPUESTO'),
 ('¿Podría darle mis datos de contacto?','Le paso el aviso en cuanto vuelva.','RECADO_ACEPTADO'),
 ('¿Nos apoya con un mensaje?','No me dejen recados para esa persona.','RECADO_RECHAZADO'),
 ('¿Me lo puede comunicar?','Cambió de domicilio, aquí ya no vive.','AUSENCIA'),
 ('¿Qué relación tiene con ella?','Jamás he conocido a esa señora.','DESCONOCIMIENTO'),
 ('¿Qué necesitan de mi familiar?','Es en relación con un saldo vencido.','AVISO_GENERAL'),
 ('¿Qué necesitan de mi familiar?','Tiene un adeudo por tres mil pesos.','IMPORTE'),
 ('¿Qué necesitan de mi familiar?','Ya son seis meses de retraso.','MORA_DETALLADA'),
 ('¿Acepta realizar ese pago mañana?','Claro que sí.','COMPROMISO'),
 ('¿Me enviará el ticket?','Claro que sí.','COMPROBANTE'),
 ('¿Se lo puede comunicar por favor?','Claro que sí.','RECADO_ACEPTADO'),
 ('¿Se oye bien la llamada?','Claro que sí.','OTRO')]
if __name__=='__main__':
    models,versions=map(Path,sys.argv[1:])
    seeds={s['text'] for s in rows(HERE/'semillas.jsonl')}
    texts=[q+' '+ans for q,ans,y in CASES]
    assert not seeds.intersection(texts)
    for version in ('v1','v2'):
        det=Detector(models,versions/version)
        fp=session(versions/version/'hechos.onnx')
        for i,(text,(_,_,y)) in enumerate(zip(texts,CASES)):
            x,pred=det.infer(text)
            original=decode(fp.run(None,{'x':x})[0])[-1][0]
            fields,_,ok=pred[-1]
            print(json.dumps(dict(version=version,case=i+1,expected=y,action=fields['accion'],
                                  coherent=ok,fp_action=original['accion'],same_fields=original==fields)))
