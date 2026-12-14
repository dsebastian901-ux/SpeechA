"""Read only extraction and routing. No ASR, ML inference, grade calculation or fitting."""
from inventario import HERE,ROOT,write
from documentales import build
from pathlib import Path
from collections import Counter
import sys,json,hashlib,gzip
INC=HERE.parent/'especializado/incremental'
sys.path[:0]=[str(INC),str(INC.parent)]
from hechos import require,sha,rows,evidence,registry,units
from app.conversation_core.datasets import normalized
from app.services.transcription_services import TranscriptionService
from tools.review_semantic_facts import render

# Manual triage of the already generated proposals. Original slots and keys are unchanged.
FOCUS={
 8:'Atribuir el detalle de mora y comprobar quién escucha antes de valorar divulgación.',
 19:'Identificar a qué responde la afirmación y distinguir al receptor de quien dicta el contacto.',
 17:'Localizar la última respuesta a la oferta y comprobar si queda una condición o retractación.',
 1:'Distinguir la transferencia anterior de una eventual promesa por la diferencia.',
 13:'Separar negación de un pago pasado y aceptación futura. Verificar quién propone la fecha.',
 6:'Distinguir desconocimiento de la persona y duda sobre el origen de la llamada.',
 14:'Comprobar si se acepta retransmitir el mensaje o si cambia quien habla.',
 20:'Distinguir trámite de privacidad, petición de documento y mera cortesía.'
}
SIGNALS={'human_review_record','family_contact_confirmation','recado_acceptance_confirmation',
         'privacy_disclosure_confirmation','home_warning_confirmation','amount_audio_review',
         'financial_audio_review','reviewer','human_verified','human_confirmation','manual_override'}

def collect(obj,found):
    if isinstance(obj,dict):
        for k,v in obj.items():
            if k in SIGNALS and v:found.add(k)
            if isinstance(v,(dict,list)):collect(v,found)
    elif isinstance(obj,list):
        for v in obj:
            if isinstance(v,(dict,list)):collect(v,found)


def store(path,items):
    with path.open('x',encoding='utf8') as f:
        for r in items:print(json.dumps(r,ensure_ascii=False),file=f)


def recover(private,out,files):
    out.mkdir(mode=0o700)
    allrows={}
    counts=Counter()
    train=registry(private)
    for phase,n in [('train',311),('dev',86),('test',30),('excluded',69)]:
        entries=list(rows(private/(phase+'.jsonl')))
        require(len(entries)==n,'Partición incompleta')
        for r in entries:
            key=r['key']
            require(key==sha(normalized(r['text'])) and key not in allrows and r['split']==phase,'Fuente alterada')
            allrows[key]=r
    prior=json.loads((INC/'congelado.json').read_text())
    final=set(prior['inputs'].values())
    require(len(final)==14 and not final.intersection(map(sha,train.values())),'Solapamiento final')
    require(sorted(hashlib.sha256(f.read_bytes()).hexdigest() for f in files)==prior['checkpoints'],'Checkpoints distintos')
    labels=[]
    automatic=[]
    manifest=[]
    unresolved=[]
    used=set()
    for file in files:
        origin=hashlib.sha256(file.read_bytes()).hexdigest()
        with gzip.open(file) as f:items=json.load(f)['items']
        counts['checkpoint_rows']+=len(items)
        for i,item in enumerate(items):
            flags=set()
            collect(item,flags)
            if flags:unresolved.append(dict(checkpoint=origin,position=i,fields=sorted(flags)))
            text=TranscriptionService._normalize_asr_money_display((item.get('result') or {}).get('texto') or '')
            if not text.strip():
                counts['no_text']+=1
                continue
            key=sha(normalized(text))
            r=allrows[key]
            require(key not in used and text==r['text'],'Identidad ambigua')
            used.add(key)
            meta=item.get('analytics_metadata') or {}
            label=(item.get('relation') or {}).get('estatus_grabacion')
            auto=(meta.get('status_validation') or {}).get('detected_status')
            grade=(item.get('classification') or {}).get('clasificacion')
            require(label==r['operational_unverified'] and r['historical_auto']==dict(status=auto,quality=grade),'Histórico distinto')
            require(not r['human_verified'] and not r['review_records'],'Revisión nueva requiere adjudicación')
            counts['manual_rule_lists']+=bool(meta.get('manual_rules'))
            counts['different_strings']+=bool(auto and label and auto!=label)
            counts['auto_status']+=bool(auto)
            counts['auto_quality']+=bool(grade)
            counts['manager_status']+=bool(label)
            source=dict(group=key,partition=r['split'],source_sha256=sha(text),trainable=False)
            manifest.append(dict(**source,checkpoint=origin,item_index=i,final_used=sha(text) in final))
            labels.append(dict(**source,origin='GESTOR_EXCEL',status=label))
            automatic.append(dict(**source,origin='AUTOMATICO_HISTORICO',status=auto,quality=grade))
    require(used==allrows.keys(),'Registro incompleto')
    for name,entries in [('procedencia',manifest),('gestores',labels),('automaticos',automatic),('pendientes_origen',unresolved)]:
        store(out/(name+'.jsonl'),entries)
    counts['with_text']=len(used)
    counts['review_signals']=len(unresolved)
    counts['used_final']=sum(x['final_used'] for x in manifest)
    counts['train_groups']=len(train)
    # Reuse the native validation contract. No inference or mass auto-accept.
    file=private/'eventos/cola-audio.jsonl'
    require(hashlib.sha256(file.read_bytes()).hexdigest()=='65d4ebd30621bb8ec43654467a6e791503dcea80efff492e67ca4868bb46ce3a','Cola distinta')
    queue=list(rows(file))
    source={(r['key'],r['index']):r for r in rows(private/'eventos/activa/hipotesis.jsonl')}
    require(len(queue)==len({r['key'] for r in queue})==20,'Duplicados')
    order=list(FOCUS)+[i for i in range(1,21) if i not in FOCUS]
    ranking=[]
    tasks=[]
    for pos,i in enumerate(order,1):
        r=queue[i-1]
        text=train[r['key']]
        require(sha(text)==r['text_sha256'] and sha(text) not in final,'Partición incorrecta')
        require(r['spans']==[{k:v for k,v in evidence(text,j).items() if k!='index'} for j in range(len(units(text)))],'Contexto alterado')
        if i in FOCUS:r['reasons']=[FOCUS[i]]+r['reasons']
        ranking.append(dict(priority=pos,original=i,stage=1 if i in FOCUS else 2,decisions=len(r['proposals']),
                            reason=FOCUS.get(i,'Continuar con la cola ya seleccionada')))
        for j,p in enumerate(r['proposals']):
            h=source[r['key'],p['index']]
            require(h['fields']==p['fields'] and h['origin']=='MODEL_HYPOTHESIS' and h['training_allowed'] is False
                    and h['evidence']==evidence(text,p['index']) and h['text_sha256']==sha(text),'Hipótesis sin anclaje')
            tasks.append(dict(h,priority=pos,slot=j,stage=1 if i in FOCUS else 2))
    write('prioridad.csv',ranking)
    store(out/'hechos_pendientes.jsonl',tasks)
    store(out/'cola.jsonl',[queue[i-1] for i in order])
    render(out/'cola.jsonl',out/'Validacion.html')
    counts.update(pending=len(tasks),first_calls=len(FOCUS),first_facts=sum(t['stage']==1 for t in tasks),
                  incompatible=sum(not t['coherent'] for t in tasks))
    # There is no attested, bound, unrevoked human target in these exact source files.
    require(not unresolved,'Examinar indicios de auditoría antes de cerrar el inventario')
    store(out/'objetivos_verificados.jsonl',[])
    counts['eligible']=0
    return counts


if __name__=='__main__':
    private,out,*files=map(Path,sys.argv[1:])
    print(json.dumps(dict(documentary=build(),real=recover(private,out,files)),indent=2))
