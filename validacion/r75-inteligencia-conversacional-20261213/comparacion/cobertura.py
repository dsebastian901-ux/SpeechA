"""Solo tokenización local. No ejecuta predicciones."""
from statistics import median
import sys
import gzip
import json
from pathlib import Path

from compacto import (read, segments, SYSTEM, LIMIT, Llama, Source,
                      transcription_with_saved_reviews, LocalSpec)
from app.conversation_core.local_language import SYSTEM as ORIGINAL, SCHEMA


def measure(folder, files):
    meta = read('modelos.json')['q15']
    path = folder/meta['file']
    LocalSpec(path, meta['sha256'], Path(str(path)+'.license'), meta['license_sha256'],
              meta['license'], meta['repo']).verify()
    tokenizer = Llama(model_path=str(path), vocab_only=True, verbose=False)

    def count(value):
        return len(tokenizer.tokenize(value.encode()))

    full, compact = [], []
    for file in files:
        with gzip.open(file) as stream:
            items = json.load(stream)['items']
        for item in items:
            if not (item.get('result') or {}).get('texto','').strip():
                continue
            t = transcription_with_saved_reviews(item)
            source = Source.from_transcript(t.text, t.segments, t.duration_seconds or None)
            payload = dict(output_schema=SCHEMA, segments=source.payload(),
                           acoustic_voice_intervals=[], voice_ids_do_not_identify_roles=True)
            full.append(count(ORIGINAL+json.dumps(payload, ensure_ascii=False)))
            body = '\n'.join(f'{i} {s}' for i,s in enumerate(segments(t.text)))
            compact.append(count(SYSTEM+body))
        del items
    tokenizer.close()
    for name, sizes, extra in [('full',full,256+2048),('compact',compact,64+LIMIT)]:
        print(json.dumps(dict(mode=name, n=len(sizes), total=sum(sizes),
            median=median(sizes), maximum=max(sizes), reserve=extra,
            fits={ctx: sum(s+extra<=ctx for s in sizes) for ctx in (4096,8192,16384)})))


if __name__=='__main__':
    measure(Path(sys.argv[1]), sys.argv[2:])
