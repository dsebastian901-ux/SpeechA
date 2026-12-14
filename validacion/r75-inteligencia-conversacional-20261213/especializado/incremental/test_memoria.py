"""Exercise the ledger independently of recognition. Fictional events only."""
import unittest
from ampliar import label
from memoria import reconstruct
from hechos import *


def build(sequence):
    stream=[]
    text=''
    for code,phrase in sequence:
        start=len(text)
        text+=phrase+' '
        fields=label(code)
        validate(fields)
        stream.append(dict(index=len(stream),fields=fields,coherent=True,
            evidence=dict(quote=phrase,start=start,end=start+len(phrase))))
    return stream


OFFER=('Gf','¿Abonaría $321 el miércoles?')
YES=('Tp','De acuerdo, acepto ese depósito.')
GAP=[('Go','Permítame revisar el sistema.'),('To','Espero en la línea.')]*100


class Memory(unittest.TestCase):
    def check(self,seq,state):
        stream=build(seq)
        m=reconstruct(stream)
        self.assertEqual(state,m['closing'])
        self.assertFalse(m['training_allowed'] or m['classification_authority'])
        for e in m['events']:
            self.assertTrue(all(x<e['index'] for x in e['links']))
            for slot in e['dates']+e['amounts']:
                q=e['evidence']
                self.assertEqual(slot['quote'],q['quote'][slot['start']-q['start']:slot['end']-q['start']])
        return m

    def test_distance(self):
        m=self.check([OFFER]+GAP+[YES],'ACEPTADO')
        self.assertEqual(m['plans'][0]['history'],[0,201])
        self.assertEqual(m['plans'][0]['dates'][0]['quote'],'miércoles')

    def test_condition(self):
        m=self.check([OFFER,('Tk','Únicamente si me cae el anticipo.')]+GAP+[YES],'CONDICIONADO')
        self.assertEqual(m['plans'][0]['conditions'],[1])

    def test_cancellation(self):
        self.check([OFFER,YES]+GAP+[('Tv','No mantengo el convenio.')],'REVOCADO')

    def test_counter(self):
        m=self.check([OFFER]+GAP+[('Tp','Deposito $480 el domingo.')],'ACEPTADO')
        self.assertEqual([p['amounts'][0]['quote'] for p in m['plans']],['$321','$480'])
        self.assertEqual(m['plans'][1]['previous'],0)

    def test_no_mixing(self):
        self.check([OFFER]+GAP+[('Fx','Le paso a mi padre.'),YES],'SIN_ACUERDO')
        stream=build([('Ti','Soy el titular.'),OFFER,YES])
        m=reconstruct(stream,[('TITULAR','A'),('GESTOR','G'),('TITULAR','B')])
        self.assertEqual(m['closing'],'SIN_ACUERDO')

    def test_contradiction(self):
        m=self.check([('Ta','Ya pagué.')]+GAP+[('Tb','No pagué.')],'CONTRADICCION')
        self.assertEqual(m['contradictions'],[[0,201]])

    def test_receipt(self):
        self.check([('Ta','Ya liquidé $900 ayer.')]+GAP+[('Gs','Envíe la ficha.'),YES],'PAGO_PREVIO')

    def test_distributed_terms(self):
        self.check([('Gf','¿Le sirven $880?')]+GAP+[('To','El sábado.')]+GAP+[YES],'ACEPTADO')
        self.check([OFFER]+GAP+[('Tp','Mejor deposito $195.')],'INCOMPLETO')

    def test_reject(self):
        self.check([OFFER]+GAP+[('Tj','Me niego a depositar.')],'RECHAZADO')

    def test_coverage(self):
        from ampliar import generate,reinforcement
        data=list(generate())
        self.assertEqual(data,list(rows(HERE/'ampliacion.jsonl')))
        self.assertEqual(len([r for r in data if not r['fields']]),127)
        self.assertEqual(list(reinforcement()),list(rows(HERE/'refuerzo.jsonl')))

    def test_replay(self):
        from auditar_memoria import replay
        from types import SimpleNamespace
        text='¿Paga $500 hoy? Sí, acepto.'
        source=SimpleNamespace(model_id='test',infer=lambda t:(None,[(label('Gf'),{},True),(label('To'),{},True)]))
        row=dict(key='sample',state='CORREGIDO',evidence=evidence(text,1),text_sha256=sha(text),fields=label('Tp'))
        review=dict(reviewer='test',version='mrs-facts-1',rows=[row])
        out=replay(source,text,'sample',review)
        self.assertEqual(out['memory']['closing'],'ACEPTADO')
        self.assertFalse(out['training_allowed'])
        row['evidence']['quote']='Otra cosa'
        with self.assertRaises(ValueError):
            replay(source,text,'sample',review)
