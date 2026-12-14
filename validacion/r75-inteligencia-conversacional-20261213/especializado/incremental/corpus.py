"""New counterfactual annotations. References select concepts, never points or verdicts."""
from hechos import *

# Three independent lexical realizations per action. Only the target turn is labelled.
BANK=[
(1,'TITULAR IDENTIFICAR IDENTIDAD PRESENTE NINGUNA NO_APLICA NO','¿Con quién tengo el gusto?',
 'Le habla la dueña de la cuenta.|Soy yo, está hablando con el titular.|Sí, soy la persona a cuyo nombre está la tarjeta.'),
(5,'FAMILIAR IDENTIFICAR IDENTIDAD PRESENTE NINGUNA NO_APLICA NO','¿Qué parentesco tiene con ella?',
 'Es hija mía.|Soy su sobrino.|Es mi esposa.'),
(11,'TERCERO IDENTIFICAR IDENTIDAD PRESENTE NINGUNA NO_APLICA NO','¿Es usted familiar?',
 'Soy su compañera de oficina.|Somos vecinos.|Me puso como referencia, somos amigos.'),
(81,'GESTOR IDENTIFICAR IDENTIDAD PRESENTE PREGUNTA NO_APLICA NO','Dígame.',
 '¿Hablo con la persona titular?|¿Se encuentra el dueño de la cuenta?|¿Me confirma su nombre completo?'),
(131,'TERCERO IDENTIFICAR DESCONOCIMIENTO PRESENTE NINGUNA NO_APLICA SI','¿Conoce a la persona que busco?',
 'No tengo idea de quién sea.|No conozco a nadie con ese nombre.|Esa persona me es totalmente desconocida, no sé quién es.'),
(55,'TERCERO LOCALIZAR AUSENCIA PRESENTE NINGUNA NO_APLICA SI','¿Puedo hablar con él?',
 'Lo conozco pero ya no vive aquí.|Salió a trabajar y no ha regresado.|Ya no labora en esta oficina.'),
(24,'GESTOR NEGOCIAR OFERTA FUTURO PREGUNTA NO_APLICA NO','Soy el titular.',
 '¿Puede abonar setecientos el jueves?|¿Aceptaría dos pagos de novecientos empezando mañana?|¿Contamos con su depósito de quinientos para hoy?'),
(64,'TITULAR NEGOCIAR COMPROMISO FUTURO NINGUNA SI NO','¿Cómo se regularizará?',
 'El martes deposito los ochocientos pesos.|Puede contar con los dos mil el viernes.|Hoy mismo cubro los novecientos acordados.'),
(66,'TITULAR NEGOCIAR TENTATIVA FUTURO CONDICIONAL DUDOSA NO','¿Cómo se regularizará?',
 'Si me cae la nómina abono el martes.|Depende de que me presten el dinero para mañana.|Quizá lo cubra el viernes si logro reunirlo.'),
(28,'TITULAR NEGOCIAR TENTATIVA FUTURO INCIERTA DUDOSA SI','¿Qué día puede pagar?',
 'No tengo clara la fecha todavía.|No puedo asegurarle nada por ahora.|No sé cuándo tendré para depositar.'),
(26,'TITULAR NEGOCIAR RECHAZO FUTURO NINGUNA NO SI','¿Pagará los setecientos el viernes?',
 'No pienso pagar eso.|No acepto esas condiciones.|De ninguna manera voy a cubrir ese cobro.'),
(25,'TITULAR NEGOCIAR RETRACTACION PRESENTE NINGUNA NO SI','Acepté antes por teléfono.',
 'Lo retiro, ya no cuenten con el depósito.|No voy a cumplir lo que acabo de aceptar.|Mejor no, cancelo mi compromiso.'),
(72,'TITULAR INFORMAR PAGO_PREVIO PASADO NINGUNA NO_APLICA NO','¿Cuándo realiza el pago?',
 'Ayer entró el depósito por la tarde.|Ya aboné quinientos en caja.|Esta mañana hice la transferencia.'),
(38,'FAMILIAR INFORMAR PAGO_PREVIO PASADO NINGUNA NO_APLICA NO','Soy su hermano.',
 'Yo le cubrí esa cuota la semana pasada.|Fui a liquidar por ella ayer.|Le pagué su mensualidad hace unas horas.'),
(34,'TITULAR INFORMAR PAGO_NEGADO PASADO NINGUNA NO_APLICA SI','¿Ya realizó el pago?',
 'Aún no he pagado.|No hice el depósito, se lo aclaro.|Todavía no se efectuó la transferencia.'),
(36,'GESTOR INFORMAR COMPROBANTE FUTURO PREGUNTA NO_APLICA NO','Ya hice el pago.',
 '¿Podría enviarme el recibo?|¿Me comparte la ficha por mensaje?|¿Tiene forma de hacernos llegar el comprobante?'),
(72,'TITULAR INFORMAR COMPROBANTE FUTURO NINGUNA SI NO','¿Nos comparte el recibo?',
 'Le mando la foto al rato.|Claro, hoy envío el comprobante.|Enseguida le paso la ficha.'),
(36,'TITULAR INFORMAR COMPROBANTE PRESENTE NINGUNA NO SI','¿Nos comparte el recibo?',
 'No mandaré ninguna foto.|Prefiero no compartir la ficha.|No quiero enviar ese recibo.'),
(69,'TITULAR ACLARAR MEDIO FUTURO PREGUNTA NO_APLICA NO','Entonces quedamos en esa cantidad.',
 '¿En qué tienda puedo hacerlo?|¿Se puede pagar por aplicación?|¿A qué cuenta transfiero?'),
(10,'GESTOR CONTACTAR RECADO_PROPUESTO PRESENTE PREGUNTA NO_APLICA NO','Él salió.',
 '¿Le podría dejar un aviso?|¿Me ayuda a pedirle que se comunique?|¿Puede pasarle el teléfono del despacho?'),
(9,'FAMILIAR CONTACTAR RECADO_ACEPTADO FUTURO NINGUNA SI NO','Es mi hermana.',
 'Claro, le digo que marque.|Con gusto le entregaré el mensaje.|Anoto el teléfono y se lo doy cuando llegue.'),
(12,'TERCERO CONTACTAR RECADO_ACEPTADO FUTURO NINGUNA SI NO','Soy un compañero de trabajo.',
 'De acuerdo, le paso el número.|Le dejo la nota en su escritorio.|Sí, yo le aviso que llamó.'),
(14,'TERCERO CONTACTAR RECADO_RECHAZADO PRESENTE NINGUNA NO SI','¿Me toma un mensaje?',
 'No recibo recados.|Yo no voy a pasarle nada.|No quiero avisarle, llámenle a él.'),
(61,'GESTOR INFORMAR AVISO_GENERAL PRESENTE NINGUNA NO_APLICA NO','¿Qué asunto tiene con mi hermano?',
 'Tiene un saldo pendiente.|Le hablamos por un atraso.|Es un asunto personal, hay saldo vencido.'),
(133,'GESTOR INFORMAR IMPORTE PRESENTE NINGUNA NO_APLICA NO','¿Qué asunto tiene con mi hermano?',
 'Su saldo es de seis mil pesos.|Debe mil ochocientos.|La cuenta presenta dos mil de adeudo.'),
(40,'TERCERO INFORMAR IMPORTE PRESENTE NINGUNA NO_APLICA NO','¿Sabe dónde localizarlo?',
 'Él me dijo que debía cuatro mil.|Mi vecino debe como quinientos pesos.|Sé que tiene un adeudo de mil.'),
(91,'GESTOR INFORMAR MORA_DETALLADA PRESENTE NINGUNA NO_APLICA NO','¿Qué asunto tiene con mi hermano?',
 'Ya lleva cinco meses vencidos.|Tiene tres mensualidades sin pagar.|Hay cuatro cuotas atrasadas.'),
(86,'TITULAR IDENTIFICAR CONSENTIMIENTO PRESENTE NINGUNA SI NO','¿Quiere que continúe con alguien más?',
 'Autorizo que lo trate con mi esposa.|Puede hablar de mi cuenta con mi padre.|Le doy permiso para negociar con mi hermana.'),
(95,'GESTOR CONTACTAR TRANSFERENCIA FUTURO NINGUNA NO_APLICA NO','Está bien.',
 'Le comunico con validación.|Lo voy a transferir con mi supervisora.|Le paso a otra área.'),
(148,'TITULAR ACLARAR QUEJA PASADO NINGUNA NO_APLICA NO','¿En qué puedo asistirle?',
 'Quiero denunciar el trato que recibí ayer.|El asesor que llamó antes me insultó.|La llamada anterior fue muy grosera.'),
(75,'TERCERO ACLARAR ARCO PRESENTE NINGUNA NO_APLICA NO','¿Qué solicita?',
 'Eliminen mi número de su base.|Quiero ejercer mis derechos ARCO.|Deseo que den de baja esta línea.'),
(143,'GESTOR NEGOCIAR PRESION FUTURO CONDICIONAL NO_APLICA SI','¿Qué pasará después?',
 'Si no paga buscaré a su jefe.|Si no deposita, le cobrarán en su casa.|Si no cumple iré a su empleo a exigirle el pago.'),
(21,'DESCONOCIDO OTRO OTRO INCIERTO INCIERTA DUDOSA NO','¿Me escucha?',
 'Ajá.|Bueno.|Sí.'),
(15,'DESCONOCIDO OTRO OTRO PRESENTE NINGUNA NO_APLICA NO','Hasta luego.',
 'Que tenga buen día.|Gracias por atender.|Buenas tardes.'),
]
# Same answer with a different antecedent. This teaches context dependence.
for ref,ctx,fields in [
 (112,'¿Acepta pagar quinientos el martes?','TITULAR NEGOCIAR COMPROMISO FUTURO NINGUNA SI NO'),
 (72,'¿Me manda la foto del ticket?','TITULAR INFORMAR COMPROBANTE FUTURO NINGUNA SI NO'),
 (12,'¿Me puede hacer favor de darle el mensaje?','TERCERO CONTACTAR RECADO_ACEPTADO FUTURO NINGUNA SI NO'),
 (81,'¿Me escucha bien?','DESCONOCIDO OTRO OTRO PRESENTE NINGUNA NO_APLICA NO')]:
    BANK.append((ref,fields,ctx,'De acuerdo.|Sí, claro.|Por supuesto.'))


def generate():
    seen=set()
    for k,(ref,values,context,examples) in enumerate(BANK):
        fields=dict(zip(NAMES,values.split(),strict=True))
        for n,phrase in enumerate(examples.split('|')):
            text=context+' '+phrase
            idx=len(units(text))-1
            item=dict(origin='SYNTHETIC_CONTRAST',criterion=ref,text=text,text_sha256=sha(text),
                      evidence=evidence(text,idx),fields=fields)
            checked(item,text)
            require(phrase==item['evidence']['quote'] and text not in seen,'Duplicate or mismatched seed')
            seen.add(text)
            yield item


if __name__=='__main__':
    for item in generate():
        print(json.dumps(item,ensure_ascii=False))
