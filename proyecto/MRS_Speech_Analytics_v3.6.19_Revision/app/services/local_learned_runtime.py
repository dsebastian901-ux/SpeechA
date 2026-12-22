"""Offline entry for the frozen specialist shared by batch and reanalysis.

A configured but unavailable engine is a technical error, never a fallback
approval. No model is downloaded, trained or selected from historical labels.
"""
from copy import deepcopy
import os
from pathlib import Path
from threading import RLock
from time import perf_counter

_LOCK=RLock()
_CACHED=None


class LearnedRuntimeUnavailable(RuntimeError):
    pass


def configured_models():
    explicit=os.environ.get('MRS_CONVERSATIONAL_MODELS')
    private=os.environ.get('MRS_R76_PRIVADO')
    if explicit:
        path=Path(explicit).expanduser().resolve()
        return path/'models' if (path/'models').is_dir() else path
    if private:
        return Path(private).expanduser().resolve()/'models'
    return None


def _identity(root):
    files=[p for p in root.rglob('*') if p.is_file() and p.suffix in ('.onnx','.json')]
    return (str(root),tuple((p.relative_to(root).as_posix(),p.stat().st_size,
                             p.stat().st_mtime_ns) for p in sorted(files)))


def configuration_identity():
    root=configured_models()
    if root is None:
        return None
    path,files=_identity(root)
    return {'root':path,'files':[list(row) for row in files],
            'runtime':'R78_FROZEN_SPECIALIST'}


def load_detector(root):
    global _CACHED
    identity=_identity(root)
    with _LOCK:
        if _CACHED is not None and _CACHED[0]==identity:
            return _CACHED[1]
        from app.conversation_core.sequential.detector import Detector
        detector=Detector(root,root/'incremental/real01',None)
        _CACHED=(identity,detector)
        return detector


def apply_configured(analysis,transcription,context):
    from app.services.learned_batch_evidence import verify_note
    root=configured_models()
    if root is None:
        verify_note(analysis.metadata, transcription, context)
        analysis.metadata['local_learned_runtime']={
            'status':'NOT_CONFIGURED','offline':True,'model_id':None,
            'training_performed':False}
        return analysis
    if not str(transcription.text or '').strip():
        verify_note(analysis.metadata, transcription, context)
        # Empty ASR is handled by the existing no-voice/audio validators; it
        # is neither a model failure nor evidence that silence is confirmed.
        analysis.metadata['local_learned_runtime']={
            'status':'SKIPPED_NO_TEXT','offline':True,'model_id':None,
            'training_performed':False,'acoustic_silence_confirmed':False}
        return analysis
    started=perf_counter()
    original_analysis=analysis
    try:
        detector=load_detector(root)
        from app.conversation_core.sequential.interpreter import norm,run
        # The independent source interpretation never receives the Excel label,
        # management note, saved decision, filename or human expected outcome.
        source_base,source_meta=norm(transcription,context)
        # The source pass supplies interpretation only. Its score must never
        # replace the rubric evaluated with the actual operational context.
        source_base['score']=analysis.compliance_score
        source_base['quality']=analysis.metadata['shared_classification']['clasificacion']
        metadata=deepcopy(analysis.metadata)
        metadata['conversation_facts']=source_meta['conversation_facts']
        prior=(source_meta.get('negotiation_validation') or {}).get('prior_payment_evidence')
        from app.services.specialist_execution import capture,lineage
        source_lineage=lineage(transcription)
        with capture(detector.model_id,transcription.text) as execution_receipt:
            output=run(transcription,context,detector,baseline=(source_base,metadata),
                       interpretation_prior=prior or [])
        trace=output['trace']
        from app.services.learned_batch_evidence import reconcile_attempt
        analysis, output, recalculated = reconcile_attempt(
            analysis, transcription, context, output, source_base)
        trace=output['trace']
        effective=trace['effective_metadata']
        from app.services.learned_batch_evidence import guard_agreement_applicability
        obligations_pending=guard_agreement_applicability(effective,trace)
        verify_note(effective, transcription, context, trace, output['result'])
        # Do not create a recursive structure when checkpointing the trace.
        recorded_trace={k:v for k,v in trace.items() if k!='effective_metadata'}
        effective['learned_conversation']={
            'trace':recorded_trace,'result':output['result'],'evidence':output['evidence'],
            'index':output['index'],'source':'CURRENT_LOCAL_SPECIALIST',
            'model_id':detector.model_id,'semantic_accuracy_validated':False,
            'normative_status':(effective.get('status_validation') or {}).get('detected_status'),
            'source_proposal_consumed':trace['integration']['propagated']}
        if obligations_pending:
            from app.services.analytics_service import AnalyticsService as A
            final=A.shared_quality_decision(effective,analysis.compliance_score,
                duration_seconds=transcription.duration_seconds)
            effective.update(shared_classification=final,final_result=final['clasificacion'])
            from app.services.quality_decision import compliance_status_for
            effective['compliance_status_after_decision']=compliance_status_for(final)
        effective['local_learned_runtime']={
            'status':'EXECUTED','seconds':perf_counter()-started,
            'model_id':detector.model_id,'offline':True,'training_performed':False,
            'additional_source_normative_passes':1,'normative_passes_total':2+int(recalculated),
            'saved_decision_reused':False,'execution_receipt':execution_receipt,
            'source_lineage':source_lineage}
        stages=deepcopy(original_analysis.metadata.get('analysis_stage_seconds'))
        if stages is not None:
            effective['analysis_stage_seconds']=stages
            elapsed=effective['local_learned_runtime']['seconds']
            stages['local_specialist']=elapsed
            stages['total']+=elapsed
        before_decision=original_analysis.metadata.get('shared_classification') or {}
        after_decision=effective.get('shared_classification') or {}
        def codes(d):return sorted({f.get('code') for f in d.get('decision_findings') or [] if f.get('severity') in {'REVIEW','CRITICAL'}})
        before_codes=codes(before_decision);after_codes=codes(after_decision)
        effective['normative_change_audit']={
            'source_sha256':trace.get('source'),'execution_receipt':deepcopy(execution_receipt),
            'before':{'score':original_analysis.compliance_score,'quality':before_decision.get('clasificacion'),'blocking_codes':before_codes},
            'after':{'score':analysis.compliance_score,'quality':after_decision.get('clasificacion'),'blocking_codes':after_codes},
            'resolved_codes':sorted(set(before_codes)-set(after_codes)),
            'added_codes':sorted(set(after_codes)-set(before_codes)),
            'rubric_reexecuted':recalculated,'human_accuracy_validated':False,
            'causal_improvement_accredited':False,
            'scope':'OBSERVED_CODE_EFFECT_NOT_HUMAN_ADJUDICATED_IMPROVEMENT'}
        effective['rubric_score_before_blocking_rules']=analysis.compliance_score
        original_analysis.observations=deepcopy(analysis.observations)
        original_analysis.set_compliance_score(analysis.compliance_score)
        original_analysis.metadata=effective
        original_analysis.compliance_status=effective['compliance_status_after_decision']
        return original_analysis
    except Exception as error:
        raise LearnedRuntimeUnavailable(
            'No se pudo ejecutar el especialista local configurado; no se emitió '
            'una aprobación alternativa. Verifique archivos, identidad y venv. '
            f'Detalle técnico: {type(error).__name__}: {error}') from error
