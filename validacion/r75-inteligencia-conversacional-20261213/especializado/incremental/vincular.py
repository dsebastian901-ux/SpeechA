"""Create a private review queue. Match original checkpoint filenames by transcript, never row."""
import gzip
from pathlib import PureWindowsPath
from collections import defaultdict
from hechos import Path, sys, rows, save, sha, require, json
from app.conversation_core.datasets import normalized


def link(queue,files):
    index=defaultdict(set)
    for file in files:
        with (gzip.open if file.suffix=='.gz' else open)(file,'rt',encoding='utf-8-sig') as f:
            for item in json.load(f)['items']:
                text=(item.get('result') or {}).get('texto') or ''
                key=sha(normalized(text))
                if text and item.get('file_name'):
                    index[key].add(PureWindowsPath(item['file_name']).name)
    output=[]
    used=set()
    for row in rows(queue):
        names=index[row['key']]
        require(len(names)==1,'Referencia de audio ausente o ambigua')
        name=next(iter(names))
        require(name.casefold() not in used,'Nombre duplicado')
        used.add(name.casefold())
        output.append(dict(row,audio_name=name))
    return output


if __name__=='__main__':
    source,target,*files=map(Path,sys.argv[1:])
    linked=link(source,files)
    save(target,linked)
    print(len(linked),sum(len(x['proposals']) for x in linked))
