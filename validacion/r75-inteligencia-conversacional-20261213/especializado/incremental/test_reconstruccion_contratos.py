"""Privacy/provenance/backup contracts. Invented files, no model training."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from unittest.mock import patch
from hechos import HERE,sha
from reconstruir_corpus import stage
from respaldo_privado import verify,backup


class ReconstructionContracts(unittest.TestCase):
    def test_source_cannot_be_written_into_git_checkout(self):
        with self.assertRaisesRegex(ValueError,'fuera del repositorio'):
            stage(Path('not-read.zip'),HERE/'unsafe-private-corpus')

    def test_provenance_is_not_human_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            archive=root/'fixture.zip'
            text='Texto ficticio de prueba del transporte.'
            source='a'*64
            record=dict(id='fictional',text=text,text_hash=sha(' '.join(text.lower().split())),
                source=source,row=1,training_allowed=False,
                history=[dict(source=source,row=1,text_hash=sha(' '.join(text.lower().split())))])
            with zipfile.ZipFile(archive,'w') as z:
                z.writestr('inventario.json',json.dumps([dict(sha256=source,rows=1,revision=None)]))
                z.writestr('corpus_no_verificado.jsonl',json.dumps(record)+'\n')
                z.writestr('confirmaciones_candidatas.jsonl','')
                z.writestr('consolidar.py','raise RuntimeError("NEVER EXECUTE ATTACHED CODE")')
            report=stage(archive,root/'private')
            self.assertEqual(report['raw_rows'],1)
            self.assertEqual(report['verified_human_targets'],0)
            self.assertFalse(report['independent_validation_claimed'])
            row=json.loads((root/'private/corpus/HISTORICAL_EXCLUDED.jsonl').read_text())
            self.assertEqual(row['historical_inspection'],'UNKNOWN')
            self.assertFalse(row['independent_of_previous_r75'])

    def test_backup_tamper_is_rejected_and_valid_restore_matches(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);data=b'fictional backup contract payload'
            spec=dict(files={'artifact.dat':dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())})
            for name,body in [('good',data),('bad',b'x'*len(data))]:
                with zipfile.ZipFile(root/(name+'.zip'),'w') as z:
                    z.writestr('artifact.dat',body)
                    z.writestr('MANIFEST_BACKUP.json',json.dumps(spec))
            verify(root/'good.zip',root/'restored')
            self.assertEqual((root/'restored/artifact.dat').read_bytes(),data)
            with self.assertRaisesRegex(ValueError,'alterado'):
                verify(root/'bad.zip')

    def test_restored_manifest_is_not_duplicated_in_new_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);root=base/'private';root.mkdir()
            (root/'artifact.dat').write_bytes(b'fictional backup payload')
            (root/'MANIFEST_BACKUP.json').write_text('{"previous_manifest": true}')
            (root/'SOURCE_COMMIT.txt').write_text('fictional-fixture')
            with patch('respaldo_privado.sync_code'):
                backup(root,base/'new.zip','contract')
            spec=verify(base/'new.zip')
            self.assertNotIn('MANIFEST_BACKUP.json',spec['files'])
            with zipfile.ZipFile(base/'new.zip') as z:
                self.assertEqual(z.namelist().count('MANIFEST_BACKUP.json'),1)


if __name__=='__main__':
    unittest.main()
