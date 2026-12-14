import unittest
from unittest.mock import patch
import tempfile
import os
from hechos import *
from corpus import generate
from actualizar import approved,fit
from altas import eligible
from priorizar import active
import numpy as np


class Contract(unittest.TestCase):
    def setUp(self):
        self.seed=next(iter(generate()))
        self.row=dict(key='fixture',state='CONFIRMADO',**{k:self.seed[k] for k in ('text_sha256','evidence','fields')})
        self.source={'fixture':self.seed['text']}

    def read(self,*events):
        return list(approved(dict(version='mrs-facts-1',reviewer='synthetic-test',
                                  rows=events),self.source))

    def test_seeds(self):
        data=list(generate())
        self.assertEqual(len(data),114)
        self.assertEqual(data,list(rows(HERE/'semillas.jsonl')))
        refs=json.loads((HERE/'fuentes.json').read_text())['criteria']
        self.assertTrue(all(str(d['criterion']) in refs for d in data))
        self.assertEqual(len(refs),160)

    def test_history_not_trainable(self):
        for k in ['quality','historical_auto','excel','score','penalty','approval']:
            with self.assertRaises(ValueError):
                self.read(dict(self.row,**{k:1}))

    def test_review_state(self):
        self.assertEqual(len(self.read(self.row)),1)
        self.assertFalse(self.read(dict(self.row,state='PENDIENTE_AUDIO'),dict(self.row,state='OMITIDO')))
        with self.assertRaises(ValueError):
            self.read(dict(self.row,state='MODEL_HYPOTHESIS'))

    def test_wrong_group_and_duplicate(self):
        with self.assertRaises(ValueError):
            self.read(dict(self.row,key='reserved'))
        with self.assertRaises(ValueError):
            self.read(self.row,self.row)

    def test_evidence(self):
        for bad in [dict(quote='Otra cita'),dict(index=-1),dict(end=0),dict(start=1)]:
            with self.assertRaises(ValueError):
                self.read(dict(self.row,evidence={**self.row['evidence'],**bad}))

    def test_no_commitment_by_question_or_condition(self):
        proposal=next(x for x in generate() if x['fields']['accion']=='COMPROMISO')['fields']
        for bad in [dict(actor='GESTOR'),dict(tiempo='PASADO'),dict(aceptacion='NO'),dict(negacion='SI'),
                    dict(condicion='CONDICIONAL'),dict(condicion='PREGUNTA')]:
            with self.assertRaises(ValueError):
                validate({**proposal,**bad})

    def test_future_overlap(self):
        self.assertFalse(eligible([dict(text='Pago en el banco hoy.')],
                                   [dict(text='PAGO EN EL BANCO HOY',call_id='Z')]))
        self.assertFalse(eligible([], [dict(text='Duplicado',call_id='A')]*2))

    def test_diversity(self):
        a=dict(key='a',theme='pago',score=3,reasons=['risk'],vector=np.array([1.,0.]),fields=dict(accion='A'))
        b=dict(a,key='b',score=2.99)
        c=dict(a,key='c',theme='rol',score=2,vector=np.array([0.,1.]))
        self.assertEqual([r['key'] for r in active([a,a,b,c],2)],['a','c'])


@unittest.skipUnless(os.getenv('MRS_TEST_ROOT'),'Set MRS_TEST_ROOT to the private test bundle')
class Roundtrip(unittest.TestCase):
    def test_add_repeat_correct(self):
        # Isolated fake reviewer on a made-up source. Never modifies distributed weights.
        root=Path(os.environ['MRS_TEST_ROOT'])
        text='¿Me puede atender? Estoy a cargo de responder por la cuenta.'
        fields=next(generate())['fields']
        row=dict(key='fiction',text_sha256=sha(text),evidence=evidence(text,1),state='CORREGIDO',fields=fields)
        with tempfile.TemporaryDirectory() as tmp,patch('actualizar.registry',return_value={'fiction':text}):
            t=Path(tmp)
            def run(parent,child):
                p=t/'fixture.json'
                p.write_text(json.dumps(dict(version='mrs-facts-1',reviewer='TEST_ONLY',rows=[row])))
                return fit(t/child,root,root/'secuencia.onnx',t/'vectors',parent,p,t)
            r=run(root/'v2','step1')
            self.assertEqual((r['added'],r['total']),(1,115))
            with self.assertRaisesRegex(ValueError,'Sin hechos nuevos'):
                run(t/'step1','duplicate')
            self.assertFalse((t/'duplicate').exists())
            row['fields']={**fields,'actor':'FAMILIAR'}
            r=run(t/'step1','step2')
            self.assertEqual((r['corrected'],r['total']),(1,115))
            with np.load(t/'step1/estado.npz') as x,np.load(t/'step2/estado.npz') as y:
                self.assertTrue(np.array_equal(x['gram'],y['gram']))
                self.assertFalse(np.array_equal(x['rhs'],y['rhs']))
