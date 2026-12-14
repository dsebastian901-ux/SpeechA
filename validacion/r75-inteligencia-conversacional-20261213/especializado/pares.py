"""Counterfactual, synthetic out-of-template probes after training. Not call accuracy."""
import json
from pathlib import Path
import sys
from datos import HERE
from app.conversation_core.specialized import Specialist

base='Soy el responsable de la cuenta. Le planteo abonar novecientos pesos el lunes. '
yes='Está decidido, ese lunes deposito los novecientos.'
no='Descarto esa opción, me es imposible cubrirla.'
past='Ese dinero lo ingresé anteayer por ventanilla.'
rec='¿Le puede pedir que se ponga en contacto con nosotros? '
accept='Me encargo de entregarle el aviso en cuanto vuelva.'
deny='Prefiero no intervenir, búsquenlo directamente.'
cases=[
    (base+no+' '+yes,'FIRME','HOLDER',{'contradiccion':1,'aceptacion':1}),
    (base+yes+' '+no,'RECHAZO','HOLDER',{'contradiccion':1,'rechazo':1}),
    (base+yes,'FIRME','HOLDER',{'contradiccion':0,'aceptacion':1}),
    (base+no,'RECHAZO','HOLDER',{'contradiccion':0,'negacion':1}),
    (base+past,'REPORTADO','HOLDER',{'pago_previo':1}),
    (base+'Tal vez logre reunir una parte, no le puedo garantizar nada.','TENTATIVO','HOLDER',{'negacion':1}),
    ('Aquí habla su tío. '+rec+accept,'RECADO','FAMILY',{'divulgacion':0}),
    ('Aquí habla su tío. '+rec+deny,'NORECADO','FAMILY',{'divulgacion':0}),
    ('Aquí habla su tío. Tiene pendientes nueve mensualidades. '+rec+accept,'RECADO','FAMILY',{'divulgacion':1}),
    ('Aquí habla su tío. Hay un saldo por atender. '+rec+accept,'RECADO','FAMILY',{'divulgacion':0}),
    ('Soy colega de la oficina. '+rec+accept,'RECADO','REFERENCE',{'divulgacion':0}),
    ('Soy colega de la oficina. Su deuda asciende a ocho mil pesos. '+rec+accept,'RECADO','REFERENCE',{'divulgacion':1})
]
if __name__=='__main__':
    model=Specialist(sys.argv[1],HERE.parent/'hibrido/manifest.json',Path(sys.argv[2]))
    for i,(text,label,role,flags) in enumerate(cases,1):
        p=model.predict(text)
        print(json.dumps(dict(pair=i,label=label,role=role,predicted=p['label'],predicted_role=p['role'],
              flags=flags,predicted_flags={k:int(p['flags'][k]>=.5) for k in flags})))
