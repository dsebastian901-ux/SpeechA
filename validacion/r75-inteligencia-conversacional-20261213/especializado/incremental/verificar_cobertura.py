"""Review map of the discriminating fact, never an approval target."""
from hechos import *
from ampliar import generate
import csv
from collections import Counter,defaultdict

# Review axes for positive and counterfactual examples in contrastes.txt.
AXES={
1:'Nombre propio frente a parentesco',2:'Terminación frente a titular identificado',3:'Transferencia frente a ausencia',
4:'Permiso alegado frente a mero parentesco',5:'Rectificación frente a desconocimiento',
6:'Locución de buzón frente a respuesta personal',7:'Aceptación sin anotar frente a rechazo',
8:'Recepción pese a dificultad frente a rechazo',9:'Recepción completa frente a datos incompletos',
10:'Instrucción de retorno frente a despedida',11:'Recepción laboral frente a negativa',
12:'Aceptación sin parentesco frente a negativa',13:'Reversión frente a persistencia del rechazo',
14:'Rechazo frente a aceptación',15:'Contenido firme frente a tentativa antes de corte',
16:'Aceptación previa al corte frente a duda',17:'Oferta concreta frente a sondeo',18:'Sondeo frente a oferta',
21:'Escucha frente a aceptación',22:'Mínimo genérico frente a cifra',23:'Total genérico frente a cifra',
24:'Pregunta de canal frente a confirmación',25:'Revocación frente a ratificación',26:'Negativa final frente a ratificación',
27:'Fecha aceptada frente a condición',28:'Dificultad temporal frente a negativa definitiva',
29:'Importe aislado frente a importe con fecha',30:'Abono parcial frente a rechazo',31:'Mínimo propuesto frente a pregunta abierta',
32:'Contacto futuro frente a pago futuro',33:'Diferencia pendiente frente a compromiso de cubrirla',
34:'Operación rechazada frente a aplicada',35:'Orientación tras pago frente a despedida',36:'Rechazo frente a envío de comprobante',
37:'Verificación de referencia frente a cierre',38:'Envío por familiar frente a rechazo',39:'Destinatario titular frente a familiar',
40:'Importe dicho por tercero frente a ubicación',41:'Desistimiento frente a trámite ARCO',
42:'Explicación iniciada frente a pérdida de contacto',43:'Gestión tras insulto frente a terminación',
44:'Insulto del gestor frente a despedida neutra',51:'Respuesta al nombre frente a familiar',
52:'Pregunta sobre responsabilidad frente a recado',53:'Compromiso familiar frente a rechazo',
54:'Reserva de nombre frente a identificación',55:'Cambio de domicilio frente a desconocimiento',
56:'Aceptación o rechazo laboral',57:'Motivo general frente a importe en buzón',
58:'Cierre sin retorno frente a mención del canal',59:'Aceptación del dato frente a solicitud de verificación',
60:'Aceptación con restricción frente a rechazo',61:'Asunto privado frente a importe',
62:'Cambio parcial frente a revocación',63:'Una fecha frente a dos',64:'Propuesta espontánea frente a posibilidad',
65:'Fecha posterior o anterior al límite declarado, ambas aceptadas',66:'Condición sin concretar frente a compromiso',
67:'Rectificación aceptada frente a rechazada',68:'Cierre frente a otra alternativa',69:'Orientación bancaria frente a OXXO',
70:'Corrección previa frente a despedida',71:'Verificación actual frente a cierre',
72:'Aceptación de enviar sin fecha frente a rechazo',73:'Instrucción tras rechazo frente a cierre',
74:'Confirmación genérica frente a reserva',75:'Procedimiento de desconocimiento frente a cierre',
76:'Queja previa frente a elogio',77:'Cita de insulto frente a omisión',
81:'Disponibilidad frente a identidad',82:'Homónimo frente a titular',83:'Orientación para aclarar frente a oferta',
84:'Pregunta de identidad frente a negociación',85:'Compromiso familiar sin nombre frente a identificado',
86:'Permiso frente a atención personal',87:'Alegación frente a disponibilidad documental',
88:'Confirmación de familiar frente a desacuerdo',90:'Sin aviso frente a mensaje',
91:'Importe en buzón frente a motivo privado',93:'Comprobación de línea frente a respuesta identificada',
94:'Identificación entrante frente a negociación',95:'Transferencia de área frente a continuidad',
97:'Aceptación del segundo interlocutor frente a rechazo',98:'Revocación frente a ratificación de recado',
99:'Petición al menor frente a búsqueda de adulto',100:'Aceptación anónima frente a negativa',
101:'Aceptación o rechazo en hospitalización',102:'Buzón laboral frente a secretaria',
103:'Solo WhatsApp frente a retorno hablado',104:'Aceptación restringida frente a rechazo',
105:'Plazo de 24 horas frente a imprecisión',106:'Quincena frente a día',107:'Martes sin número frente a día preciso',
108:'Día hábil frente a fecha precisa',109:'Aproximación frente a cifra',110:'Rango frente a monto fijo',
111:'Moneda extranjera frente a pesos',112:'Aceptación frente a escucha',
113:'Primera fecha frente a tres',114:'Primer pago identificado frente a pendiente',118:'Acuerdo nuevo frente a rechazo',
119:'Fecha e importe bajo condición frente a confirmación simple',120:'Resto pactado frente a pendiente',
121:'Dos sucursales frente a dos medios',122:'Banco mencionado frente a referencia indicada',
123:'Dos canales frente a dos sucursales',124:'Correo frente a rechazo',125:'Canal personal frente a institucional',
126:'Repetición frente a verificación',127:'Aplicación pendiente frente a falta de depósito',
128:'Efectivo al cobrador frente a caja bancaria',129:'Documentación pendiente frente a entrega declarada',
130:'Trámite aceptado frente a desistimiento',131:'Nuevo dueño desconocido frente a vecino',
132:'Identificación de empresa frente a revelación de importe',133:'Confirmación de saldo frente a reserva',
134:'ARCO titular frente a pregunta de canal',135:'Restricción de canal frente a libre contacto',
136:'Queja de divulgación frente a trato',137:'Visita informativa frente a amenaza',
138:'Mención jurídica frente a amenaza',141:'Queja actual frente a previa',142:'Terminación profesional frente a insulto',
143:'Presión laboral frente a respeto de canal',144:'Atribución bancaria frente a despacho',
146:'Cierre sin teléfono frente a ofrecimiento',148:'Atención anterior frente a actual'}
LIMITS={6,15,16,17,37,41,42,43,44,57,58,59,68,70,71,77,87,90,91,93,95,102,114,122,126,129,137,141,142,146}


def audit():
    groups=defaultdict(list)
    for r in generate():
        groups[r['criterion']].append(r)
    require(groups.keys()==AXES.keys(),'Eje sin referencia')
    output=[]
    for n,items in groups.items():
        a,b,c=items
        require(c['fields'] is None and a['text']!=b['text'],'Contraste incompleto')
        different=[k for k in NAMES if a['fields'][k]!=b['fields'][k]]
        output.append(dict(criterio=n,eje=AXES[n],vigencia=a['reference'],campos=' '.join(different),
                           alcance='campos distintos' if different else 'solo contexto o detalle literal',
                           requiere_contexto_adicional=n in LIMITS))
    return output


if __name__=='__main__':
    output=audit()
    with (HERE/'ejes.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(output[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(output)
    print(Counter(x['alcance'] for x in output))
