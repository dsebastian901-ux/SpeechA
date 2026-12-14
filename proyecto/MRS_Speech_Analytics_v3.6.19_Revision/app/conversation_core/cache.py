"""Bounded private records shared by separate local inference tasks."""
from pathlib import Path
from threading import RLock
import json
import os
import re
import tempfile
from .contract import digest


class RecordCache:
    def __init__(self,directory=None):
        self.directory=Path(directory)if directory is not None else None
        self.lock=RLock()
        if self.directory:self.directory.mkdir(parents=True,exist_ok=True,mode=0o700)

    def _path(self,key):
        if not re.fullmatch('[0-9a-f]{64}',key):raise ValueError('Invalid inference cache key')
        return self.directory/(key+'.r75.json')

    def get(self,key,validator):
        if not self.directory:return None
        with self.lock:
            path=self._path(key)
            if not path.is_file():return None
            if path.stat().st_size>2*1024*1024:raise ValueError('Oversized inference cache')
            value=json.loads(path.read_text(encoding='utf-8'))
            if value.get('key')!=key or value.get('raw_sha256')!=digest(value.get('raw')):
                raise ValueError('Corrupt inference cache; not independent evidence')
            validator(value['raw'])
            return value

    def put(self,key,raw,metrics):
        if not self.directory:return
        content=json.dumps({'key':key,'raw':raw,'raw_sha256':digest(raw),'metrics':metrics},ensure_ascii=False,allow_nan=False)
        if len(content.encode())>2*1024*1024:raise ValueError('Oversized inference output')
        with self.lock:
            target=self._path(key);fd,name=tempfile.mkstemp(prefix='.r75-',dir=self.directory)
            try:
                with os.fdopen(fd,'w',encoding='utf-8')as stream:
                    stream.write(content);stream.flush();os.fsync(stream.fileno())
                os.replace(name,target)
            finally:
                if os.path.exists(name):os.unlink(name)
            total=0
            files=sorted(self.directory.glob('*.r75.json'),key=lambda p:p.stat().st_mtime,reverse=True)
            for n,file in enumerate(files):
                total+=file.stat().st_size
                if n>=1024 or total>64*1024*1024:file.unlink()

