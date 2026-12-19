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
                            consume(item.get('item',item) if key=='rows' else item); count+=1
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


def metrics(rows):
    conclusive=[r for r in rows if r['conclusive'] and _score(r) is not None]
    errors=Counter(e['code'] for r in rows for e in r['errors'])
    return {'calls':len(rows),'conclusive':len(conclusive),
        'quality_average':round(sum(_score(r) for r in conclusive)/len(conclusive),2) if conclusive else None,
        'review':sum(r['classification']=='REVISAR' for r in rows),
        'ambiguous_history':sum(r.get('ambiguous_history',False) for r in rows),
        'technical_errors':sum(r['classification']=='ERROR' or r['processing']=='error' for r in rows),
        'severe':sum(r['severe'] for r in rows),
        'minor':sum(r['classification']=='FALLA_MINIMA' for r in rows),
        'approved_without_label':sum(r['classification']=='APROBADO_SIN_ETIQUETAR' for r in rows),
        'approved_exception':sum(r['classification']=='APROBADO_CON_EXCEPCION' for r in rows),
        'corrected_labels':sum('ETIQUETA_CORREGIDA' in r['classification'] for r in rows),
        'approved':sum(_approved(r['classification']) and not r['severe'] and r['conclusive'] for r in rows),
        'approved_with_critical_conflict':sum(_any_approval(r['classification']) and r['severe'] for r in rows),
        'hostility':sum(any('GROSERIA' in e['code'] or 'HOSTIL' in e['code'] for e in r['errors']) or r['classification']=='APROBADO_CON_EXCEPCION' for r in rows),
        'classifications':dict(Counter(r['classification'] for r in rows)), 'recurrent_errors':dict(errors.most_common())}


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
                    ccc_policy=meta.get('bradescard_policy_validation') or {},saved_review_required=bool((meta.get('shared_classification') or {}).get('review_required') or (item.get('classification') or {}).get('review_required')),version='',verified_improvement=False,ground_truth=None,training_eligible=False,
                    inspection_history='UNKNOWN_NOT_INDEPENDENT',ambiguous_history=False)
                current.append(row)
                if progress and len(current)%100==0: progress(n,len(paths),len(evaluations)+len(current))
            with path.open('r',encoding='utf-8-sig') as f: metadata,count=CheckpointStream(f,cancel).read(consume)
            source.update(updated=_updated(metadata.get('updated_at')),calls=count,
                version=str((metadata.get('reanalysis') or {}).get('engine_revision') or metadata.get('engine_revision') or metadata.get('version') or 'NO DOCUMENTADA'))
            sources.append(source)
            for row in current:
                row['updated']=row['evaluation_timestamp'] if row['evaluation_timestamp'] is not None else source['updated']
                row['version']=source['version']
                row['evaluation_id']=digest+':'+str(len(evaluations));evaluations.append(row)
                if row['identity'] is None: warnings.append(row['file']+': identidad insuficiente; se conserva sin fusionar')
            if progress: progress(n,len(paths),len(evaluations))
        grouped=defaultdict(list)
        for row in evaluations: grouped[row['identity'] or ('unverified',row['evaluation_id'])].append(row)
        latest=[];history=[]
        for identity,versions in grouped.items():
            versions.sort(key=lambda r:(r['updated'] is not None,r['updated'] or 0,r['evaluation_id']))
            chosen=versions[-1]
            # Unknown timestamps or conflicting equally dated evaluations cannot establish an order.
            signatures={(r['classification'],str(r['score']),r['severe'],r['recorded_status'],r['detected_status']) for r in versions}
            ambiguous=len(versions)>1 and (any(r['updated'] is None for r in versions) or
                sum(r['updated']==chosen['updated'] for r in versions)>1 and len(signatures)>1)
            if ambiguous: warnings.append(chosen['file']+': cronología ambigua; excluida del promedio concluyente')
            for row in versions:
                row['call_key']=hashlib.sha256(repr(identity).encode()).hexdigest()
                row['ambiguous_history']=ambiguous
                row['conclusive']=not ambiguous and not row['saved_review_required'] and not (_any_approval(row['classification']) and row['severe']) and row['classification'] not in {'REVISAR','ERROR','SIN DICTAMEN','SIN_DICTAMEN','SIN_VOZ','SIN_RELACION_EXCEL','PENDIENTE'} and row['processing'] not in {'error','pending','pendiente','procesando','processing'}
            latest.append(chosen)
            for before,after in zip(versions,versions[1:]):
                history.append({'call_key':chosen['call_key'],'file':chosen['file'],
                    'before':before,'after':after,'classification_changed':before['classification']!=after['classification'],
                    'score_changed':before['score']!=after['score'],'chronology_verified':not ambiguous,
                    'verified_improvement':False,'verification':'CAMBIO AUTOMATICO; SIN ADJUDICACION HUMANA'})
        return {'calls':latest,'evaluations':evaluations,'history':history,'sources':sources,'warnings':list(dict.fromkeys(warnings))}

    @staticmethod
    def select(dataset, *, gestor='',supervisor='',mora='',date_from='',date_to=''):
        start,end=_date(date_from),_date(date_to)
        if date_from and start is None or date_to and end is None: raise ValueError('Fecha inválida: dd/mm/aaaa')
        if start and end and start>end: raise ValueError('Periodo invertido')
        return [r for r in dataset['calls'] if (not gestor or r['gestor']==gestor) and
            (not supervisor or r['supervisor']==supervisor) and (not mora or r['mora']==mora) and
            (not start or r['date'] and r['date']>=start) and (not end or r['date'] and r['date']<=end)]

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
    """Each checkpoint is a snapshot, not a new unique call or a verified improvement."""
    rows=[];by_source=defaultdict(dict)
    for row in dataset['evaluations']:
        if row['call_key'] in call_keys:by_source[row['source_hash']][row['call_key']]=row
    for source in sorted(dataset['sources'],key=lambda s:(s['updated'] is not None,s['updated'] or 0,s['sha256'])):
        unique=by_source.get(source['sha256'],{})
        if unique:
            rows.append({'source':source['name'],'version':source['version'],
                'timestamp':source['updated'],'metrics':metrics(list(unique.values()))})
    return rows
