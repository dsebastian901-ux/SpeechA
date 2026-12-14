"""Freeze a genuinely unused cohort and compare binary category observations.

References are stored separately from model inputs; null means unadjudicated or
unsupported, never a negative. Reports contain counts, not customer information.
"""
import argparse
from collections import Counter
from pathlib import Path
from hechos import HERE, digest, json, require, rows, save, sha
from aprendizaje_real import private_destination
from lectura_corpus import load
from app.conversation_core.datasets import normalized, split_groups

CATEGORIES=('convenios','reestructuras','parcialidades','pagos_condicionados','negativas',
            'recados_aceptados','recados_rechazados','desconocimiento_titular','divulgacion',
            'cambios_interlocutor','cierre_llamada','fallas_graves','aprobado','requiere_revision')
HISTORY=('batch.jsonl','second.jsonl','third.jsonl','resolucion/test.jsonl',
         'resolucion/check.jsonl','resolucion/segunda/test.jsonl',
         'resolucion/tercera/test.jsonl','resolucion/cuarta/test.jsonl')


def file_hash(p):
    import hashlib
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def freeze(corpus, original, out, count=100, *, models=None, previous=None, candidate=None):
    private_destination(out)
    require(type(count) is int and count>0,'Cantidad inválida')
    paths=[corpus/p for p in HISTORY]+[original/(p+'.jsonl') for p in ('train','dev','test','excluded')]
    paths += [corpus/(p+'.jsonl') for p in ('DEVELOPMENT','VALIDATION')]
    # Missing history is a blocker, not evidence that a conversation is unused.
    require(all(p.is_file() for p in paths),'Falta historial de inspección; no se puede acreditar independencia')
    require(all(len(list(rows(original/(name+'.jsonl'))))==n for name,n in
                [('train',311),('dev',86),('test',30),('excluded',69)]),'Histórico original incompleto')
    require(all(len(list(rows(corpus/name)))==n for name,n in
                [('resolucion/test.jsonl',39),('resolucion/segunda/test.jsonl',20),
                 ('resolucion/tercera/test.jsonl',24),('resolucion/cuarta/test.jsonl',24)]),
            'Las cuatro reservas previas están incompletas')
    require(all(p is not None for p in (models,previous,candidate)),'Faltan modelos que congelar')
    model_paths=[]
    for version in (previous,candidate):
        meta=json.loads((version/'version.json').read_text())
        for name in ('hechos.int8.onnx','estado.npz','registro.json'):
            require(file_hash(version/name)==meta[name],'Modelo alterado')
            model_paths.append(version/name)
        model_paths.extend([version/'version.json',version/'privacy/hechos.int8.onnx'])
    encoder=json.loads((HERE.parents[1]/'hibrido/manifest.json').read_text())['mini']
    for name,expected in encoder['files'].items():
        path=models/'mini'/Path(name).name
        require(file_hash(path)==expected,'Codificador alterado')
        model_paths.append(path)
    history=[dict(text=r['text'],**{k:r[k] for k in ('call_id','audio_sha256') if k in r})
             for p in paths for r in rows(p)]
    reserved=load(corpus,'RESERVED_TEST')
    # Reuse the original near-duplicate grouping, including call/audio identity
    # where available. No lexical selection of convenient positive cases.
    groups=split_groups(history+reserved)
    seen={g['group_sha256'] for g in groups[:len(history)]}
    sizes=Counter(g['group_sha256'] for g in groups[len(history):])
    chosen=[reserved[g['record']-len(history)] for g in groups[len(history):]
            if g['group_sha256'] not in seen and sizes[g['group_sha256']]==1]
    chosen=sorted(chosen,key=lambda r:sha('r75-next-independent:'+r['key']))[:count]
    require(len(chosen)==count,'Reserva independiente insuficiente')
    out.mkdir(mode=0o700)
    save(out/'inputs.jsonl',[dict(key=r['key'],text=r['text']) for r in chosen])
    code=[*HERE.glob('*.py'),*(HERE.parents[3]/'proyecto/MRS_Speech_Analytics_v3.6.19_Revision/app').rglob('*.py')]
    manifest=dict(calls=count,inputs=file_hash(out/'inputs.jsonl'),
        keys=[r['key'] for r in chosen],history=[dict(name=str(p),sha256=file_hash(p)) for p in paths],
        models={str(p.resolve()):file_hash(p) for p in model_paths},
        code={str(p.relative_to(HERE.parents[3])):file_hash(p) for p in sorted(code)},
        independence_limit='Extreme ASR variants without stable call/audio identity may evade text similarity',
        inference_executed=False)
    (out/'freeze.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')
    return dict(calls=count,excluded_groups=len(seen),inference_executed=False)


def confusion(truth, prediction):
    require(len(truth)==len(prediction),'Longitudes distintas')
    counts=Counter(tp=0,tn=0,fp=0,fn=0,unadjudicated=0,unsupported=0)
    for a,b in zip(truth,prediction,strict=True):
        require(a is None or type(a) is bool,'Referencia no booleana')
        require(b is None or type(b) is bool,'Predicción no booleana')
        if a is None:
            counts['unadjudicated']+=1
        elif b is None:
            counts['unsupported']+=1
        else:
            counts['tp' if a and b else 'fn' if a else 'fp' if b else 'tn']+=1
    tp,tn,fp,fn=(counts[k] for k in ('tp','tn','fp','fn'))
    n=tp+tn+fp+fn
    return dict(counts,precision=tp/(tp+fp) if tp+fp else None,
                sensitivity=tp/(tp+fn) if tp+fn else None,
                accuracy=(tp+tn)/n if n else None,evaluated=n,
                positive_evidence=tp>0)


def indexed(path, keys):
    items=list(rows(path))
    require(all(set(r)<= {'key','categories','seconds','peak_mib','error','origin','human_verified'} for r in items),
            'Esquema de evaluación no autorizado')
    result={r['key']:r for r in items}
    require(len(result)==len(items) and set(result)==set(keys),'Entradas ausentes, repetidas o ajenas a la reserva')
    for r in items:
        require(set(r['categories'])<=set(CATEGORIES),'Categoría desconocida')
    return result


def seal(frozen,reference,r74,previous,candidate):
    """Fix references and empty prediction destinations before the three runs."""
    spec=json.loads((frozen/'freeze.json').read_text())
    require(file_hash(frozen/'inputs.jsonl')==spec['inputs'],'Entradas alteradas')
    refs=indexed(reference,spec['keys'])
    for r in refs.values():
        require(r.get('origin') in {'BLIND_TEXT_HYPOTHESIS','HUMAN_CONFIRMED'} and
                type(r.get('human_verified')) is bool and
                r['human_verified']==(r['origin']=='HUMAN_CONFIRMED'),'Procedencia de referencia no declarada')
        for value in r['categories'].values():
            require(value is None or type(value) is bool,'Referencia inválida')
    paths=[r74.resolve(),previous.resolve(),candidate.resolve()]
    require(len(set(paths))==3 and all(not p.exists() for p in paths),'Las predicciones deben ser posteriores a las referencias')
    payload=dict(references=file_hash(reference),inputs=spec['inputs'],
                 destinations=list(map(str,paths)),inference_executed=False)
    with (frozen/'references_sealed.json').open('x',encoding='utf8') as f:
        json.dump(payload,f,indent=2)
    return dict(references=len(refs),inference_executed=False)


def project(frozen,source,out):
    """Project real lote_integral traces, never inspect references or transcripts.

    Categories absent from a historical model stay unsupported. In particular,
    financial slot storage does not by itself demonstrate restructuring or an
    accepted installment agreement, and a final courtesy does not prove closure.
    """
    spec=json.loads((frozen/'freeze.json').read_text())
    sealed=json.loads((frozen/'references_sealed.json').read_text())
    require(file_hash(frozen/'inputs.jsonl')==spec['inputs'],'Entradas alteradas')
    require(str(out.resolve()) in sealed['destinations'] and not out.exists(),'Destino no congelado o existente')
    mapping={sha(r['text']):r['key'] for r in rows(frozen/'inputs.jsonl')}
    summary=json.loads((source/'resumen.json').read_text())
    records=[]
    for row in rows(source/'trazas.jsonl'):
        require(row['source'] in mapping,'Traza ajena a la muestra congelada')
        result=row['output']['result']
        trace=row['output'].get('trace',{})
        intent=result.get('intent')
        quality=result.get('quality')
        categories=dict.fromkeys(CATEGORIES)
        categories['convenios']=result.get('firm')
        if intent is not None:
            categories.update(negativas=intent=='RECHAZO',recados_aceptados=intent=='RECADO',
                recados_rechazados=intent=='NORECADO',desconocimiento_titular=intent=='DESCONOCE')
        if quality and quality!='ERROR':
            categories.update(aprobado=quality.startswith('APROBADO'),requiere_revision=quality=='REVISAR',
                              fallas_graves=quality=='FALLA_GRAVE')
        if 'privacy' in trace:
            # Alert detection, not a confirmed PEN003 violation.
            categories['divulgacion']=bool(trace['privacy']['possible_disclosures'])
        if trace.get('events'):
            events=trace['events']
            categories['pagos_condicionados']=any(e['coherent'] and
                e['fields']['accion']=='TENTATIVA' and e['fields']['condicion']=='CONDICIONAL' for e in events)
            categories['cambios_interlocutor']=any(e['coherent'] and
                e['fields']['accion']=='TRANSFERENCIA' and not e.get('question') for e in events)
        records.append(dict(key=mapping[row['source']],categories=categories,
                            seconds=row['seconds'],peak_mib=summary['peak_mib'],error=quality=='ERROR'))
    require(len(records)==len(mapping) and {r['key'] for r in records}==set(spec['keys']),
            'Trazas incompletas o repetidas')
    save(out,records)
    return dict(calls=len(records),source_sha256=file_hash(source/'trazas.jsonl'),
                accuracy_evaluated=False)


def compare(frozen, reference, r74, previous, candidate):
    spec=json.loads((frozen/'freeze.json').read_text())
    sealed=json.loads((frozen/'references_sealed.json').read_text())
    require(sealed['references']==file_hash(reference) and sealed['inputs']==spec['inputs'],
            'Referencias modificadas después de la congelación')
    require(sealed['destinations']==[str(p.resolve()) for p in (r74,previous,candidate)],'Motores o destinos distintos')
    for name,expected in spec['code'].items():
        require(file_hash(HERE.parents[3]/name)==expected,'Código distinto del congelado: '+name)
    for name,expected in spec.get('models',{}).items():
        require(file_hash(Path(name))==expected,'Pesos distintos de los congelados')
    require(file_hash(frozen/'inputs.jsonl')==spec['inputs'],'Entradas alteradas')
    inputs=list(rows(frozen/'inputs.jsonl'))
    keys=[r['key'] for r in inputs]
    require(keys==spec['keys'] and all(sha(normalized(r['text']))==r['key'] for r in inputs),'Fuentes alteradas')
    refs=indexed(reference,keys)
    report={}
    for arm,path in [('r74',r74),('r75_anterior',previous),('candidato',candidate)]:
        predictions=indexed(path,keys)
        metrics={c:confusion([refs[k]['categories'].get(c) for k in keys],
                            [predictions[k]['categories'].get(c) for k in keys]) for c in CATEGORIES}
        times=[r.get('seconds') for r in predictions.values()]
        memory=[r.get('peak_mib') for r in predictions.values()]
        require(all(v is None or type(v) in (int,float) and v>=0 for v in times+memory), 'Medición inválida')
        report[arm]=dict(categories=metrics,
            convenios_omitidos=metrics['convenios']['fn'],compromisos_falsos=metrics['convenios']['fp'],
            fallas_graves_omitidas=metrics['fallas_graves']['fn'],falsos_aprobados=metrics['aprobado']['fp'],
            revisar_innecesarios=metrics['requiere_revision']['fp'],
            errors=sum(bool(r.get('error')) for r in predictions.values()),
            seconds=sum(times) if all(v is not None for v in times) else None,
            peak_mib=max(memory) if all(v is not None for v in memory) else None,
            files=digest([spec['inputs'],file_hash(reference),file_hash(path)]))
    # Abstaining on all true commitments can never be recorded as an improvement.
    qualified=all(report[a]['categories']['convenios']['positive_evidence'] for a in ('candidato',))
    candidate_metrics=report['candidato']['categories']
    coverage=all(m['evaluated']==len(keys) and not m['unsupported'] for m in candidate_metrics.values())
    better=False
    retained=True
    for arm in ('r74','r75_anterior'):
        for c,m in candidate_metrics.items():
            old=report[arm]['categories'][c]
            retained &= m['evaluated']==old['evaluated'] and m['fp']<=old['fp'] and m['fn']<=old['fn']
            better |= m['evaluated']==old['evaluated'] and (m['fp']<old['fp'] or m['fn']<old['fn'])
    report.update(calls=len(keys),references_sha256=file_hash(reference),
                  reference_origins=Counter(r.get('origin','UNDECLARED') for r in refs.values()),
                  improvement_demonstrated=bool(qualified and coverage and retained and better),
                  automatic_promotion=False)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('freeze')
    for name in ('corpus','original','out'):
        a.add_argument(name,type=Path)
    a.add_argument('--count',type=int,default=100)
    for name in ('models','previous','candidate'):
        a.add_argument('--'+name,type=Path,required=True)
    s=sub.add_parser('seal')
    q=sub.add_parser('project')
    for name in ('frozen','source','out'):
        q.add_argument(name,type=Path)
    b=sub.add_parser('compare')
    for parser in (s,b):
        for name in ('frozen','reference','r74','previous','candidate'):
            parser.add_argument(name,type=Path)
    args=vars(p.parse_args())
    command=args.pop('command')
    print(json.dumps({'freeze':freeze,'seal':seal,'project':project,'compare':compare}[command](**args),indent=2))
