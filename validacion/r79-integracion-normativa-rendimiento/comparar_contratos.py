"""Reproducible three-revision normative smoke comparison. Synthetic, no models/ASR."""
from pathlib import Path
import argparse,json,os,subprocess,sys
ROOT=Path(__file__).resolve().parents[2]
PREFIX='proyecto/MRS_Speech_Analytics_v3.6.19_Revision/'
CASES={
 'offer_only':'Gestor: ¿Me comunico con Juan Pérez? Titular: Sí, él habla. Gestor: Le propongo pagar 500 pesos mañana.',
 'firm':'Gestor: ¿Me comunico con Juan Pérez? Titular: Sí, él habla. Titular: Me comprometo a pagar 500 pesos mañana.',
 'refusal':'Gestor: ¿Me comunico con Juan Pérez? Titular: Sí, él habla. Gestor: ¿Puede pagar 500 pesos mañana? Titular: No voy a pagar.',
 'conditional':'Gestor: ¿Puede pagar 500 pesos mañana? Titular: Si consigo dinero podría pagar.',
 'installments':'Gestor: ¿Me comunico con Juan Pérez? Titular: Sí, él habla. Titular: Me comprometo a pagar 500 hoy y 500 mañana.',
 'prior_payment':'Gestor: ¿Me comunico con Juan Pérez? Titular: Sí, él habla. Titular: Ya pagué 500 pesos ayer.',
 'bank_clarification':'Titular: No estoy de acuerdo con los montos, tengo una aclaración en el banco.',
 'unknown':'Gestor: ¿Conoce a Juan Pérez? Tercero: No lo conozco, este número es mío.',
 'disclosure':'Tercero: Soy su hermana. Gestor: Tiene una deuda de 500 pesos.',
 'recipient_information':'Tercero: Soy su hermana. Tercero: Yo pagué 500 pesos ayer.',
 'recado':'Tercero: Soy su hermana. Gestor: ¿Le puedo dejar un recado para Juan? Tercero: Sí, dígame el mensaje.',
 'refused_message':'Tercero: Soy su hermana. Gestor: ¿Le puedo dejar un recado? Tercero: No voy a tomar ningún recado.',
 'home_warning':'Gestor: ¿Me comunico con Juan Pérez? Titular: Sí, él habla. Gestor: Iremos a su domicilio para cobrar.',
}


def worker(cases):
    from app.services.analytics_service import AnalyticsService as A
    from app.models.transcriptions import TranscriptionModel as T
    rows=[]
    for name,text in cases.items():
        for mode in ('WITHOUT_EXCEL','FINANCIAL_CONTEXT_NO_EXCEL_LABEL'):
            context={} if mode=='WITHOUT_EXCEL' else {'fecha':'2026-12-01','fecha_asignacion':'2026-12-01','asignacion':'1PV','vencimiento':'2026-12-10','pago_minimo':500}
            t=T('SYNTHETIC_CONTRACT.wav','',text,duration_seconds=120,segments=[{'text':text,'start':0.,'end':120.}])
            a=A.analyze_transcription(t,context,_apply_local_learning=False)
            m=a.metadata;rows.append({'case':name,'mode':mode,'score':a.compliance_score,
                'quality':m['shared_classification']['clasificacion'],
                'status':m['status_validation'].get('detected_status'),
                'penalty_ids':[p['id'] for p in m.get('penalties') or []],
                'blocking_codes':[f['code'] for f in m['shared_classification'].get('decision_findings') or [] if f.get('severity') in ('REVIEW','CRITICAL')]})
    print(json.dumps(rows,ensure_ascii=False))


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--revision',default='HEAD');a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    git=lambda *args:subprocess.check_output(['git',*args],cwd=ROOT)
    revisions={'r77':'0eef59c3c77c9a94691add8e0dbee43efcadf4aa','r78':'6ce4effe19b7c847233ccdc80b0bab8f03fcb85e','r79':git('rev-parse',a.revision).decode().strip()};results={}
    for version,rev in revisions.items():
        dest=out/version;dest.mkdir();app=dest/'engine';app.mkdir()
        for name in git('ls-tree','-r','--name-only',rev,'--',PREFIX+'app').decode().splitlines():
            if Path(name).suffix in ('.py','.json','.yaml','.yml') and '/resources/models/' not in name:
                target=app/name[len(PREFIX):];target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(git('show',rev+':'+name))
        script=dest/'worker.py';script.write_text('import sys\nsys.path.insert(0,'+repr(str(app))+')\n'+Path(__file__).read_text().split('def main():')[0]+'\nworker(CASES)\n')
        env=dict(os.environ,MRS_DATA_DIR=str(dest/'profile'),HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',PYTHONDONTWRITEBYTECODE='1')
        for name in ('MRS_CONVERSATIONAL_MODELS','MRS_R76_PRIVADO'):env.pop(name,None)
        proc=subprocess.run([sys.executable,'-I','-B',str(script)],capture_output=True,text=True,env=env)
        if proc.returncode:raise RuntimeError(proc.stderr[-2000:])
        results[version]=json.loads(proc.stdout)
    report={'scope':'SYNTHETIC_NORMATIVE_CONTRACTS_NOT_PILOT_OR_MODEL_ACCURACY','models_executed':False,'asr_executed':False,
        'revisions':revisions,'cases_per_version':len(results['r79']),'results':results,
        'r79_matches_r78_without_new_learned_observations':results['r79']==results['r78'],
        'human_accuracy_validated':False,'operational_closure':False}
    (out/'COMPARATIVO_CONTRATOS.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps({k:v for k,v in report.items() if k!='results'},indent=2))
if __name__=='__main__':main()
