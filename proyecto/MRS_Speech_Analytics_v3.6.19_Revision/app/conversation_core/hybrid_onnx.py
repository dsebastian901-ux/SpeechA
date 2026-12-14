"""Local CPU encoder and entailment scorer. No remote model resolution."""
import hashlib
import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from .contract import digest


class Scorer:
    def __init__(self, folder, name, manifest, threads=2):
        self.nli = name == 'nli'
        spec = manifest[name]
        root = Path(folder) / name
        paths = {}
        for remote, expected in spec['files'].items():
            path = root / Path(remote).name
            if path.is_symlink() or not path.is_file():
                raise ValueError('Expected regular local model file')
            with path.open('rb') as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() != expected:
                    raise ValueError('Artifact mismatch')
            paths[path.suffix if path.suffix == '.onnx' else path.name] = path
        config = json.loads(paths['config.json'].read_text())
        if self.nli and config['id2label'] != {'0':'entailment','1':'neutral','2':'contradiction'}:
            raise ValueError('Unexpected NLI labels')
        self.identity = digest([spec, threads, ort.__version__])
        self.tokenizer = Tokenizer.from_file(str(paths['tokenizer.json']))
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()
        self.pad = self.tokenizer.token_to_id('<pad>')
        if self.pad is None:
            self.pad = config['pad_token_id']
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        options.enable_cpu_mem_arena = False
        self.session = ort.InferenceSession(str(paths['.onnx']), options, providers=['CPUExecutionProvider'])
        self.inputs = [v.name for v in self.session.get_inputs()]

    def score(self, texts):
        encoded = [self.tokenizer.encode(*x) if isinstance(x, tuple) else self.tokenizer.encode(x)
                   for x in texts]
        result = [None] * len(texts)
        order = sorted(range(len(texts)), key=lambda i: len(encoded[i].ids))
        for start in range(0, len(order), 6):
            idx = order[start:start+6]
            length = len(encoded[idx[-1]].ids)
            if length > 512:
                raise ValueError('Context overflow, no silent truncation')
            ids = np.full((len(idx), length), self.pad, dtype=np.int64)
            mask = np.zeros_like(ids)
            types = np.zeros_like(ids)
            for row, i in enumerate(idx):
                item = encoded[i]
                n = len(item.ids)
                ids[row,:n], mask[row,:n], types[row,:n] = item.ids, 1, item.type_ids
            data = dict(input_ids=ids, attention_mask=mask, token_type_ids=types)
            raw = self.session.run(None, {k:data[k] for k in self.inputs})[0]
            if self.nli:
                probs = np.exp(raw - raw.max(axis=1, keepdims=True))
                values = probs / probs.sum(axis=1, keepdims=True)
            else:
                vectors = (raw * mask[:,:,None].astype('float32')).sum(axis=1)
                values = vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-8)
            if not np.isfinite(values).all():
                raise ValueError('Invalid model output')
            for i, value in zip(idx, values):
                result[i] = value
        return np.stack(result)
