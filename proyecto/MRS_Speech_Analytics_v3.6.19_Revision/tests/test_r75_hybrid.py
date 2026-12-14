"""Contract checks for the experimental hybrid, independent of checkpoints."""
import unittest
from app.conversation_core.hybrid import resolve_events,split_source,Hybrid
from app.conversation_core.cache import RecordCache
from app.models.transcriptions import TranscriptionModel


def resolve(*labels):
    return resolve_events([dict(index=n,label=x,line=n) for n,x in enumerate(labels)])


class HybridChecks(unittest.TestCase):
    def test_previous_payment_is_not_promise(self):
        self.assertEqual(resolve('REPORTADO','ACEPTA')['label'],'REPORTADO')

    def test_contradiction(self):
        for pair in [('NEGACION','REPORTADO'),('REPORTADO','NEGACION')]:
            self.assertEqual(resolve(*pair)['label'],'INCIERTO')
            self.assertIn('PAYMENT',resolve(*pair)['conflicts'])

    def test_no_automatic_convenio(self):
        self.assertEqual(resolve('OFERTA','ACEPTA')['label'],'INCIERTO')
        self.assertIsNone(resolve('FIRME')['active_plan'])
        self.assertEqual(resolve('FIRME','RECHAZO')['label'],'RECHAZO')
        self.assertEqual(resolve('RECHAZO','FIRME')['label'],'INCIERTO')

    def test_disclosure_not_penalty(self):
        result=resolve('FAMILIA','DIVULGA','FIRME')
        self.assertIn('PRIVACY',result['conflicts'])
        self.assertFalse(result['classification_authority'])
        self.assertEqual(result['label'],'INCIERTO')

    def test_transfer(self):
        self.assertNotIn('PRIVACY',resolve('FAMILIA','TRASPASO','DIVULGA')['conflicts'])

    def test_long_literal(self):
        t=TranscriptionModel('','','hola '*140+'final.')
        source,lines=split_source(t)
        self.assertEqual(''.join(t.text[s['lo']:s['hi']] for s in source.spans),t.text)
        self.assertEqual(set(lines),{0})

    def test_forged_cache(self):
        engine=Hybrid.__new__(Hybrid)
        engine.cache=RecordCache()
        engine.identity='test'
        engine.infer=lambda parts: [dict(index=100,label='FIRME',sim=.9,entail=.9,contradict=0)]*16
        with self.assertRaises(ValueError):
            engine.analyze(TranscriptionModel('','','Hola.'),mrs=False)
