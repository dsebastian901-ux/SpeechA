"""Callable experimental pipeline. No GUI, accounts or production routing changes."""
from pathlib import Path
from time import perf_counter

from .contract import Source, ground, digest
from .resolution import resolve
from .acoustics import contextual_voice_links, transcription_quality
from .cache import RecordCache
from .notes import NoteVerifier
from .roles import assess_roles


class ConversationCore:
    def __init__(self,language,*,diarizer=None,cache_dir=None):
        self.language=language;self.diarizer=diarizer
        self.cache_dir=Path(cache_dir)if cache_dir is not None else None
        self.records=RecordCache(self.cache_dir)

    def _load(self,key,source):
        return self.records.get(key,lambda value:ground(value,source))

    def _store(self,key,raw,metrics):
        self.records.put(key,raw,metrics)

    def analyze(self,transcription,*,context=None,compliance=None,management_note=None):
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
            'role_evidence':assess_roles(facts,acoustic),
            'semantic_runtime':metrics,'operational_promotion_allowed':False,
            'source_timing_limit':'ASR_CONTAINER_BOUNDS_NOT_CONFIRMED_WORD_OR_SPEAKER_TURNS'}
        t=perf_counter()
        if compliance is not None:result['mrs_compliance']=compliance.evaluate_shadow(source,facts,outcome,transcription,context,acoustic=acoustic)
        compliance_seconds=perf_counter()-t
        t=perf_counter();frozen=digest({'facts':facts,'outcome':outcome})
        note=management_note if management_note is not None else(context or{}).get('nota_gestion')
        if note is not None:
            try:result['management_note']=NoteVerifier(self.language,self.records).verify(note,source)
            except Exception as error:
                result['management_note']={'state':'NOTE_EVALUATION_FAILED','error_type':type(error).__name__,
                    'classification_authority':False}
        assert frozen==digest({'facts':facts,'outcome':outcome}),'Note changed frozen conversation result'
        note_seconds=perf_counter()-t
        result['stage_seconds']={'acoustic':acoustic_seconds,'semantic_or_cache':semantic_seconds,
            'resolution':resolution_seconds,'compliance':compliance_seconds,'note_validation':note_seconds,
            'total':perf_counter()-started}
        return result
