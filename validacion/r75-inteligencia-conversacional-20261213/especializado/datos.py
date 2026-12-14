"""Build a private cohort. No labels or account data in model inputs."""
import gzip
import json
from collections import Counter
from pathlib import Path
import hashlib
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'proyecto/MRS_Speech_Analytics_v3.6.19_Revision'))
from app.conversation_core.datasets import split_groups
from app.services.checkpoint_reanalysis import transcription_with_saved_reviews


def read(files):
    rows=[]
    for p in files:
        with gzip.open(p) as f:
            for item in json.load(f)['items']:
                if not (item.get('result') or {}).get('texto','').strip():
                    continue
                t=transcription_with_saved_reviews(item)
                rel=item.get('relation') or {}
                rows.append(dict(text=t.text,call_id=item['file_name'],external=rel.get('id_llamada'),
                    item=item, transcription=t))
    groups=split_groups(rows)
    if len(groups)!=496 or len({g['group_sha256'] for g in groups})!=496:
        raise ValueError('Unexpected sample')
    pool=sorted((g['group_sha256'],g['record']) for g in groups if g['partition']=='RESERVED_TEST')
    previous=json.loads((HERE.parent/'comparacion/protocolo.json').read_text())['reserved_test']
    used={r[1] for r in previous}
    used.update([k for k,(_,i) in enumerate(pool) if k not in used and len(rows[i]['text'])<=4500][:12])
    reserve=[i for k,(_,i) in enumerate(pool) if k not in used][53:]
    assert len(reserve)==30
    for g in groups:
        i=g['record']
        r=rows[i]
        r['key']=g['group_sha256']
        r['split']={'DEVELOPMENT':'train','VALIDATION':'dev','RESERVED_TEST':'excluded'}[g['partition']]
        if i in reserve:
            r['split']='test'
            r['alias']='T%02d'%(reserve.index(i)+1)
    return rows

MAP={'CONVENIO':'FIRME','NO DEFINE FECHA DE PAGO':'TENTATIVO','NEGATIVA DE PAGO':'RECHAZO',
     'MENSAJE CON TERCERO':'RECADO','MENSAJE CON FAMILIAR':'RECADO','RECADO REF1':'RECADO',
     'MENSAJE EN TRABAJO':'RECADO','NO CONOCEN A DEUDOR':'DESCONOCE'}


def prepare(folder,files):
    rows=read(files)
    if len({r['external'] for r in rows})!=len(rows) or not all(r['external'] for r in rows):
        raise ValueError('Unresolved external ID overlap')
    checks=Counter()
    folder.mkdir(exist_ok=True,mode=0o700)
    for phase in ['train','dev','test','excluded']:
        selected=sorted((r for r in rows if r['split']==phase),key=lambda r:r['key'])
        with (folder/(phase+'.jsonl')).open('w') as f:
            for n,r in enumerate(selected,1):
                i=r['item']
                md=i.get('analytics_metadata') or {}
                manual={k:v for k,v in i.items() if v and ('review' in k or 'confirmation' in k)}
                for k in ['amount_recovery_validation','financial_validation','financial_review_validation']:
                    if (md.get(k) or {}).get('human_review_record'):
                        manual[k]=md[k]['human_review_record']
                excel=(i.get('relation') or {}).get('estatus_grabacion')
                historical=(md.get('status_validation') or {}).get('detected_status')
                checks['rows']+=1
                checks['review_records']+=bool(manual)
                checks['excel']+=bool(excel)
                checks['automatic_status']+=bool(historical)
                checks['automatic_quality']+=bool(i.get('classification'))
                checks['manual_rules_metadata']+=bool(md.get('manual_rules'))
                checks['training_proxy']+=phase=='train' and excel in MAP
                record=dict(key=r['key'],split=phase,id=r.get('alias',phase[0].upper()+str(n)),
                    text=r['text'],human_verified=None,review_records=manual,
                    semantic_hypothesis=None,operational_unverified=excel,
                    historical_auto=dict(status=historical,quality=(i.get('classification') or {}).get('clasificacion')),
                    weak_target=MAP.get(excel) if phase=='train' else None)
                print(json.dumps(record,ensure_ascii=False),file=f)
    print(json.dumps(dict(counts=checks,partitions=Counter(r['split'] for r in rows)),indent=2))


if __name__=='__main__':
    prepare(Path(sys.argv[1]),sys.argv[2:])
