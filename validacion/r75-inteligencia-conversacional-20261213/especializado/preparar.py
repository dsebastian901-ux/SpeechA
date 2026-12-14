from datos import HERE,Path,json,sys
from app.conversation_core.specialized import Features

private=Path(sys.argv[1])
encoder=Features(sys.argv[2],HERE.parent/'hibrido/manifest.json',private/'vectors')
for phase in ('train','dev'):
    for row in map(json.loads,(private/(phase+'.jsonl')).open()):
        encoder(row['text'])
