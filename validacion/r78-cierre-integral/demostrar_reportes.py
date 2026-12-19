"""Reproducible synthetic export/UI verification. No model or client data."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'proyecto/MRS_Speech_Analytics_v3.6.19_Revision'))


def run(directory,screen=False):
    from app.services.historical_report_service import HistoricalReportService as H
    from app.services.historical_report_exports import generate
    directory=Path(directory).resolve()
    if directory.is_relative_to(ROOT):raise ValueError('Use una carpeta fuera del repositorio')
    directory.mkdir(parents=True,exist_ok=False);paths=[]
    for version,day in [('r77','2026-12-21T12:00:00Z'),('r78','2026-12-22T12:00:00Z')]:
        items=[]
        for i in range(16):
            status=['APROBADO','REVISAR','FALLA_GRAVE','APROBADO_ETIQUETA_CORREGIDA','FALLA_MINIMA'][i%5]
            if version=='r77' and i%5==3:status='REVISAR'
            items.append({'relation':{'archivo_original':f'20261220{120000+i}_demo.wav',
                'gestor':f'Gestor DEMO {i%4+1}','supervisor':['Lucía','Daniela','Isabel','Jovany'][i%4],
                'fecha':'2026-12-20','mora':f'{i%3+1} PV','estatus_grabacion':'NO DEFINE FECHA DE PAGO'},
                'classification':{'clasificacion':status,'motivo':'DEMOSTRACIÓN SINTÉTICA; no llamada real.'},
                'compliance_score':60+i%5*10,'status':'completado','result':{'texto':'No es evidencia de inferencia.'}})
        path=directory/f'batch_checkpoint_DEMO_{version}.json'
        path.write_text(json.dumps({'items':items,'updated_at':day,'version':version},ensure_ascii=False),encoding='utf-8');paths.append(path)
    dataset=H.load(paths);exports=generate(dataset,directory/'exportaciones')
    if screen:
        import customtkinter as ctk
        from PIL import ImageGrab
        from app.ui.views.reports_view import ReportsView
        ctk.set_appearance_mode('light');window=ctk.CTk();window.geometry('1560x960+0+0')
        window.title('MRS r78 · Demostración sintética de Reportes')
        ctk.CTkLabel(window,text='DEMOSTRACIÓN SINTÉTICA · No corresponde a resultados de llamadas reales',text_color='#9a3412').pack(fill='x')
        view=ReportsView(window);view.pack(fill='both',expand=True);window.update()
        panel=view.historical_panel;panel.dataset=dataset;panel.refresh()
        try:
            for tab in ('General','Supervisores','Gestores','Histórico'):
                panel.tabs.set(tab)
                if tab=='Histórico':panel.chart_mode.set('Evolución por checkpoint');panel.refresh()
                for _ in range(12):window.update();time.sleep(.04)
                ImageGrab.grab().save(directory/f'Reportes_DEMO_{tab}.png')
        finally:window.destroy()
    result={'synthetic':True,'models_executed':False,'exports':exports,'ui_rendered':screen,
        'native_windows_acceptance':False,'scope':'Saved evaluation report formats, not semantic quality or operational acceptance'}
    (directory/'DEMO.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--screenshots',action='store_true')
    a=p.parse_args();print(json.dumps(run(a.output,a.screenshots),ensure_ascii=False,indent=2))
