"""Callable experimental pipeline. No GUI, accounts or production routing changes."""
from pathlib import Path
from time import perf_counter
import json
import os
import tempfile

from .contract import Source, ground, digest
from .resolution import resolve
from .acoustics import contextual_voice_links, transcription_quality


class ConversationCore:
    def __init__(self,language,*,diarizer=None,cache_dir=None):
        self.language=language;self.diarizer=diarizer
        self.cache_dir=Path(cache_dir)if cache_dir is not None else None
        if self.cache_dir:self.cache_dir.mkdir(parents=True,exist_ok=True,mode=0o700)

    def _load(self,key,source):
        if not self.cache_dir:return None
        path=self.cache_dir/(key+'.r75.json')
        if not path.is_file():return None
        if path.stat().st_size>2*1024*1024:raise ValueError('Oversized semantic cache')
        value=json.loads(path.read_text(encoding='utf-8'))
        if value.get('key')!=key or value.get('raw_sha256')!=digest(value.get('raw')):
            raise ValueError('Corrupt semantic cache; not another independent listening')
        ground(value['raw'],source)
        return value

    def _store(self,key,raw,metrics):
        if not self.cache_dir:return
        content=json.dumps({'key':key,'raw':raw,'raw_sha256':digest(raw),'metrics':metrics},ensure_ascii=False,allow_nan=False)
        if len(content.encode())>2*1024*1024:raise ValueError('Oversized semantic output')
        fd,name=tempfile.mkstemp(prefix='.r75-',dir=self.cache_dir)
        try:
            with os.fdopen(fd,'w',encoding='utf-8')as stream:
                stream.write(content);stream.flush();os.fsync(stream.fileno())
            os.replace(name,self.cache_dir/(key+'.r75.json'))
        finally:
            if os.path.exists(name):os.unlink(name)
        files=sorted(self.cache_dir.glob('*.r75.json'),key=lambda f:f.stat().st_mtime,reverse=True)
        total=0
        for n,f in enumerate(files):
            total+=f.stat().st_size
            if n>=1024 or total>64*1024*1024:f.unlink()

    def analyze(self,transcription,*,context=None,compliance=None):
        started=perf_counter();source=Source.from_transcript(transcription.text,
            transcription.segments,transcription.duration_seconds or None)
        acoustic={};acoustic_seconds=0.
        if self.diarizer is not None:
            if Path(transcription.audio_path).is_file():
                t=perf_counter();acoustic=self.diarizer.analyze(transcription.audio_path);acoustic_seconds=perf_counter()-t
            else:acoustic={'state':'AUDIO_UNAVAILABLE','inference_executed':False}
        key=digest({'source':source.identity(),'model':self.language.identity,
            'acoustic':{k:acoustic.get(k)for k in ['state','segments','model_hashes']}})
        t=perf_counter();cached=self._load(key,source)
        if cached:
            raw=cached['raw'];metrics={**cached['metrics'],'inference_executed':False,
                'reuse_source':'SAME_TRANSCRIPT_AND_MODEL_NOT_INDEPENDENT_EVIDENCE'}
        else:
            raw,metrics=self.language.interpret(source,acoustic=acoustic);ground(raw,source)
            metrics={**metrics,'inference_executed':True};self._store(key,raw,metrics)
        semantic_seconds=perf_counter()-t
        t=perf_counter();facts=ground(raw,source);outcome=resolve(facts);resolution_seconds=perf_counter()-t
        result={'schema':'r75-experimental-1','state':'INTERPRETED_NOT_PRODUCTION_VALIDATED',
            'source_sha256':source.identity(),'facts':facts,'conversation_outcome':outcome,
            'transcription_quality':transcription_quality(transcription.segments),
            'acoustic':acoustic,'contextual_voice_links':contextual_voice_links(facts,acoustic),
            'semantic_runtime':metrics,'operational_promotion_allowed':False,
            'source_timing_limit':'ASR_CONTAINER_BOUNDS_NOT_CONFIRMED_WORD_OR_SPEAKER_TURNS'}
        t=perf_counter()
        if compliance is not None:result['mrs_compliance']=compliance.evaluate_shadow(source,facts,outcome,transcription,context,acoustic=acoustic)
        result['stage_seconds']={'acoustic':acoustic_seconds,'semantic_or_cache':semantic_seconds,
            'resolution':resolution_seconds,'compliance':perf_counter()-t,'total':perf_counter()-started}
        return result
