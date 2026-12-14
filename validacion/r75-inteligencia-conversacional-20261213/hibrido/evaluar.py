"""One process per model. Only anonymous counters and fixed status codes leave memory."""
import argparse
from copy import deepcopy
import hashlib
import json
import resource
from time import perf_counter

from cohort import ROOT, cohort
from app.services.analytics_service import AnalyticsService
from app.conversation_core.hybrid import Hybrid


def emit(**fields):
    print(json.dumps(fields,ensure_ascii=False),flush=True)


def rss():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss


def measure(args):
    data = list(cohort(args.files))
    fingerprint = hashlib.sha256(json.dumps([t.text for _,(t,_) in data]).encode()).hexdigest()
    if fingerprint!='ef7f10088142f740ee9c7b490eadaf021e33e451ed143b9a55761e9f011614e5':
        raise ValueError('Different sample')
    start = perf_counter()
    model = None if args.encoder=='r74' else Hybrid(args.folder, ROOT/'manifest.json',args.encoder,args.cache)
    emit(engine=args.encoder,load_s=round(perf_counter()-start,4),peak_kib=rss())
    for alias,(t,context) in data:
        original = t.text
        start = perf_counter()
        if model is None:
            result = AnalyticsService.analyze_transcription(t,deepcopy(context))
            md = result.metadata
            quality = md['shared_classification']['clasificacion']
            status = (md.get('status_validation') or {}).get('detected_status')
            extra = {}
        else:
            result = model.analyze(t,context)
            candidate = result['mrs']['candidate_result']
            quality,status = candidate['classification'],candidate['detected_status']
            out = result['outcome']
            assert not result['operational_promotion_allowed'] and result['mrs']['original_transcript_unchanged']
            extra = dict(label=out['label'],line=out['line'],conflicts=out['conflicts'],
                         retrieval=result['retrieval']['label'],retrieval_line=result['retrieval']['line'],
                         events=[[r['line'],r['label']] for r in result['accepted']],
                         contradictions=sum(r['contradict']>=.68 for r in result['candidates']),
                         semantic_s=round(result['semantic_s'],4),cache=result['reused'])
        assert original==t.text
        emit(case=alias,quality=quality,status=status or '',seconds=round(perf_counter()-start,4),
             peak_kib=rss(),**extra)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('encoder',choices=['r74','mini','xlmr'])
    parser.add_argument('folder')
    parser.add_argument('files',nargs=2)
    parser.add_argument('--cache')
    measure(parser.parse_args())
