"""Process-local measurements, never estimates of model accuracy or CPU type."""
import os
import threading
from time import perf_counter,process_time


def memory():
    try:
        if os.name=='nt':
            import ctypes
            from ctypes import wintypes
            class Counters(ctypes.Structure):
                _fields_=[('cb',wintypes.DWORD),('PageFaultCount',wintypes.DWORD)]+[(n,ctypes.c_size_t) for n in ('PeakWorkingSetSize','WorkingSetSize','QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage','QuotaPeakNonPagedPoolUsage','QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage')]
            c=Counters();c.cb=ctypes.sizeof(c)
            kernel=ctypes.WinDLL('kernel32',use_last_error=True);kernel.GetCurrentProcess.restype=wintypes.HANDLE
            query=ctypes.WinDLL('psapi',use_last_error=True).GetProcessMemoryInfo
            query.argtypes=[wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD]
            query.restype=wintypes.BOOL
            if not query(kernel.GetCurrentProcess(),ctypes.byref(c),c.cb):raise ctypes.WinError(ctypes.get_last_error())
            return {'rss_bytes':c.WorkingSetSize,'process_peak_rss_bytes':c.PeakWorkingSetSize}
        import resource
        peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024
        from pathlib import Path
        rss=int(Path('/proc/self/statm').read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')
        return {'rss_bytes':rss,'process_peak_rss_bytes':peak}
    except Exception as error:
        # Optional telemetry must never abort a normative evaluation. A failed
        # measurement remains missing, not a fabricated zero or a success.
        return {'rss_bytes':None,'process_peak_rss_bytes':None,'memory_measurement_error':type(error).__name__}


def begin():
    return {'wall':perf_counter(),'cpu':process_time(),**memory()}


def _finish(start,item):
    recovery=item.get('context_asr_recovery') or {}
    stage=recovery.get('stage_seconds') or {}
    groups=recovery.get('groups') or []
    result=item.get('result') or {}
    meta=item.get('analytics_metadata') or {}
    return {'schema':'mrs-r79-pipeline-measurement-1','wall_seconds':perf_counter()-start['wall'],
        'cpu_process_seconds':process_time()-start['cpu'],
        'rss_start_bytes':start.get('rss_bytes'),**memory(),
        'audio_duration_seconds':result.get('duracion_segundos'),
        'transcription_reused':item.get('transcription_recovered') is True,
        'primary_asr_seconds':item.get('whisper_seconds'),
        'normative_and_specialist_seconds':item.get('analytics_seconds'),
        'analysis_stages':meta.get('analysis_stage_seconds') or {},
        'context_seconds':item.get('context_recovery_seconds'),
        'context_decoder_calls':stage.get('decoder_calls',0),
        'context_cache_hits':stage.get('cache_hits',0),
        'context_windows':[{'purpose':g.get('purpose'),'attempts':len(g.get('attempts') or [])} for g in groups],
        'context_processed_seconds':sum(max(0.,float(a.get('end',0))-float(a.get('start',0))) for g in groups for a in g.get('attempts') or [] if not a.get('cache_hit')),
        'checkpoint_seconds':item.get('checkpoint_seconds'),
        'batch_workers':1,'python_threads_observed':threading.active_count(),
        'logical_cpus':os.cpu_count(),'cpu_scope':'WHOLE_PROCESS_NOT_EXCLUSIVE_AUDIO',
        'memory_scope':'PROCESS_SNAPSHOT_AND_PROCESS_LIFETIME_PEAK_NOT_AUDIO_PEAK',
        'end_to_end_excludes_final_batch_export':True}


def finish(start,item):
    try:return _finish(start,item)
    except Exception as error:
        # Corrupt historical diagnostic records cannot abort the lot. Keep
        # the failed measurement explicit and leave all normative facts alone.
        return {'schema':'mrs-r79-pipeline-measurement-1','measurement_error':type(error).__name__,
            'wall_seconds':max(0.,perf_counter()-start['wall']),
            'cpu_process_seconds':max(0.,process_time()-start['cpu']),
            'normative_evaluation_changed':False,'inference_count_available':False}
