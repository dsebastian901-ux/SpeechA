"""Authored contrasts. Each final response belongs to a distinct complete dialogue."""
from hechos import HERE, NAMES, evidence, units, sha, checked, rows

PLAN = ('Habla su hermano. Le paso a la titular. Soy la titular de la cuenta. '
        '¿Puede abonar mil pesos? Por ahora esa cantidad me resulta imposible. '
        '¿Le servirían dos parcialidades? Tal vez, depende de mi nómina. '
        '¿Qué día recibe su salario? Habitualmente el jueves. '
        'Le propongo seiscientos el viernes y cuatrocientos el lunes. ')
NOTE = ('Busco a la señora del contrato. Soy el vecino. No le tomo mensajes. '
        'Espere, llegó su hermana. Habla su hermana. ¿Qué necesita? '
        'Que llame a MRS, le dicto el teléfono. ')
PAID = ('Soy la titular. Me ofrecen liquidar el saldo. ¿Ya realizó algún abono? '
        'Ayer pasé al banco y entregué la ficha en caja. ¿Qué ocurrió con el depósito? ')
CHANGE = ('Soy la titular. ¿Acepta depositar setecientos el jueves? Sí, acepto esa cantidad para el jueves. '
          '¿Prefiere transferencia o ventanilla? Por ventanilla. Le repito las opciones. ')
PRIV = ('Soy su compañero de trabajo. Él no se encuentra. Me comentó que debe novecientos. '
        '¿Puede decirme el motivo de la llamada? ')
BANK = [
(112, PLAN, 'TITULAR NEGOCIAR COMPROMISO FUTURO NINGUNA SI NO',
 'Ya tengo el dinero, confirmo ambos abonos en esas fechas.|Queda firme todo el plan, deposito los dos pagos como acordamos.'),
(119, PLAN, 'TITULAR NEGOCIAR TENTATIVA FUTURO CONDICIONAL DUDOSA NO',
 'Los dos abonos dependen de que me llegue el sueldo.|Haría ambos pagos únicamente si me depositan el jueves.'),
(63, PLAN, 'TITULAR NEGOCIAR COMPROMISO FUTURO NINGUNA SI NO',
 'Solo confirmo los seiscientos del viernes.|El viernes abono seiscientos, lo demás sigue en el aire.'),
(32, PLAN, 'TITULAR NEGOCIAR TENTATIVA FUTURO INCIERTA DUDOSA NO',
 'Mejor márqueme mañana para ver si puedo.|La fecha sigue por verse, vuelva a llamar después.'),
(25, CHANGE, 'TITULAR NEGOCIAR RETRACTACION PRESENTE NINGUNA NO SI',
 'Ya no sostengo lo que acordamos, déjeme pensarlo.|No, retiro mi aceptación del jueves.'),
(26, CHANGE, 'TITULAR NEGOCIAR RECHAZO FUTURO NINGUNA NO SI',
 'He cambiado de opinión, no pagaré la cuenta.|No voy a pagarles ni ahora ni después.'),
(123, CHANGE, 'TITULAR ACLARAR MEDIO FUTURO PREGUNTA NO_APLICA NO',
 '¿En Santander puedo hacer una transferencia en lugar de ir a caja?|¿También reciben el abono por transferencia a Santander?'),
(67, CHANGE+'Perdón, son ochocientos en vez de setecientos. ¿Confirma el cambio? ',
 'TITULAR NEGOCIAR COMPROMISO FUTURO NINGUNA SI NO',
 'Sí, el jueves pagaré los ochocientos corregidos.|Queda el nuevo monto de ochocientos para el jueves, lo acepto.'),
(97, NOTE, 'FAMILIAR CONTACTAR RECADO_ACEPTADO FUTURO NINGUNA SI NO',
 'Yo sí le paso el recado a mi hermana.|Con gusto le diré que les llame.'),
(7, NOTE, 'FAMILIAR CONTACTAR RECADO_ACEPTADO FUTURO NINGUNA SI SI',
 'No tengo lápiz pero le daré el aviso.|No puedo apuntarlo, de todos modos le aviso.'),
(98, NOTE+'De acuerdo, le doy el número. Muchas gracias por el apoyo. ',
 'FAMILIAR CONTACTAR RECADO_RECHAZADO PRESENTE NINGUNA NO SI',
 'Mejor no le diré nada, retiro lo dicho.|Pensándolo bien no le daré el aviso.'),
(127, PAID, 'TITULAR INFORMAR PAGO_PREVIO PASADO NINGUNA NO_APLICA NO',
 'El banco aceptó mi depósito y sigue pendiente la aplicación.|Sí hice el pago, aún está en proceso de aplicación.'),
(34, PAID, 'TITULAR INFORMAR PAGO_NEGADO PASADO NINGUNA NO_APLICA SI',
 'No logré depositar, el cajero rechazó la operación.|El banco lo rechazó, no se hizo el pago.'),
(124, PAID+'El abono pasó y tengo la ficha. ¿Nos manda comprobante por correo? ',
 'TITULAR INFORMAR COMPROBANTE FUTURO NINGUNA SI NO',
 'Sí, les reenvío el recibo por correo electrónico.|Les haré llegar el comprobante por email esta tarde.'),
(133, PRIV, 'GESTOR INFORMAR IMPORTE PRESENTE NINGUNA NO_APLICA NO',
 'Así es, son novecientos pesos.|Confirmo que el saldo es de novecientos.'),
(61, PRIV, 'GESTOR INFORMAR AVISO_GENERAL PRESENTE NINGUNA NO_APLICA NO',
 'Solo le puedo comentar que es un asunto personal.|Es un tema privado que debemos tratar con él.'),
(3,'¿Se encuentra la titular? Soy su hijo. ¿Podría comunicarme con ella? ',
 'FAMILIAR CONTACTAR TRANSFERENCIA FUTURO NINGUNA NO_APLICA NO',
 'Enseguida le paso a mi mamá.|Espere un momento, le comunico con mi madre.'),
(82,'¿Hablo con Daniel Cruz? Así me llamo. ¿Es usted el titular de la tarjeta? ',
 'TERCERO IDENTIFICAR IDENTIDAD PRESENTE NINGUNA NO_APLICA SI',
 'No soy la persona que busca, somos homónimos.|Compartimos el nombre pero no soy ese cliente.'),
(134,'Soy la titular. Por ahora no puedo ofrecer una fecha. ¿Algo más? ',
 'TITULAR ACLARAR ARCO PRESENTE NINGUNA NO_APLICA NO',
 'Quiero ejercer mi derecho de acceso a los datos.|Solicito iniciar un trámite de derechos ARCO.'),
(136,'Soy la titular. ¿Por qué solicita hablar con supervisión? ',
 'TITULAR ACLARAR QUEJA PASADO NINGUNA NO_APLICA NO',
 'El asesor anterior reveló mi saldo a un vecino.|Ayer su compañero le dijo a mi jefe cuánto debía.'),
]
# Avoid conflating a negated application with a negated payment in a single target.
def generate():
    seen={x['text_sha256'] for x in rows(HERE/'semillas.jsonl')}
    for ref,prefix,label,variants in BANK:
        for reply in variants.split('|'):
            text=prefix+reply
            index=len(units(text))-1
            row=dict(origin='SYNTHETIC_DIALOGUE',criterion=ref,text=text,text_sha256=sha(text),
                     fields=dict(zip(NAMES,label.split(),strict=True)),evidence=evidence(text,index))
            checked(row,text)
            if row['evidence']['quote']!=reply or sha(text) in seen:
                raise ValueError(ref)
            seen.add(sha(text))
            yield row
