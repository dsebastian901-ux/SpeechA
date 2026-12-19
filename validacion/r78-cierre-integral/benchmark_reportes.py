"""Synthetic report I/O benchmark; no real audio, inference or model evaluation."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from datetime import datetime,timedelta,timezone

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'proyecto/MRS_Speech_Analytics_v3.6.19_Revision'))


def run(directory,count=12000,checkpoints=1):
    from app.services.historical_report_service import HistoricalReportService as H,metrics,historical_metrics
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=False)
    if not 1<=checkpoints<=count or count%checkpoints:raise ValueError('count debe ser divisible entre checkpoints')
    paths=[];per_checkpoint=count//checkpoints
    for index in range(checkpoints):
        path=directory/f'checkpoint_SINTETICO_{index:04d}.json';paths.append(path)
        with path.open('w',encoding='utf-8') as f:
            moment=(datetime(2026,12,21,tzinfo=timezone.utc)+timedelta(hours=index)).isoformat()
            f.write('{"version":"SYNTHETIC_NOT_REAL_CALLS","updated_at":'+json.dumps(moment)+',"items":[')
            for i in range(per_checkpoint):
                if i:f.write(',')
                json.dump({'relation':{'id_llamada':f'SYNTHETIC-{i}','archivo_original':f'synthetic-{i}.wav',
                    'gestor':'DEMO','supervisor':'DEMO','fecha':'2026-12-20'},
                    'result':{'texto':'Texto sintético de prueba. '*520},'status':'completado',
                    'classification':{'clasificacion':'REVISAR'},'compliance_score':100},f)
            f.write(']}')
    progress=[];start=time.perf_counter();data=H.load(paths,progress=lambda *p:progress.append(p));elapsed=time.perf_counter()-start
    start=time.perf_counter();timeline=historical_metrics(data,{r['call_key'] for r in data['calls']});trend_seconds=time.perf_counter()-start
    result={'synthetic':True,'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'bytes':sum(p.stat().st_size for p in paths),'checkpoints':len(paths),'historical_snapshots':len(timeline),'historical_metrics_seconds':trend_seconds,'unique_calls':len(data['calls']),'evaluations':len(data['evaluations']),
        'seconds':elapsed,'progress_events':len(progress),'average_excludes_review':metrics(data['calls'])['quality_average'] is None,
        'inference_or_regrading_performed':False,'audio_throughput_validated':False}
    try:
        import resource
        result['max_rss_kib']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    except ImportError:result['max_rss_kib']=None
    (directory/'RESULTADO.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--count',type=int,default=12000);p.add_argument('--checkpoints',type=int,default=1)
    a=p.parse_args()
    if not 1<=a.count<=100000:p.error('count debe ser 1..100000')
    print(json.dumps(run(a.output,a.count,a.checkpoints),indent=2))
