import json
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from hechos import HERE,FIELDS,rows,evidence,sha
from criterios import build
from dialogos import generate
from control import verify,select
from ciclo import candidate
from tools.review_semantic_facts import render


class Knowledge(unittest.TestCase):
    def test_catalog(self):
        catalog=list(build())
        self.assertEqual(catalog,json.loads((HERE/'criterios.json').read_text()))
        self.assertEqual([r['id'] for r in catalog],list(range(1,161)))
        self.assertEqual(sum(r['seeds']+r['dialogs'] for r in catalog),154)
        self.assertTrue(all(r['human']==0 for r in catalog))
        for i,version in [(65,'r66'),(76,'r65'),(75,'r72'),(119,'119')]:
            self.assertIn(version,catalog[i-1]['latest'])
        for record in catalog:
            for n in record['related']:
                self.assertIn(record['id'],catalog[n-1]['related'])

    def test_contract(self):
        self.assertEqual(json.loads((HERE/'campos.json').read_text()),FIELDS)
        self.assertEqual(list(generate()),list(rows(HERE/'dialogos.jsonl')))

    def test_admin_queue(self):
        fields=next(generate())['fields']
        item=dict(index=0,fields=fields)
        row=dict(key='a',theme='pagos',proposals=[item],spans=[dict(quote='</script><script>bad()')])
        with tempfile.TemporaryDirectory() as tmp:
            q=Path(tmp)/'queue.jsonl'
            file=Path(tmp)/'private.html'
            q.write_text(json.dumps(row))
            render(q,file)
            self.assertNotIn('</script><script>bad()',file.read_text())
            item['state']='CONFIRMADO'
            q.write_text(json.dumps(row))
            with self.assertRaises(ValueError):
                render(q,Path(tmp)/'other.html')


@unittest.skipUnless(os.getenv('MRS_V3'),'Local model path required')
class Continuous(unittest.TestCase):
    def test_continuous(self):
        base=Path(os.environ['MRS_TEST_ROOT'])
        text='¿Puede pagar? Soy titular y pagaré todo el lunes.'
        fields=next(generate())['fields']
        with tempfile.TemporaryDirectory() as tmp:
            private=Path(tmp)
            store=private/'modelos'
            for source in [base/'v2',Path(os.environ['MRS_V3'])]:
                shutil.copytree(source,store/source.name)
            select(base,store,'v2')
            select(base,store,'v3')
            select(base,store,'v2',True)
            select(base,store,'v3',True)
            fixture=private/'audit.json'
            row=dict(key='fiction',text_sha256=sha(text),fields=fields,state='CONFIRMADO',evidence=evidence(text,1))
            fixture.write_text(json.dumps(dict(version='mrs-facts-1',reviewer='FIXTURE',rows=[row])))
            records={'fiction':text}
            with patch('actualizar.registry',return_value=records),patch('control.registry',return_value=records):
                report=candidate(base,private,fixture,'v4')
            self.assertEqual(report['suites']['auditorias']['n'],1)
            self.assertEqual(json.loads((store/'experimental.json').read_text())[-1]['version'],'v3')
            with patch('control.compare',return_value={'eligible':False}),self.assertRaises(ValueError):
                select(base,store,'v4')
            (store/'v3/estado.npz').write_bytes(b'corrupt')
            with self.assertRaises(ValueError):
                verify(store/'v3')
            select(base,store,'v2',True)
