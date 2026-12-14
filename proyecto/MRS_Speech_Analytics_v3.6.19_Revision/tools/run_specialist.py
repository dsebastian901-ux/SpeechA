"""MRS shadow inference on a new local JSON or gzip checkpoint."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.conversation_core.specialized import Specialist
from app.services.checkpoint_reanalysis import transcription_with_saved_reviews


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('bundle',type=Path)
    parser.add_argument('checkpoint',type=Path)
    parser.add_argument('private_output',type=Path)
    parser.add_argument('--cache',type=Path)
    parser.add_argument('--heads',type=Path)
    args=parser.parse_args()
    root=args.bundle
    engine=Specialist(root,root/'manifest.json',args.heads or root/'heads',cache=args.cache)
    opener=gzip.open if args.checkpoint.suffix=='.gz' else open
    with opener(args.checkpoint,'rb') as f:
        items=json.load(f)['items']
    args.private_output.mkdir(parents=True,mode=0o700,exist_ok=False)
    counts=Counter()
    for index,item in enumerate(items,1):
        try:
            if not (item.get('result') or {}).get('texto','').strip():
                counts['NO_TEXT']+=1
                continue
            t=transcription_with_saved_reviews(item)
            pred=engine.predict(t.text)
            report=engine.shadow(t,item.get('relation') or {},pred)
            record=dict(index=index,prediction=pred,**report)
            content=json.dumps(record,ensure_ascii=False,allow_nan=False)
            counts['SHADOW_ONLY']+=1
        except Exception as error:
            counts['FAILED']+=1
            content=json.dumps(dict(index=index,error=type(error).__name__,promotion_allowed=False))
        with (args.private_output/f'{index:06d}.json').open('x',encoding='utf8') as f:
            f.write(content)
    print(json.dumps(counts))
    if counts['FAILED']:
        raise SystemExit(1)


if __name__=='__main__':
    main()
