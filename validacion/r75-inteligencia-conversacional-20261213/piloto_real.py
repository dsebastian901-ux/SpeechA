"""Piloto Linux. Entradas privadas gzip, directorio del modelo y salida agregada por stdout."""
import gzip
import hashlib
import json
from pathlib import Path
import resource
import sys
from time import perf_counter

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parents[1] / 'proyecto/MRS_Speech_Analytics_v3.6.19_Revision'))
from app.conversation_core.datasets import normalized, split_groups
from app.conversation_core.local_language import LocalSpec, LocalLanguageModel, SCHEMA, SYSTEM
from app.conversation_core.contract import Source
from app.conversation_core.service import ConversationCore
from app.services.checkpoint_reanalysis import transcription_with_saved_reviews
from llama_cpp import Llama


def emit(**fields):
    print(json.dumps(fields, ensure_ascii=False), flush=True)


def main(folder, files):
    spec = LocalSpec(folder/'q.gguf', '74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db',
                     folder/'LICENSE', '832dd9e00a68dd83b3c3fb9f5588dad7dcf337a0db50f7d9483f310cd292e92e',
                     'Apache-2.0', 'Qwen2.5-0.5B-Instruct-Q4_K_M', threads=2)
    spec.verify()
    known = json.loads((BASE/'PARTICIONES.json').read_text())['reserved_sample']
    wanted = {x[k] for x in known for k in ('text_sha256','source_group')}
    records, calls, counts = [], [], []
    for batch, path in enumerate(files):
        with gzip.open(path) as stream:
            items = json.load(stream)['items']
        start = len(records)
        for item in items:
            raw = (item.get('result') or {}).get('texto') or ''
            if not raw.strip():
                continue
            t = transcription_with_saved_reviews(item)
            for value in (raw, raw.strip(), normalized(raw), t.text, normalized(t.text)):
                if hashlib.sha256(value.encode()).hexdigest() in wanted:
                    raise ValueError('Reserved match requires separate handling')
            records.append(dict(text=t.text, call_id=item.get('file_name')))
            calls.append((batch,t))
        counts.append(dict(entries=len(items), texts=len(records)-start))
        del items
    groups = split_groups(records)
    tokenizer = Llama(model_path=str(spec.path), vocab_only=True, verbose=False)
    candidates, seen = [[] for _ in files], set()
    fits = [0]*len(files)
    for g, (batch,t) in zip(groups, calls):
        source = Source.from_transcript(t.text,t.segments,t.duration_seconds or None)
        payload = dict(output_schema=SCHEMA, segments=source.payload(),
                       acoustic_voice_intervals=[], voice_ids_do_not_identify_roles=True)
        size = len(tokenizer.tokenize((SYSTEM+json.dumps(payload,ensure_ascii=False)).encode()))+256
        if size+spec.output_tokens > spec.context:
            continue
        fits[batch] += 1
        key = g['group_sha256']
        if g['partition']=='DEVELOPMENT' and key not in seen:
            candidates[batch].append((len(t.text), key, t))
            seen.add(key)
    tokenizer.close()
    emit(batches=counts, matches=0, groups=len({g['group_sha256'] for g in groups}),
         fits=fits, eligible_groups=list(map(len,candidates)))
    model = LocalLanguageModel(spec)
    core = ConversationCore(model)
    for batch, pool in enumerate(candidates):
        pool.sort(key=lambda x:x[:2])
        n = min(4,len(pool))
        for j in range(n):
            _, _, t = pool[(2*j+1)*len(pool)//(2*n)]
            row = dict(case=f'P{batch+1}-{j+1}')
            start = perf_counter()
            try:
                result = core.analyze(t)
                row.update(state=result['state'], has_status=bool(result['conversation_outcome']['status']))
            except Exception as exc:
                safe = {'Unknown source span','Unbound or ambiguous evidence','Incomplete semantic generation',
                        'Evidence starts or ends within a word/number','Duplicate participant','Unknown actor/target',
                        'Duplicate event','Financial value not in cited evidence','Missing actor utterance anchor'}
                row.update(state='FAILED', reason=str(exc) if str(exc) in safe else type(exc).__name__)
            emit(**row,seconds=round(perf_counter()-start,3),loads=model.loads,
                 peak_process_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    model.close()


if __name__ == '__main__':
    main(Path(sys.argv[1]), sys.argv[2:])
