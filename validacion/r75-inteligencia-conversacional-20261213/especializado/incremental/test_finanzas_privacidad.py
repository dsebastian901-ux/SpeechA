"""Fictional contract tests, never evidence of model generalization."""
import unittest
from test_memoria import build
from memoria_financiera import financial_memory, terms
from privacidad import disclosures


class FinancialLedger(unittest.TestCase):
    def read(self,seq):
        return financial_memory(build(seq))

    def test_schedule_over_turns(self):
        m=self.read([('Ti','Soy el titular.'),('Gf','Son dos parcialidades.'),
            ('Gf','Primer pago de $300 el lunes.'),('Gf','Segundo pago de $500 el viernes.'),
            ('Tp','Sí, acepto ambos pagos.')])
        p=m['plans'][m['active']]
        self.assertEqual(m['closing'],'ACEPTADO')
        self.assertEqual(set(p['installments']),{1,2})
        self.assertEqual(p['installments'][2]['dates'][0]['quote'],'viernes')
        self.assertFalse(m['classification_authority'])

    def test_date_only_not_consent(self):
        stream=build([('Gf','¿Pagaría $600?'),('To','El martes.')])
        stream[1]['date_answer_to']=0
        m=financial_memory(stream)
        self.assertNotEqual(m['closing'],'ACEPTADO')
        self.assertEqual(m['plans'][0]['payments'][0]['dates'][0]['quote'],'martes')

    def test_ordinal_boundaries_in_same_intervention(self):
        m=self.read([('Gf','Dos pagos: primer pago de $300 el lunes y segundo pago de $500 el viernes.'),
                     ('Tp','Acepto ambos pagos.')])
        self.assertEqual(m['closing'],'ACEPTADO')
        p=m['plans'][0]['installments']
        self.assertEqual([p[i]['dates'][0]['quote'] for i in (1,2)],['lunes','viernes'])

    def test_past_and_receipt_not_agreement(self):
        m=self.read([('Ta','Ya pagué $700 ayer.'),('Gs','Envíe su comprobante.'),
                     ('Ts','Sí, lo enviaré.')])
        self.assertEqual(m['closing'],'SIN_ACUERDO')
        self.assertEqual(len(m['previous_payments']),1)

    def test_accepted_amount_then_explicit_date(self):
        stream=build([('Gf','¿Abona $600?'),('Tp','Sí, acepto ese depósito.'),('To','El martes.')])
        stream[2]['date_answer_to']=0
        self.assertEqual(financial_memory(stream)['closing'],'ACEPTADO')

    def test_no_pairing_by_proximity(self):
        m=self.read([('Gf','Puede abonar $600 el lunes o el viernes.'),('Tp','Acepto.')])
        self.assertEqual(m['closing'],'INCOMPLETO')
        self.assertEqual(len(m['plans'][0]['payments'][0]['dates']),2)

    def test_stated_total_must_match_explicit_schedule(self):
        seq=[('Gf','Son dos pagos; importe total de $900.'),
             ('Gf','Primer pago de $300 el lunes.'),('Gf','Segundo pago de $500 el viernes.'),
             ('Tp','Acepto ambos pagos.')]
        self.assertEqual(self.read(seq)['closing'],'INCOMPLETO')

    def test_conditions_not_cleared_by_yes(self):
        m=self.read([('Gf','¿Deposita $700 el viernes?'),
                     ('Tk','Si me pagan la nómina.'),('Tp','Sí, acepto.')])
        self.assertNotEqual(m['closing'],'ACEPTADO')
        self.assertEqual(len(m['plans'][0]['conditions']),1)

    def test_counteroffer_keeps_initial_offer(self):
        m=self.read([('Gf','¿Paga $500 el lunes?'),('Tp','Mejor pago $400 el martes.')])
        self.assertEqual(len(m['plans']),2)
        p=m['plans'][1]
        self.assertEqual(p['previous'],0)
        self.assertEqual(p['counteroffers'],[1])
        self.assertEqual(p['payments'][0]['amount']['value'],400)

    def test_installment_modification_needs_acceptance(self):
        seq=[('Gf','Dos pagos.'),('Gf','Primer pago de $300 el lunes.'),
             ('Gf','Segundo pago de $500 el viernes.'),('Tp','Acepto ambos pagos.'),
             ('Gf','Cambio el segundo pago a $500 el sábado.')]
        m=self.read(seq)
        self.assertEqual(m['closing'],'PROPUESTO')
        p=m['plans'][0]
        self.assertEqual(p['installments'][1]['amount']['value'],300)
        self.assertEqual(p['installments'][2]['dates'][0]['quote'],'sábado')
        self.assertFalse(p['acceptance'])
        self.assertEqual(self.read(seq+[('Tp','Acepto el cambio.')])['closing'],'ACEPTADO')

    def test_transfer_does_not_carry_acceptance(self):
        self.assertEqual(self.read([('Gf','¿Paga $500 el lunes?'),
            ('Fx','Le paso al titular.'),('Tp','Acepto.')])['closing'],'SIN_ACUERDO')

    def test_later_unaccepted_offer_preserves_definitive_agreement(self):
        seq=[('Gf','¿Paga $500 el lunes?'),('Tp','Acepto el pago.'),
             ('Gf','Otra opción es $400 el martes.')]
        m=self.read(seq)
        self.assertEqual(m['definitive_agreement'],0)
        self.assertEqual(m['active'],1)
        self.assertIsNone(self.read(seq+[('Tv','Retiro mi compromiso.')])['definitive_agreement'])

    def test_total_initial_and_decimal_offsets(self):
        stream=build([('Gf','Importe total de $1,200.50; anticipo de $200 el lunes; primer pago de $1,000.50 el viernes.')])
        t=terms(stream[0])
        self.assertEqual(t['total'][0]['amount']['value'],1200.5)
        self.assertEqual(t['initial'][0]['amount']['value'],200)
        self.assertEqual(t['installments'][0]['amount']['value'],1000.5)
        for group in ('total','initial','installments'):
            for entry in t[group]:
                for s in [entry['amount']]+entry['dates']:
                    self.assertEqual(stream[0]['evidence']['quote'][s['start']:s['end']],s['quote'])


class PrivacyLedger(unittest.TestCase):
    def read(self,seq,role='DESCONOCIDO'):
        return disclosures(build(seq),role)

    def test_amount_and_debt_not_only_arrears(self):
        for code,text in [('GI','Su saldo es de dos mil pesos.'),
                          ('Go','Tiene tres mensualidades vencidas.'),
                          ('Go','Su tarjeta 1234 5678 9012 3456.')]:
            with self.subTest(text=text):
                r=self.read([('Fi','Soy su hermana.'),(code,text)])
                self.assertEqual(len(r['possible_disclosures']),1)
                flag=r['possible_disclosures'][0]
                self.assertEqual((flag['provider'],flag['recipient']),('GESTOR','FAMILIAR'))

    def test_family_provides_information(self):
        r=self.read([('Fi','Soy su hermana.'),('FI','Él debe dos mil pesos.')])
        self.assertFalse(r['possible_disclosures'])
        self.assertEqual(r['events'][0]['state'],'INFORMACION_DEL_TERCERO')

    def test_generic_notice_allowed(self):
        for phrase in ['Tiene saldo pendiente.','Hay saldo vencido.','Es el saldo de una tarjeta.']:
            self.assertFalse(self.read([('Fi','Soy su hermano.'),('Gg',phrase)])['events'])

    def test_change_of_recipient_overrides_call_role(self):
        r=self.read([('Ti','Soy el titular.'),('Go','Su saldo es de $400.'),
                     ('Tx','Le paso a mi hermana.'),('Fi','Soy su hermana.'),
                     ('Go','Su saldo es de $400.')],role='TITULAR')
        self.assertEqual([f['event'] for f in r['possible_disclosures']],[4])

    def test_uncertainty_remains_visible(self):
        stream=build([('Go','Su deuda es de mil pesos.')])
        stream[0]['disputed']=True
        r=disclosures(stream)
        self.assertEqual(r['possible_disclosures'][0]['state'],'ATRIBUCION_PENDIENTE')
        self.assertFalse(r['authority'] or r['events'][0]['confirmed'])


if __name__=='__main__':
    unittest.main()
