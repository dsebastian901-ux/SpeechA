"""Reproduce integration defects on contract fixtures, NOT real call accuracy."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def cases():
    return [('missing_outcome',{}),
            ('unresolved_negotiation',{'negotiation_validation':{'valid':False,'review_required':True,'reasons':['fecha pendiente']}}),
            ('privacy_learned_only',{}),
            ('arco_pending',{'arco_validation':{'applies':True,'valid':False}}),
            ('call_end_pending',{'call_end_validation':{'review_required':True}}),
            ('invalidating_penalty',{'penalties':[{'id':'PEN003','invalidates':True}]}),
            ('bad_source',{})]


def run(root, system):
    product=root/'proyecto/MRS_Speech_Analytics_v3.6.19_Revision'
    inc=root/'validacion/r75-inteligencia-conversacional-20261213/especializado/incremental'
    sys.path[:0]=[str(product),str(inc)]
    from app.services.analytics_service import AnalyticsService as A
    text='¿Puede pagar mañana? No tengo fecha para pagar.'
    events=[{'index':0,'fields':{'actor':'GESTOR','accion':'OFERTA'},'coherent':True,
             'evidence':{'start':0,'end':20,'quote':text[:20]}},
            {'index':1,'fields':{'actor':'TITULAR','accion':'TENTATIVA'},'coherent':True,
             'evidence':{'start':21,'end':len(text),'quote':text[21:]}}]
    resolution={'evidence':[0,1],'conflict':False,'firm_blockers':[]}
    rows=[]
    for name,extra in cases():
        meta={'shared_classification':{'clasificacion':'REVISAR','score':90},
            'quality_contact_type':'TITULAR',
            'status_validation':{'valid':False,'evidence_method':'SIN_EVIDENCIA','reasons':['sin estatus']},
            'negotiation_validation':{'valid':True,'review_required':False},**copy.deepcopy(extra)}
        meta['shared_classification']=A.shared_quality_decision(meta,90,duration_seconds=120)
        trace={'source':hashlib.sha256(text.encode()).hexdigest(),
               'events':events,'model':'contract-fixture-not-inference',
               'privacy':{'possible_disclosures':[]}}
        if name=='privacy_learned_only':
            trace['privacy']['possible_disclosures']=[{'event':0,'state':'POSIBLE_DIVULGACION_DEL_GESTOR'}]
        if name=='bad_source':trace['source']='wrong-source'
        if system=='r78':
            from app.services.learned_quality import integrate
            from types import SimpleNamespace
            t=SimpleNamespace(text=text,segments=[],duration_seconds=120)
            combined,d,audit=integrate(meta,90,t,trace,resolution,None,
                'NO DEFINE FECHA DE PAGO','TITULAR','TENTATIVO')
        elif system=='r77':
            from integracion_calidad import learned_metadata
            combined,audit=learned_metadata(meta,resolution,None,
                'NO DEFINE FECHA DE PAGO','TITULAR','TENTATIVO')
            d=A.shared_quality_decision(combined,90,duration_seconds=120)
        else:
            # Exercise the actual frozen r76 decision on injected contract
            # observations. This bypasses learned inference by design and is
            # explicitly not reported as accuracy on conversations.
            import integral
            from unittest.mock import patch
            tr={**trace,'memory':{'plans':[],'active':None,'closing':'SIN_ACUERDO'}}
            with patch.object(integral,'resolve',return_value={**resolution,'role':'TITULAR','intent':'TENTATIVO'}):
                actual=integral.decision(tr,meta,{},120,{'role':'TITULAR','score':90})
            d={**meta['shared_classification'],'clasificacion':actual['quality']}
        rows.append({'case':name,'quality':d['clasificacion'],
                     'codes':[f['code'] for f in d.get('decision_findings') or []
                              if f.get('severity') in ('REVIEW','CRITICAL')]})
    print(json.dumps(rows))


def main():
    p=argparse.ArgumentParser();p.add_argument('--worker',choices=['r76','r77','r78'])
    p.add_argument('--root',type=Path);p.add_argument('--r76',type=Path);p.add_argument('--r77',type=Path)
    p.add_argument('--r78',type=Path);p.add_argument('--output',type=Path)
    a=p.parse_args()
    if a.worker:run(a.root,a.worker);return
    data={'scope':'INTEGRATION_CONTRACT_FIXTURES_NOT_MODEL_INFERENCE',
          'real_calls_evaluated':0,'human_accuracy_measured':False,'systems':{}}
    for s in ('r76','r77','r78'):
        result=subprocess.check_output([sys.executable,str(Path(__file__).resolve()),
            '--worker',s,'--root',str(getattr(a,s))],text=True)
        data['systems'][s]=json.loads(result)
    with a.output.open('x') as f:json.dump(data,f,indent=2)
    from openpyxl import Workbook
    book=Workbook();sheet=book.active;sheet.title='Contratos_no_inferencia'
    sheet.append(['escenario','r76','r77','r78'])
    keyed={s:{r['case']:r['quality'] for r in rows} for s,rows in data['systems'].items()}
    for name in keyed['r78']:sheet.append([name]+[keyed[s][name] for s in ('r76','r77','r78')])
    sheet=book.create_sheet('Alcance');sheet.append(['llamadas_reales_evaluadas',0])
    sheet.append(['exactitud_humana_medida',False])
    destination=a.output.with_suffix('.xlsx')
    if destination.exists():raise FileExistsError(destination)
    book.save(destination)
    print(json.dumps(data,indent=2))
if __name__=='__main__':main()
