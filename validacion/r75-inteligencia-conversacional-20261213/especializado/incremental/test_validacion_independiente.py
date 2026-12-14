"""Metrics and exclusion controls only; all sources here are fictional."""
import tempfile
import unittest
from pathlib import Path
from hechos import json,save,sha
from validacion_independiente import confusion,freeze,indexed,seal,compare,project,file_hash
from app.conversation_core.datasets import normalized


class IndependentEvaluation(unittest.TestCase):
    def test_abstention_is_not_precision(self):
        m=confusion([True,True,False],[False,False,False])
        self.assertEqual((m['fp'],m['fn'],m['sensitivity']),(0,2,0))
        self.assertIsNone(m['precision'])
        self.assertFalse(m['positive_evidence'])

    def test_unknown_is_not_negative(self):
        m=confusion([True,False,None,True],[True,True,False,None])
        self.assertEqual((m['tp'],m['fp'],m['unadjudicated'],m['unsupported']),(1,1,1,1))
        self.assertEqual(m['precision'],.5)

    def test_missing_history_cannot_create_holdout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with self.assertRaisesRegex(ValueError,'Falta historial'):
                freeze(root,root,root/'new')
            self.assertFalse((root/'new').exists())

    def test_references_are_sealed_before_predictions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            text='Conversación ficticia para probar el contrato.'
            key=sha(normalized(text))
            save(root/'inputs.jsonl',[dict(key=key,text=text)])
            (root/'freeze.json').write_text(json.dumps(dict(inputs=file_hash(root/'inputs.jsonl'),keys=[key],code={})))
            reference=root/'truth.jsonl'
            save(reference,[dict(key=key,categories={'convenios':True},origin='BLIND_TEXT_HYPOTHESIS',human_verified=False)])
            paths=[root/(n+'.jsonl') for n in ('r74','previous','candidate')]
            seal(root,reference,*paths)
            for path in paths:
                save(path,[dict(key=key,categories={'convenios':False})])
            report=compare(root,reference,*paths)
            self.assertFalse(report['improvement_demonstrated'])
            self.assertEqual(report['candidato']['convenios_omitidos'],1)
            reference.write_text(reference.read_text().replace('true','false'))
            with self.assertRaisesRegex(ValueError,'Referencias modificadas'):
                compare(root,reference,*paths)

    def test_duplicate_predictions_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'p.jsonl'
            save(path,[dict(key='k',categories={})]*2)
            with self.assertRaises(ValueError):
                indexed(path,['k'])

    def test_project_preserves_unsupported_categories(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            text='Entrada ficticia para comprobar transporte.'
            key=sha(normalized(text))
            save(root/'inputs.jsonl',[dict(key=key,text=text)])
            (root/'freeze.json').write_text(json.dumps(dict(inputs=file_hash(root/'inputs.jsonl'),keys=[key])))
            paths=[root/(n+'.jsonl') for n in ('r74','previous','candidate')]
            reference=root/'truth.jsonl'
            save(reference,[dict(key=key,categories={},origin='BLIND_TEXT_HYPOTHESIS',human_verified=False)])
            seal(root,reference,*paths)
            source=root/'traces'
            source.mkdir()
            (source/'resumen.json').write_text(json.dumps(dict(peak_mib=12)))
            save(source/'trazas.jsonl',[dict(source=sha(text),seconds=.2,output=dict(result=dict(
                intent='INCIERTO',firm=False,quality='REVISAR')))])
            project(root,source,paths[0])
            row=json.loads(paths[0].read_text())
            self.assertIsNone(row['categories']['reestructuras'])
            self.assertIsNone(row['categories']['divulgacion'])
            self.assertFalse(row['categories']['convenios'])
            self.assertTrue(row['categories']['requiere_revision'])


if __name__=='__main__':
    unittest.main()
