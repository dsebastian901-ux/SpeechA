"""Compare saved-report calculations with pre-update r78 using synthetic fixtures."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[2]
PREFIX='proyecto/MRS_Speech_Analytics_v3.6.19_Revision/'
sys.path.insert(0,str(ROOT/PREFIX))

def run(output):
    from app.services.historical_report_service import HistoricalReportService as H,metrics
    output=Path(output).resolve()
    if output.is_relative_to(ROOT):raise ValueError('Use una carpeta fuera del repositorio')
    output.mkdir(parents=True,exist_ok=False)
    raw=subprocess.check_output(['git','show','0c03f6a:'+PREFIX+'app/services/historical_report_service.py'],cwd=ROOT)
    with tempfile.TemporaryDirectory() as tmp:
        old=Path(tmp)/'before.py';old.write_bytes(raw);spec=importlib.util.spec_from_file_location('before',old);before=importlib.util.module_from_spec(spec);spec.loader.exec_module(before)
        items=[]
        for index,(label,score,meta) in enumerate([('APROBADO',80,{}),('FALLA_GRAVE',60,{}),('REVISAR',100,{}),('ERROR',100,{}),
            ('APROBADO',100,{'critical_failures':[{'id':'PEN003','invalidates':True}]}),('APROBADO',90,{'shared_classification':{'clasificacion':'REVISAR'}})]):
            items.append({'relation':{'id_llamada':str(index),'archivo_original':f'DEMO-{index}.wav','fecha':'2026-12-20'},
                'classification':{'clasificacion':label},'compliance_score':score,'analytics_metadata':meta,'analytics':{'analysis_date':'2026-12-21T10:00:00Z'},
                'status':'completado','result':{'texto':'Texto sintético; no audio real.'}})
        path=output/'CHECKPOINT_SINTETICO.json';path.write_text(json.dumps({'items':items,'version':'r78','updated_at':'2026-12-21'}),encoding='utf-8');sha=hashlib.sha256(path.read_bytes()).hexdigest()
        a=before.HistoricalReportService.load([path]);b=H.load([path]);result={'synthetic':True,'models_executed':False,'before_commit':'0c03f6a','before':before.metrics(a['calls']),'after':metrics(b['calls']),
            'stored_results_unchanged':[(r['classification'],r['score']) for r in a['calls']]==[(r['classification'],r['score']) for r in b['calls']],
            'checkpoint_unchanged':sha==hashlib.sha256(path.read_bytes()).hexdigest()}
        assert result['stored_results_unchanged'] and result['checkpoint_unchanged']
    (output/'COMPARATIVO.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();run(a.output)
