"""Private, offline checkpoint runner. No model downloads, audio copies or promotion."""
import argparse
from copy import deepcopy
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.conversation_core.hybrid import Hybrid
from app.services.analytics_service import AnalyticsService
from app.services.checkpoint_reanalysis import transcription_with_saved_reviews


def compare(engine, item):
    if not (item.get('result') or {}).get('texto','').strip():
        return {'state':'NO_TEXT'}
    t = transcription_with_saved_reviews(item)
    context = item.get('relation') or {}
    baseline = AnalyticsService.analyze_transcription(deepcopy(t),deepcopy(context))
    reference = baseline.metadata['shared_classification']['clasificacion']
    status = (baseline.metadata.get('status_validation') or {}).get('detected_status')
    result = engine.analyze(t, context)
    candidate = result['mrs']['candidate_result']
    quotes = []
    for e in result['facts']['events']:
        quotes.append([t.text[a['lo']:a['hi']] for a in e['evidence']])
    return dict(state='SHADOW_ONLY', r74_quality=reference, r74_status=status,
                promotion_allowed=False, quality_changed=reference!=candidate['classification'],
                status_changed=status!=candidate['detected_status'],
                quotes=quotes, experiment=result)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--models',type=Path,required=True)
    parser.add_argument('--manifest',type=Path,required=True)
    parser.add_argument('--checkpoint',type=Path,required=True)
    parser.add_argument('--private-output',type=Path,required=True)
    parser.add_argument('--cache',type=Path)
    parser.add_argument('--encoder',choices=['mini','xlmr'],default='mini')
    args = parser.parse_args()
    engine = Hybrid(args.models,args.manifest,args.encoder,args.cache)
    opener = gzip.open if args.checkpoint.suffix=='.gz' else open
    with opener(args.checkpoint,'rb') as stream:
        items = json.load(stream)['items']
    args.private_output.mkdir(mode=0o700,parents=True,exist_ok=False)
    counts = {}
    for index,item in enumerate(items,1):
        try:
            report = compare(engine,item)
            content = json.dumps(report,ensure_ascii=False,allow_nan=False)
        except Exception as exc:
            report = dict(state='FAILED',error=type(exc).__name__,promotion_allowed=False)
            content = json.dumps(report)
        with (args.private_output/f'{index:06d}.json').open('x',encoding='utf8') as out:
            out.write(content)
        counts[report['state']] = counts.get(report['state'],0)+1
    print(json.dumps(counts))
    if counts.get('FAILED'):
        raise SystemExit(1)


if __name__=='__main__':
    main()
