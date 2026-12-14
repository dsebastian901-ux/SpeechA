"""Replay private, already-scored sources. Any attempt at new inference fails."""
import json
import sys
from cohort import ROOT,cohort
from app.conversation_core.hybrid import Hybrid


def forbid(*args):
    raise AssertionError('Unexpected new inference')


for name in ('mini','xlmr'):
    engine=Hybrid(sys.argv[1],ROOT/'manifest.json',name,sys.argv[2])
    engine.infer=forbid
    rows=list(map(json.loads,(ROOT/(name+'.jsonl')).read_text().splitlines()))[1:]
    count=0
    for (alias,(t,context)),ref in zip(cohort(sys.argv[3:]),rows,strict=True):
        out=engine.analyze(t,context,mrs=False)
        assert ref['case']==alias and out['reused']
        assert (out['outcome']['label'],out['outcome']['line'])==(ref['label'],ref['line'])
        assert [[r['line'],r['label']] for r in out['accepted']]==ref['events']
        count+=1
    print(json.dumps(dict(model=name,checked=count,new_inferences=0)))
    del engine
