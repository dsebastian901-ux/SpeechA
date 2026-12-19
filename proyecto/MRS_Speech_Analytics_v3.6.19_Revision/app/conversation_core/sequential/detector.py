"""Unchanged local ONNX detector; never imports training code."""
from pathlib import Path
import hashlib,json
import numpy as np
from .contract import require,FIELDS,digest,validate
from app.conversation_core.specialized import Features,session
from app.services.specialist_execution import ObservedSession

class Detector:
    def __init__(self,models,version,cache=None):
        self.features=Features(models,Path(__file__).with_name('manifest.json'),cache)
        self.features.encoder.session=ObservedSession(self.features.encoder.session,'minilm')
        meta=json.loads((version/'version.json').read_text())
        path=version/'hechos.int8.onnx'
        require(meta['encoder']==self.features.version and meta['schema']==digest(FIELDS)
                and meta[path.name]==hashlib.sha256(path.read_bytes()).hexdigest(),'Modelo incompatible')
        self.runtime=ObservedSession(session(path),'specialist')
        self.model_id=meta[path.name]
        self.privacy=None
        reconstructed=None
        if 'reconstruction_sha256' in meta:
            spec=version/'reconstruction.json'
            require(hashlib.sha256(spec.read_bytes()).hexdigest()==meta['reconstruction_sha256'],
                    'Registro de reconstrucción alterado')
            reconstructed=json.loads(spec.read_text())
            require(reconstructed['schema']=='mrs-r75-reconstructed-backbone-1' and
                    reconstructed['original_weights_reproduced'] is False,'Origen de reconstrucción inválido')
        if (version/'privacy').is_dir():
            from types import SimpleNamespace
            prior=version/'privacy'/'hechos.int8.onnx'
            digest_prior=hashlib.sha256(prior.read_bytes()).hexdigest()
            expected=(reconstructed['privacy_sha256'] if reconstructed else
                      json.loads(Path(__file__).with_name('privacy_identity.json').read_text())['sha256'])
            require(digest_prior==expected,'Privacidad incompatible')
            self.privacy=SimpleNamespace(runtime=ObservedSession(session(prior),'privacy'),model_id=digest_prior)

    def infer(self,text):
        x,spans=self.features(text)
        logits=self.runtime.run(None,{'x':x})[0]
        require(len(logits)==len(spans) and np.isfinite(logits).all(),'Invalid scores')
        return x,decode(logits)


def decode(logits):
    result=[]
    for row in logits:
        fields={}
        gaps={}
        offset=0
        for k,values in FIELDS.items():
            part=row[offset:offset+len(values)]
            offset+=len(values)
            order=np.argsort(-part)
            fields[k]=values[order[0]]
            gaps[k]=float(part[order[0]]-part[order[1]])
        try:
            validate(fields)
            coherent=True
        except ValueError:
            coherent=False
        result.append((fields,gaps,coherent))
    return result
