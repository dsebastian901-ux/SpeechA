import json
from pathlib import Path
import tempfile
import unittest

from revisar import validated,fingerprint
from app.conversation_core.specialized import units,Specialist
from app.models.transcriptions import TranscriptionModel
from ejemplos import examples


class Guardas(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.text='¿Acepta la propuesta? No.'
        self.row=dict(key='abc',label='RECHAZO',role='HOLDER',sha256=fingerprint(self.text),
                      index=1,quote='No.',confirmed=True,flags=[-1]*8)
        record=dict(key='abc',text=self.text,split='train')
        (self.root/'train.jsonl').write_text(json.dumps(record))

    def read(self,**changes):
        path=self.root/'review.json'
        path.write_text(json.dumps(dict(version='MRS75-review-1',reviewer='demo',rows=[{**self.row,**changes}])))
        return validated(self.root,path)

    def test_verified(self):
        self.assertEqual(self.read()['abc'],('RECHAZO','HOLDER',[-1]*8,1))

    def test_not_train(self):
        with self.assertRaises(ValueError):
            self.read(key='test')

    def test_modified(self):
        for changes in [dict(index=-1),dict(sha256='wrong'),dict(quote='Sí.'),
                        dict(confirmed=False),dict(flags=[1]*9),dict(label='APROBADO')]:
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                self.read(**changes)

    def test_long(self):
        text='A'*331+' hoy.'
        self.assertEqual(''.join(text[x['lo']:x['hi']] for x in units(text)),text)

    def test_unbound(self):
        with self.assertRaises(ValueError):
            Specialist.__new__(Specialist).shadow(TranscriptionModel('','',self.text),{},
                                                  dict(evidence=dict(lo=0,hi=2),quote='Sí'))

    def test_unique(self):
        rows=list(examples())
        self.assertEqual(len({s['text'] for s in rows}),225)
        self.assertTrue(all(s['evidence'] in s['text'] and len(s['flags'])==8 for s in rows))


if __name__=='__main__':
    unittest.main()
