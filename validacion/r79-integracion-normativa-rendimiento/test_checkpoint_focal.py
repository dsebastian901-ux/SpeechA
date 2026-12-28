import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from validar_focal_r79 import resolve_focal_checkpoint

class FocalCheckpoint(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.items=[{'file_name':f'audio_{n:02}.wav','status':'completado','result':{'texto':'texto sintético','segmentos':[{'inicio':0,'fin':1,'texto':'texto sintético'}]}} for n in range(23)]

    def write(self,name,doc):
        p=self.root/name
        p.write_text(json.dumps(doc),encoding='utf-8')
        return p

    def test_direct_and_pointer(self):
        p=self.write('checkpoint.json',{'items':self.items})
        self.assertEqual(resolve_focal_checkpoint(p),p.resolve())
        before=p.read_bytes()
        result=self.write('resultado.json',{'checkpoint':'checkpoint.json'})
        self.assertEqual(resolve_focal_checkpoint(result),p.resolve())
        self.assertEqual(before,p.read_bytes())

    def test_missing_empty_wrong_count(self):
        for doc in ({'items':[]},{'items':self.items[:22]},{'checkpoint':'ausente.json'},{'total':23}):
            with self.subTest(doc=list(doc)),self.assertRaises(ValueError):
                resolve_focal_checkpoint(self.write('bad.json',doc))

    def test_duplicate_and_empty(self):
        self.items[1]['file_name']=self.items[0]['file_name']
        with self.assertRaises(ValueError):
            resolve_focal_checkpoint(self.write('bad.json',{'items':self.items}))
        self.items[1]['file_name']='otro.wav'
        self.items[1]['result']['texto']=''
        with self.assertRaises(ValueError):
            resolve_focal_checkpoint(self.write('bad.json',{'items':self.items}))

    def test_recovery_hash(self):
        def digest(item):
            return hashlib.sha256((json.dumps(item,ensure_ascii=False,separators=(',',':'))+'\n').encode()).hexdigest()
        doc={'items':self.items,'recovery_provenance':{'kind':'RECONSTRUCTED_FROM_R78_PER_AUDIO_DETAIL','recovered_count':23,'asr_reexecuted':False,'members':[{'item_sha256':digest(i)} for i in self.items]}}
        p=self.write('recuperado.json',doc)
        self.assertEqual(resolve_focal_checkpoint(p),p.resolve())
        self.items[0]['result']['texto']='alterado'
        with self.assertRaises(ValueError):
            resolve_focal_checkpoint(self.write('recuperado.json',doc))

if __name__=='__main__':
    unittest.main()
