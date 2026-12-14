"""Admission tests with invented sources; no training or measured model accuracy."""
import tempfile
import unittest
from pathlib import Path
from aprendizaje_real import admit, prepare, train
from hechos import evidence, json, save, sha
from ampliar import label
from app.conversation_core.datasets import normalized


class Admission(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.text='¿Paga $450 mañana? Sí, pagaré lo acordado.'
        self.key=sha(normalized(self.text))
        save(self.root/'DEVELOPMENT.jsonl',[dict(key=self.key,text=self.text)])
        for name,phrase in [('VALIDATION','Una conversación reservada para validación.'),
                            ('RESERVED_TEST','Otra conversación reservada para prueba.')]:
            save(self.root/(name+'.jsonl'),[dict(key=sha(normalized(phrase)),text=phrase)])
        self.item=dict(key=self.key,text_sha256=sha(self.text),evidence=evidence(self.text,1),
                       fields=label('Tp'),part='DEVELOPMENT',origin='BLIND_TEXT_HYPOTHESIS',
                       human_verified=False)

    def annotations(self,items):
        path=self.root/'lecturas.jsonl'
        save(path,items)
        return path

    def test_complete_context_and_separate_provenance(self):
        path=self.annotations([self.item])
        summary=prepare(self.root,path,self.root/'prepared')
        row=json.loads((self.root/'prepared/conversaciones_completas.jsonl').read_text())
        self.assertEqual(row['text'],self.text)
        self.assertEqual(row['annotations'][0]['evidence']['index'],1)
        self.assertEqual(summary['human_confirmations_added'],0)
        self.assertTrue(summary['full_context'])

    def test_human_or_model_labels_cannot_masquerade(self):
        for field,value in [('human_verified',True),('origin','MODEL_HYPOTHESIS'),
                            ('part','RESERVED_TEST'),('score',100)]:
            with self.subTest(field=field):
                path=self.root/(field+'.jsonl')
                save(path,[dict(self.item,**{field:value})])
                with self.assertRaises(ValueError):
                    admit(self.root,path)

    def test_citation_tamper_and_repetition(self):
        for n,items in enumerate([[self.item,self.item],
                [dict(self.item,evidence=dict(self.item['evidence'],quote='Acepto'))]]):
            path=self.root/(str(n)+'.jsonl')
            save(path,items)
            with self.assertRaises(ValueError):
                admit(self.root,path)

    def test_holdout_contamination_rejected(self):
        path=self.annotations([self.item])
        (self.root/'RESERVED_TEST.jsonl').write_text(json.dumps(dict(key=self.key,text=self.text))+'\n')
        with self.assertRaises(ValueError):
            admit(self.root,path)

    def test_no_small_training_or_output_side_effects(self):
        path=self.annotations([self.item])
        out=self.root/'candidate'
        with self.assertRaisesRegex(ValueError,'Ampliación insuficiente'):
            train(self.root,path,self.root,self.root,self.root,out)
        self.assertFalse(out.exists())


if __name__=='__main__':
    unittest.main()
