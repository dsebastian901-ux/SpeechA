"""Historical views of saved evaluations. No inference, regrading or training."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import unicodedata

from app.services.consolidated_report_service import _record, _updated, _date, _approved

DEFAULT_GROUPS = {'Lucía y Daniela': ['Lucía', 'Daniela'], 'Isabel': ['Isabel'], 'Jovany': ['Jovany']}


def normalized(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', str(value)).casefold() if not unicodedata.combining(c)).strip()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result: raise ValueError('Claves JSON duplicadas: ' + key)
        result[key] = value
    return result


class CheckpointStream:
    """Incremental top-level JSON parser; memory bounded by one item (64 MiB)."""
    def __init__(self, file, cancel=None):
        self.file, self.cancel, self.buffer, self.pos, self.eof = file, cancel, '', 0, False
        self.decoder = json.JSONDecoder(object_pairs_hook=unique_object,parse_constant=lambda v:(_ for _ in ()).throw(ValueError('Número JSON no finito: '+v)))
    def fill(self):
        if self.cancel is not None and self.cancel.is_set(): raise InterruptedError('Importación cancelada')
        self.buffer = self.buffer[self.pos:]; self.pos = 0
        more = self.file.read(65536)
        if not more: self.eof = True
        self.buffer += more
        if len(self.buffer) > 64 * 1024 * 1024: raise ValueError('Un elemento JSON supera 64 MiB')
    def space(self):
        while True:
            while self.pos < len(self.buffer) and self.buffer[self.pos].isspace(): self.pos += 1
            if self.pos < len(self.buffer) or self.eof: return
            self.fill()
    def char(self, expected):
        self.space()
        if self.buffer[self.pos:self.pos+1] != expected: raise ValueError('JSON: se esperaba ' + expected)
        self.pos += 1
    def peek(self):
        self.space(); return self.buffer[self.pos:self.pos+1]
    def value(self):
        self.space()
        while True:
            try:
                value, end = self.decoder.raw_decode(self.buffer, self.pos)
                # An incomplete number at a chunk boundary must not be accepted.
                if end == len(self.buffer) and not self.eof: self.fill(); continue
                self.pos = end; return value
            except json.JSONDecodeError:
                if self.eof: raise ValueError('JSON incompleto o inválido')
                self.fill()
    def read(self, consume):
        self.char('{'); keys=set(); metadata={}; count=0
        if self.peek() != '}':
            while True:
                key=self.value()
                if not isinstance(key,str) or key in keys: raise ValueError('Clave superior inválida o duplicada')
                keys.add(key); self.char(':')
                if key in {'items','rows'}:
                    if count or {'items','rows'} <= keys: raise ValueError('Múltiples listas de llamadas')
                    self.char('[')
                    if self.peek() != ']':
                        while True:
                            item=self.value()
                            if not isinstance(item,dict): raise ValueError('Llamada inválida')

                            if key=='rows' and isinstance(item.get('item'),dict):
                                item={**item['item'],'_saved_specialist_proof':item.get('specialist_proof') or {}}
                            consume(item); count+=1
                            if self.peek()==']': break
                            self.char(',')
                    self.char(']')
                else: metadata[key]=self.value()
                if self.peek()=='}': break
                self.char(',')
        self.char('}'); self.space()
        if self.pos != len(self.buffer) or not self.eof: raise ValueError('Contenido después del JSON')
        if not keys.intersection({'items','rows'}): raise ValueError('Falta items/rows en checkpoint')
        return metadata, count


def _hash(path, cancel=None):
    h=hashlib.sha256()
    with path.open('rb') as f:
        while block:=f.read(1024*1024):
            if cancel is not None and cancel.is_set(): raise InterruptedError('Importación cancelada')
            h.update(block)
    return h.hexdigest()


def _score(row):
    value=row['score']
    if isinstance(value,bool): return None
    try: value=float(value)
    except (TypeError,ValueError): return None
    return value if math.isfinite(value) and 0 <= value <= 100 else None


def _any_approval(category):
    return _approved(category) or category in {'APROBADO_SIN_ETIQUETAR','APROBADO_CON_EXCEPCION'}


def timestamp_label(value):
    """UTC display only; never replaces the saved analysis clock."""
    from datetime import datetime,timezone
    if value is None:return 'NO DISPONIBLE'
    try:return datetime.fromtimestamp(float(value),timezone.utc).isoformat(timespec='seconds')
    except (ValueError,TypeError,OverflowError,OSError):return 'NO DISPONIBLE'


def metrics(rows):
    from app.services.historical_report_audit import exclusion_reasons,ND,technical_error
    conclusive=[r for r in rows if not exclusion_reasons(r)]
    errors=Counter(e['code'] for r in rows for e in r['errors'])
    review=[r for r in rows if r['classification']=='REVISAR']
    approved=sum(_any_approval(r['classification']) for r in conclusive)
    exclusions=Counter(reason for r in rows for reason in exclusion_reasons(r))
    def percentage(n,d,population):
        return {'numerator':n,'denominator':d,'population':population,'value':round(100*n/d,2) if d else None}
    hostility=Counter(r.get('hostility_state',ND) for r in rows)
    coverage={}
    for name in ('transcription','normative_evaluation','gestor','supervisor','mora','excel_linked','specialist_accredited'):
        values=[r.get('coverage',{}).get(name) for r in rows]
        yes=sum(v is True for v in values);no=sum(v is False for v in values)
        coverage[name]={'available':yes,'negative':no,'not_available':len(rows)-yes-no,
            'percentage':percentage(yes,len(rows),'LLAMADAS ÚNICAS SELECCIONADAS: DISPONIBILIDAD DEL CAMPO'),
            'evaluated_percentage':percentage(yes,yes+no,'SOLO REGISTROS CON RESPUESTA EXPLÍCITA')}
    for name,values in {
        'individual_evaluation_date':[bool(r.get('evaluation_timestamp')) for r in rows],
        'individual_version_provenance':[bool(r.get('per_call_version') or r.get('analysis_engine_fingerprint')) for r in rows],
        # Completa en su modalidad: con cobertura registrada manda ella
        # (B/C no exigen Excel); sin registro se conserva el criterio previo.
        'complete_required_fields':[
            (r.get('audit_coverage',{}).get('complete_in_mode') is True)
            if r.get('audit_coverage',{}).get('mode') else
            all(r.get('coverage',{}).get(k) is True for k in ('transcription','normative_evaluation','gestor','supervisor','mora','excel_linked'))
            for r in rows],
        'audit_complete_in_mode':[r.get('audit_coverage',{}).get('complete_in_mode') is True for r in rows],
        'audit_partial_in_mode':[r.get('audit_coverage',{}).get('complete_in_mode') is False for r in rows],
    }.items():
        yes=sum(values);coverage[name]={'available':yes,'negative':len(rows)-yes,'not_available':0,
            'percentage':percentage(yes,len(rows),'LLAMADAS ÚNICAS SELECCIONADAS: DISPONIBILIDAD DEL CAMPO')}
    review_categories=Counter();routes=Counter()
    for r in review:
        review_categories.update({c for f in r.get('review_findings',[]) for c in f['categories']})
        routes.update({f['review_route'] for f in r.get('review_findings',[])})
    severe_states=Counter()
    for r in rows:severe_states.update({f['state'] for f in r.get('grave_findings',[])})
    quality_sum=math.fsum(_score(r) for r in conclusive)
    return {'calls':len(rows),'conclusive':len(conclusive),'average_denominator':len(conclusive),
        'quality_sum':quality_sum,'quality_average':round(quality_sum/len(conclusive),2) if conclusive else None,
        'review':len(review),'ambiguous_history':sum(r.get('ambiguous_history',False) for r in rows),
        'technical_errors':sum(technical_error(r) for r in rows),
        # Sin relación en modalidad A no es lo mismo que modalidad B/C sin
        # Excel: se cuentan por separado y la ausencia legítima no penaliza.
        'without_excel':sum(r['classification']=='SIN_RELACION_EXCEL' or r.get('coverage',{}).get('excel_linked') is False for r in rows) if any(r.get('coverage',{}).get('excel_linked') is not None for r in rows) else None,
        'without_excel_relation':sum(r['classification']=='SIN_RELACION_EXCEL' for r in rows),
        'no_excel_mode_calls':sum(r.get('audit_coverage',{}).get('mode') in {'SIN_EXCEL','SIN_EXCEL_MANUAL'} for r in rows),
        'audit_modes':dict(Counter(r.get('audit_coverage',{}).get('mode') or 'SIN_REGISTRO' for r in rows)),
        'excluded_calls':len(rows)-len(conclusive),'exclusion_reasons':dict(exclusions),
        'severe':sum(r['severe'] for r in rows),'severe_evidence_states':dict(severe_states),
        'minor':sum(r['classification']=='FALLA_MINIMA' for r in rows),
        'dictamination_discrepancies':sum(r.get('dictamination',{}).get('matches') is False for r in rows),
        'dictamination_not_available':sum(r.get('dictamination',{}).get('matches') is None for r in rows),
        'evidenced_strength_calls':sum(bool(r.get('strengths')) for r in rows) if any(r.get('strengths') for r in rows) else None,
        'not_approved':sum(r['classification'] in {'NO_APROBADO','NO_APROBADO_MENOR_80','FALLA_GRAVE','FALLA_MINIMA','MAL_DICTAMINADO','NEGOCIACION_INVALIDA'} for r in rows),
        'approved_without_label':sum(r['classification']=='APROBADO_SIN_ETIQUETAR' for r in rows),
        'approved_exception':sum(r['classification']=='APROBADO_CON_EXCEPCION' for r in rows),
        'corrected_labels':sum('ETIQUETA_CORREGIDA' in r['classification'] for r in rows),
        'human_confirmed_corrections':sum(r.get('human_audit',{}).get('label_correction_confirmed') is True for r in rows) if any(r.get('human_audit',{}).get('verified') for r in rows) else None,
        'approved':sum(_approved(r['classification']) for r in conclusive),'approved_conclusive':approved,
        'approved_with_critical_conflict':sum(_any_approval(r['classification']) and r['severe'] for r in rows),
        'hostility':hostility.get('HOSTILIDAD DETECTADA',0) if any(k in {'HOSTILIDAD DETECTADA','HOSTILIDAD EVALUADA Y NO DETECTADA'} for k in hostility) else None,
        'hostility_states':dict(hostility),'review_categories':dict(review_categories),'review_routes':dict(routes),
        'percentages':{'review':percentage(len(review),len(rows),'LLAMADAS ÚNICAS SELECCIONADAS'),
            'approval':percentage(approved,len(conclusive),'LLAMADAS CON CALIDAD CONCLUYENTE Y PUNTAJE VÁLIDO')},
        'coverage':coverage,
        'classifications':dict(Counter(r['classification'] for r in rows)),'recurrent_errors':dict(errors.most_common())}


def collapse(evaluations):
    from app.services.historical_report_audit import exclusion_reasons
    grouped=defaultdict(list)
    for original in evaluations:
        row=dict(original)
        grouped[row['identity'] or ('unverified',row['evaluation_id'])].append(row)
    latest=[];history=[];warnings=[]
    for identity,versions in grouped.items():
        versions.sort(key=lambda r:(r['updated'] is not None,r['updated'] or 0,r['evaluation_id']))
        chosen=versions[-1]
        signatures={(r['classification'],str(r['score']),r['severe'],r['recorded_status'],r['detected_status']) for r in versions}
        clocks=all(r.get('evaluation_time_basis')=='ANALYSIS_TIMESTAMP' for r in versions)
        ambiguous=len(versions)>1 and (any(r['updated'] is None for r in versions) or
            len(signatures)>1 and (not clocks or sum(r['updated']==chosen['updated'] for r in versions)>1))
        if ambiguous:warnings.append(chosen['file']+': orden de evaluación no acreditado; resultados contradictorios excluidos del promedio')
        for row in versions:
            row['call_key']=hashlib.sha256(repr(identity).encode()).hexdigest()
            row['ambiguous_history']=ambiguous
            row['exclusions']=exclusion_reasons(row);row['conclusive']=not row['exclusions']
        latest.append(chosen)
        for before,after in zip(versions,versions[1:]):
            chronological=not ambiguous and clocks and before['updated']<after['updated']
            audit=after.get('human_audit',{})
            confirmed=bool(chronological and audit.get('verified') and audit.get('improvement_confirmed')
                and audit.get('comparison_before_evaluation_id') in {before['evaluation_id'],before.get('saved_evaluation_id')} and audit.get('comparison_before_evaluation_id') is not None)
            state='MEJORA CONFIRMADA POR AUDITORÍA HUMANA' if confirmed else 'CAMBIO AUTOMÁTICO ENTRE VERSIONES' if chronological else 'EVOLUCIÓN NO DETERMINABLE'
            history.append({'call_key':chosen['call_key'],'file':chosen['file'],'before':before,'after':after,
                'classification_changed':before['classification']!=after['classification'],
                'score_changed':before['score']!=after['score'],'chronology_verified':chronological,
                'verified_improvement':confirmed,'verification':state,
                'same_population':True,'comparable_rules':before['policy_identity']==after['policy_identity'] if before.get('policy_identity') and after.get('policy_identity') else None})
    return latest,history,warnings


class HistoricalReportService:
    @staticmethod
    def load(paths, *, progress=None, cancel=None):
        evaluations=[];sources=[];warnings=[];seen=set()
        paths=list(paths)
        if not paths: raise ValueError('Seleccione checkpoints JSON')
        for n, name in enumerate(paths,1):
            path=Path(name)
            if path.suffix.lower()!='.json': raise ValueError('El histórico acepta checkpoints JSON')
            digest=_hash(path,cancel)
            if digest in seen:
                warnings.append(path.name+': copia idéntica omitida; no agrega evaluaciones'); continue
            seen.add(digest)
            source={'name':path.name,'sha256':digest,'updated':None}
            current=[]
            def consume(item):
                if 'audio' in item and 'checks' in item and not any(k in item for k in ('result','analytics','analytics_metadata','classification','relation')):
                    raise ValueError('El archivo es un diagnóstico sin evaluaciones; importe el resultado.json del piloto o su checkpoint. No se inventarán llamadas a partir del diagnóstico.')
                if 'audio' in item and any(k in item for k in ('classification','analytics_metadata')) and not item.get('file_name'):item={**item,'file_name':item['audio']}
                row=_record(item,source,saved_only=True)
                relation=item.get('relation') or {};meta=item.get('analytics_metadata') or (item.get('analytics') or {}).get('metadata') or {}
                audio_hash=item.get('audio_sha256') or relation.get('audio_sha256')
                identity=row['identity']
                if isinstance(audio_hash,str) and re.fullmatch(r'[a-fA-F0-9]{64}',audio_hash): identity=('stored_audio_sha256',audio_hash.lower())
                elif identity and identity[0]=='id': identity=identity+(row['card'],str(row['date'] or ''),str(relation.get('campana') or ''))
                row.update(identity=identity,mora=str(relation.get('mora') or relation.get('bucket') or 'SIN MORA'),
                    recorded_status=str(relation.get('estatus_grabacion') or ''),
                    detected_status=str((meta.get('shared_classification') or {}).get('estatus_detectado') or (meta.get('bradescard_policy_validation') or {}).get('status_detected') or (meta.get('status_validation') or {}).get('detected_status') or ''),
                    review_reason=str((meta.get('shared_classification') or {}).get('motivo') or (item.get('classification') or {}).get('motivo') or ''),
                    evaluation_timestamp=_updated((item.get('analytics') or {}).get('analysis_date') or (item.get('analytics') or {}).get('analyzed_at')),
                    ccc_policy=meta.get('bradescard_policy_validation') or {},saved_review_required=((meta.get('shared_classification') or {}).get('review_required') is True or (item.get('classification') or {}).get('review_required') is True),version='',verified_improvement=False,ground_truth=None,training_eligible=False,
                    inspection_history='UNKNOWN_NOT_INDEPENDENT',ambiguous_history=False)
                from app.services.historical_report_audit import enrich
                enrich(item,row)
                stamp=item.get('evaluation_stamp') or {}
                row['analysis_engine_fingerprint']=stamp.get('engine_fingerprint')
                row['saved_evaluation_id']=item.get('evaluation_id')
                row['per_call_version']=str((item.get('analytics') or {}).get('engine_revision') or meta.get('engine_revision') or stamp.get('engine_revision') or '')
                row['policy_identity']=stamp.get('bradescard_policy_history_sha256') or meta.get('policy_fingerprint') or (meta.get('bradescard_policy_validation') or {}).get('policy_version')
                current.append(row)
                if progress and len(current)%100==0: progress(n,len(paths),len(evaluations)+len(current))
            with path.open('r',encoding='utf-8-sig') as f: metadata,count=CheckpointStream(f,cancel).read(consume)
            if _hash(path,cancel)!=digest:raise ValueError(path.name+': cambió durante la importación; no se acepta la procedencia')
            source.update(updated=_updated(metadata.get('updated_at')),calls=count,
                version=str((metadata.get('reanalysis') or {}).get('engine_revision') or metadata.get('engine_revision') or metadata.get('version') or 'NO DOCUMENTADA'))
            sources.append(source)
            for position,row in enumerate(current):
                row['updated']=row['evaluation_timestamp'] if row['evaluation_timestamp'] is not None else source['updated']
                row['version']=row['per_call_version'] or source['version']
                row['version_basis']='ANÁLISIS INDIVIDUAL REGISTRADO' if row['per_call_version'] else 'HUELLA INDIVIDUAL; VERSIÓN DE CABECERA' if row['analysis_engine_fingerprint'] else 'CABECERA; MOTOR INDIVIDUAL NO ACREDITADO'
                row['evaluation_time_basis']='ANALYSIS_TIMESTAMP' if row['evaluation_timestamp'] is not None else 'CHECKPOINT_SAVE_TIME_ONLY' if source['updated'] is not None else 'UNKNOWN'
                row['evaluation_id']=digest+':'+str(position);evaluations.append(row)
                if row['identity'] is None: warnings.append(row['file']+': identidad insuficiente; se conserva sin fusionar')
            if progress: progress(n,len(paths),len(evaluations))
        latest,history,extra=collapse(evaluations)
        for row in latest:
            if row['evaluation_time_basis']!='ANALYSIS_TIMESTAMP':warnings.append(row['source']+': sin fecha individual de evaluación; fecha de guardado no acredita evolución')
            if row['version_basis'].startswith('CABECERA'):warnings.append(row['source']+': versión de cabecera; motor individual no acreditado')
        return {'calls':latest,'evaluations':[r for group in _evaluation_groups(evaluations) for r in group],
            'history':history,'sources':sources,'warnings':list(dict.fromkeys(warnings+extra)),
            'requested_checkpoints':len(paths),'duplicate_checkpoints':len(paths)-len(sources),'filters':{}}

    @staticmethod
    def selection(dataset, *, gestor='',supervisor='',mora='',date_from='',date_to='',checkpoint='',version=''):
        start,end=_date(date_from),_date(date_to)
        if date_from and start is None or date_to and end is None:raise ValueError('Fecha inválida: dd/mm/aaaa')
        if start and end and start>end:raise ValueError('Periodo invertido')
        candidates=[r for r in dataset['evaluations'] if (not checkpoint or checkpoint in {r['source'],r['source_hash']}) and (not version or r['version']==version)]
        chosen,_,_=collapse(candidates)
        calls=[r for r in chosen if (not gestor or r['gestor']==gestor) and (not supervisor or r['supervisor']==supervisor)
            and (not mora or r['mora']==mora) and (not start or r['date'] and r['date']>=start) and (not end or r['date'] and r['date']<=end)]
        keys={r['call_key'] for r in calls}
        evaluations=[r for r in candidates if r['call_key'] in keys]
        _,history,warnings=collapse(evaluations)
        hashes={r['source_hash'] for r in evaluations}
        counts=Counter(r['source_hash'] for r in evaluations)
        sources=[dict(s,selected_evaluations=counts[s['sha256']]) for s in dataset['sources'] if s['sha256'] in hashes]
        return {**dataset,'calls':calls,'evaluations':evaluations,'history':history,'sources':sources,
            'warnings':list(dict.fromkeys(dataset['warnings']+warnings)),
            'filters':dict(gestor=gestor,supervisor=supervisor,mora=mora,date_from=date_from,date_to=date_to,checkpoint=checkpoint,version=version)}

    @staticmethod
    def select(dataset, **filters):
        return HistoricalReportService.selection(dataset,**filters)['calls']

    @staticmethod
    def groups(rows, configuration=None):
        configuration=DEFAULT_GROUPS if configuration is None else configuration
        if not isinstance(configuration,dict) or any(not isinstance(v,list) or any(not isinstance(n,str) for n in v) for v in configuration.values()): raise ValueError('Grupos: objeto con listas de nombres')
        aliases={};actual={r['supervisor'] for r in rows}
        for name in actual:
            exact=normalized(name);first=exact.split()[0] if exact.split() else ''
            matches=[group for group,names in configuration.items() if any(normalized(n)==exact or normalized(n)==first and sum(normalized(a).split()[:1]==[first] for a in actual)==1 for n in names)]
            if len(matches)>1: raise ValueError('Supervisor asignado a más de un grupo: '+name)
            aliases[name]=matches[0] if matches else name
        result=defaultdict(list)
        for row in rows: result[aliases[row['supervisor']]].append(row)
        return dict(result)

    @staticmethod
    def supervised_candidates(dataset,path):
        # Stored labels are suggestions, never ground truth or independent validation.
        with Path(path).open('w',encoding='utf-8') as f:
            for r in dataset['calls']:
                f.write(json.dumps({'call_key':r['call_key'],'evaluation_id':r['evaluation_id'],
                    'suggestion':r['classification'],'ground_truth':None,'human_confirmation':None,
                    'training_eligible':False,'inspection_history':'UNKNOWN_NOT_INDEPENDENT'},ensure_ascii=False)+'\n')


def historical_metrics(dataset,call_keys):
    """Descriptive saved snapshots: no automatic attribution to staff performance."""
    rows=[];by_source=defaultdict(list)
    for row in dataset['evaluations']:
        if row['call_key'] in call_keys:by_source[row['source_hash']].append(row)
    for source in sorted(dataset['sources'],key=lambda s:(s['updated'] is not None,s['updated'] or 0,s['sha256'])):
        unique,_,_=collapse(by_source.get(source['sha256'],[]))
        if unique:
            rows.append({'source':source['name'],'version':source['version'],'timestamp':source['updated'],
                'metrics':metrics(unique),'cohort_sha256':hashlib.sha256(repr(sorted(r['call_key'] for r in unique)).encode()).hexdigest(),
                'evaluation_dates_available':all(r['evaluation_time_basis']=='ANALYSIS_TIMESTAMP' for r in unique),
                'verified_performance_trend':False})
    return rows


def _evaluation_groups(evaluations):
    # Recompute contextual flags without mutating input files or losing history.
    grouped=defaultdict(list)
    for r in evaluations:grouped[r['identity'] or ('unverified',r['evaluation_id'])].append(r)
    for group in grouped.values():
        calls,history,_=collapse(group)
        if history:yield [history[0]['before']]+[h['after'] for h in history]
        else:yield calls
