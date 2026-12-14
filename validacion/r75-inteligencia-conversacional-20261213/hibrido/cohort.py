"""Use original gzip checkpoints, never the previous verdict as a target."""
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[2]/'proyecto/MRS_Speech_Analytics_v3.6.19_Revision'))
from app.conversation_core.datasets import split_groups
from app.services.checkpoint_reanalysis import transcription_with_saved_reviews


def cohort(files):
    records, items = [], []
    for file in files:
        with gzip.open(file) as f:
            for item in json.load(f)['items']:
                if (item.get('result') or {}).get('texto','').strip():
                    t = transcription_with_saved_reviews(item)
                    records.append(dict(text=t.text,call_id=item['file_name']))
                    items.append((t,item.get('relation') or {}))
    groups = split_groups(records)
    if len(groups)!=496 or len({g['group_sha256'] for g in groups})!=496:
        raise ValueError('Unexpected cohort')
    protocol = json.loads((ROOT.parent/'comparacion/protocolo.json').read_text())
    for phase, rows in protocol.items():
        pool = sorted((g['group_sha256'],g['record']) for g in groups if g['partition']==phase.upper())
        for alias,rank,_,_ in rows:
            yield alias,items[pool[rank][1]]
        if phase=='reserved_test':
            used = {r[1] for r in rows}
            unseen = [(k,i) for k,(_,i) in enumerate(pool) if k not in used and len(records[i]['text'])<=4500]
            for n,(_,i) in enumerate(unseen[:12],1):
                yield 'H%02d'%n,items[i]
