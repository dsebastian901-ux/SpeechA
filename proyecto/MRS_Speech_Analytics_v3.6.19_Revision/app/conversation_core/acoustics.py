"""Local timing and mono voice clustering. Voice IDs never imply MRS roles."""
from pathlib import Path
from threading import RLock
from time import perf_counter
import math
from copy import deepcopy

from .local_language import sha256


class WhisperRecognizer:
    """Small/Medium local CPU INT8, reusable instance, word timing for new audio."""
    def __init__(self,model_path,*,threads=4):
        self.model_path=str(model_path);self.threads=threads;self._model=None;self._lock=RLock();self.loads=0

    def transcribe(self,audio_path):
        from app.models.transcriptions import TranscriptionModel
        if not Path(audio_path).is_file():raise FileNotFoundError('An existing local audio file is required; URLs are not accepted')
        with self._lock:
            t=perf_counter()
            if self._model is None:
                from app.services.offline_model_service import local_model_source
                from faster_whisper import WhisperModel
                path=local_model_source(self.model_path)
                self._model=WhisperModel(path,device='cpu',compute_type='int8',cpu_threads=self.threads,local_files_only=True)
                self.loads+=1
            load=perf_counter()-t;t=perf_counter()
            rows,info=self._model.transcribe(str(audio_path),language='es',beam_size=5,
                vad_filter=True,word_timestamps=True)
            segments=[]
            for s in rows:
                segments.append({'text':s.text,'start':s.start,'end':s.end,
                    'avg_logprob':s.avg_logprob,'no_speech_prob':s.no_speech_prob,
                    'compression_ratio':s.compression_ratio,
                    'words':[{'word':w.word,'start':w.start,'end':w.end,'probability':w.probability}for w in s.words or[]]})
            seconds=perf_counter()-t
        transcript=TranscriptionModel(file_name=Path(audio_path).name,audio_path=str(audio_path),
            text=''.join(s['text']for s in segments),segments=segments,duration_seconds=info.duration,
            model_name=self.model_path,device='cpu',compute_type='int8')
        return transcript,{'whisper_load':load,'transcription':seconds,'loads':self.loads,
            'word_timing':'WHISPER_ESTIMATED_NOT_HUMAN_ALIGNMENT','local_only':True}


def acoustic_intervals(segments,duration):
    if not math.isfinite(duration)or duration<0:raise ValueError('Invalid audio duration')
    points={0.,float(duration)};rows=[]
    for s in segments:
        a,b=float(s['start']),float(s['end'])
        if not 0<=a<b<=duration+.1:raise ValueError('Invalid diarization interval')
        b=min(b,duration);rows.append((a,b,str(s['speaker'])));points.update([a,b])
    timeline=[];previous=None
    for a,b in zip(sorted(points),sorted(points)[1:]):
        active=sorted({v for lo,hi,v in rows if lo<=a and hi>=b})
        kind='SILENCE'if not active else'OVERLAP'if len(active)>1 else'SPEECH'
        if previous and previous['kind']==kind and previous['voices']==active and previous['end']==a:
            previous['end']=b
        else:
            previous={'start':a,'end':b,'kind':kind,'voices':active};timeline.append(previous)
    return timeline


def voice_for_interval(interval,timeline,minimum_coverage=.9):
    a,b=interval
    if a is None or b is None or not all(math.isfinite(v)for v in (a,b))or b<=a:return None
    totals={};unsafe=0.
    for s in timeline:
        overlap=max(0.,min(b,s['end'])-max(a,s['start']))
        if overlap<=0:continue
        if s['kind']=='OVERLAP':unsafe+=overlap
        if s['kind']=='SPEECH':
            v=s['voices'][0];totals[v]=totals.get(v,0)+overlap
    if unsafe or len(totals)!=1:return None
    voice,covered=next(iter(totals.items()))
    return voice if covered/(b-a)>=minimum_coverage else None


class Diarizer:
    def __init__(self,segmentation,embedding,hashes,*,threads=2,threshold=.5):
        self.segmentation=Path(segmentation);self.embedding=Path(embedding)
        self.hashes=dict(hashes);self.threads=threads;self.threshold=threshold
        if not 1<=threads<=32 or not 0<threshold<2:raise ValueError('Invalid local clustering configuration')
        self._model=None;self._lock=RLock();self.loads=0;self._results={}

    def analyze(self,audio_path):
        with self._lock:
            audio_hash=sha256(audio_path)
            if audio_hash in self._results:
                saved=deepcopy(self._results[audio_hash]);saved['inference_executed']=False
                saved['stage_seconds']={k:0. for k in saved['stage_seconds']}
                return saved
            t=perf_counter()
            if self._model is None:
                for path in [self.segmentation,self.embedding]:
                    if not path.is_file()or sha256(path)!=self.hashes.get(path.name):raise ValueError('Unverified local diarization model')
                import sherpa_onnx as S
                self._model=S.OfflineSpeakerDiarization(S.OfflineSpeakerDiarizationConfig(
                    segmentation=S.OfflineSpeakerSegmentationModelConfig(pyannote=
                        S.OfflineSpeakerSegmentationPyannoteModelConfig(model=str(self.segmentation)),num_threads=self.threads),
                    embedding=S.SpeakerEmbeddingExtractorConfig(model=str(self.embedding),num_threads=self.threads),
                    clustering=S.FastClusteringConfig(num_clusters=-1,threshold=self.threshold),
                    min_duration_on=.3,min_duration_off=.3))
                self.loads+=1
            load=perf_counter()-t
            from faster_whisper.audio import decode_audio
            t=perf_counter();samples=decode_audio(str(audio_path),sampling_rate=16000);decode=perf_counter()-t
            if sha256(audio_path)!=audio_hash:raise ValueError('Audio changed during decoding')
            t=perf_counter();result=self._model.process(samples);seconds=perf_counter()-t
            rows=[{'start':s.start,'end':s.end,'speaker':str(s.speaker)}for s in result.sort_by_start_time()]
            output={'schema':1,'segments':rows,'timeline':acoustic_intervals(rows,len(samples)/16000),
                'duration_seconds':len(samples)/16000,'loads':self.loads,'inference_executed':True,
                'stage_seconds':{'diarization_load':load,'decode':decode,'diarization':seconds},
                'voice_role_mapping':{},'acoustic_role_identity_confirmed':False,
                'clustering':'UNCONSTRAINED_SPEAKER_COUNT','model_hashes':dict(self.hashes)}
            if len(self._results)>=2:self._results.pop(next(iter(self._results)))
            self._results[audio_hash]=deepcopy(output)
            return output


def contextual_voice_links(facts,acoustic):
    """Link source-bounded semantic anchors; never certify acoustic role truth.

    Conflicting anchors or overlapping speakers prevent propagation. Missing
    word alignment leaves ASR container timing, not fabricated turn timing.
    """
    candidates={};links=[]
    for event in facts['events']:
        e=event['evidence'][event['anchor']]
        voice=voice_for_interval((e['start'],e['end']),acoustic.get('timeline',[]))
        if voice is not None:
            candidates.setdefault(voice,set()).add(event['speaker_role'])
    for voice,roles in sorted(candidates.items()):
        links.append({'voice':voice,'role':next(iter(roles))if len(roles)==1 else'UNIDENTIFIED',
            'conflict':len(roles)!=1,'source':'ACOUSTIC_CLUSTER_PLUS_SEMANTIC_ANCHOR',
            'human_confirmed':False,'acoustic_identity_confirmed':False})
    return links


def transcription_quality(segments):
    keys=['avg_logprob','no_speech_prob','compression_ratio'];values={k:[]for k in keys}
    for s in segments:
        for k in keys:
            v=s.get(k)
            if isinstance(v,(int,float))and not isinstance(v,bool)and math.isfinite(v):values[k].append(v)
    return {'segments':len(segments),'measurements':{k:{'available':len(v),'mean':sum(v)/len(v)if v else None}for k,v in values.items()},
        'calibrated_accuracy':None,'silence_inferred_from_asr_gaps':False}
