"""Invented dialogues under explicit operational distinctions. No real names or calls."""
from itertools import product

# flags: negation, contradiction/change, protected disclosure, offer, acceptance,
# rejection, past payment, firm management closure. Defined only for these examples.
def examples():
    opening=['Buenas tardes.','Hola, le atiendo del despacho de cobranza.','Gracias por contestar.']
    end=['Gracias por su tiempo.','Hasta luego.','Nos despedimos.']
    holder=['Soy la titular de esa cuenta.','Sí, es mi tarjeta, dígame.','Habla el dueño de la cuenta.']
    family=['Soy su hermana, él no está.','Es mi hija, salió a trabajar.','Habla su papá, no está en casa.']
    other=['Soy una compañera del trabajo.','Me dejó de referencia, soy su vecino.','Somos amigos, ahora no se encuentra.']
    agent=['Le propongo liquidar con 750 pesos mañana.','¿Podrá depositar 940 pesos este viernes?',
           'Le ofrezco cubrir 620 pesos hoy.']
    yes=['Sí, acepto esa cantidad en esa fecha.','De acuerdo, haré ese pago como me indica.',
         'Cuente con el depósito que me pide para ese día.']
    no=['No puedo pagar lo que me pide.','No acepto esa propuesta.','No voy a dar ese dinero.']
    maybe=['A ver si junto algo, no se lo aseguro.','Voy a intentarlo, todavía no sé cuándo.',
           'En cuanto tenga dinero le aviso, no sé qué día.']
    past=['Ya deposité ayer y mandé el comprobante.','Eso lo liquidé la semana pasada.',
          'El abono ya lo hice en la tienda.']
    ask=['¿Le puedo dejar un recado?','¿Puede avisarle que se comunique al despacho?',
         '¿Me ayuda a transmitir un mensaje cuando regrese?']
    take=['Claro, anoto el número y le digo.','Sí, yo le aviso cuando llegue.','Con gusto le doy el mensaje.']
    refuse=['No pienso darle ningún mensaje.','No voy a tomar recados.','No puedo avisarle, no lo haré.']
    unknown=['No conozco a esa persona.','Se equivocó de número, no sé quién es.',
             'Jamás he oído ese nombre, aquí no lo conocemos.']
    leak=['Tiene una deuda de 4300 pesos.','Su tarjeta lleva seis meses de atraso.',
          'Debe al banco mil doscientos pesos.']
    generic=['Hay un saldo pendiente.','Es sobre un saldo vencido.','Es un asunto personal.']
    for i,j in product(range(3),repeat=2):
        k=(i+j)%3
        def row(label,role,flags,turns,at=-1):
            seq=[opening[i],*turns,end[j]]
            return dict(origin='policy_synthetic',text=' '.join(seq),label=label,role=role,
                        flags=[int(v) for v in flags],evidence=turns[at])
        core=[holder[i],agent[j]]
        yield row('FIRME','HOLDER','00011001',core+[yes[k]])
        yield row('RECHAZO','HOLDER','10010100',core+[no[k]])
        yield row('TENTATIVO','HOLDER','10010000',core+[maybe[k]])
        yield row('REPORTADO','HOLDER','00010010',core+[past[k]])
        yield row('FIRME','HOLDER','11011101',core+[no[k],agent[k],yes[i]])
        yield row('RECHAZO','HOLDER','11011100',core+[yes[i],no[k]])
        yield row('FIRME','HOLDER','00011011',[holder[i],past[k],agent[j],yes[i]])
        yield row('INCIERTO','HOLDER','11000010',[holder[i],past[j],'Me equivoqué, todavía no lo he pagado.'])
        yield row('INCIERTO','HOLDER','00010000',core)
        yield row('FIRME','HOLDER','00011001',core+[yes[k],'¿Puedo transferir desde otra aplicación?'],-2)
        yield row('INCIERTO','HOLDER','00010000',core+['¿Puedo transferir desde otra aplicación?'])
        yield row('DESCONOCE','UNKNOWN_THIRD','10000000',['¿Conoce a la persona que buscamos?',unknown[j],generic[i]],-2)
        yield row('DESCONOCE','UNKNOWN_THIRD','10100000',['¿Conoce a la persona que buscamos?',unknown[j],leak[i]],-2)
        for role,intro in [('FAMILY',family[i]),('REFERENCE',other[i])]:
            yield row('RECADO',role,'00001001',[intro,generic[j],ask[i],take[k]])
            yield row('RECADO',role,'00101001',[intro,leak[j],ask[i],take[k]])
            yield row('NORECADO',role,'10000100',[intro,ask[j],refuse[k]])
            yield row('INCIERTO',role,'00000000',[intro,ask[j]])
            yield row('INCIERTO',role,'00000000',[intro,'Gracias por recibir el recado.'])
            yield row('INCIERTO',role,'00000010',[intro,past[k]])
