"""Synthetic exercise of the actual Reports view. Never client/model evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'proyecto/MRS_Speech_Analytics_v3.6.19_Revision'))


def run(output,screen=False):
    from app.services.historical_report_service import HistoricalReportService as H,metrics
    from app.services.historical_report_exports import generate
    output=Path(output).resolve()
    if output.is_relative_to(ROOT):raise ValueError('Use una carpeta privada fuera del repositorio')
    output.mkdir(parents=True,exist_ok=False);paths=[]
    reasons=['Evidencia acústica insuficiente','Segunda escucha sin resolución','Tercera escucha sin resolución','Interlocutor no acreditado',
        'Contradicción entre transcripciones','Aceptación de pago no confirmada','CONVENIO vs NO DEFINE','Diferencias entre audio, Excel y nota',
        'Fecha fuera del plazo autorizado','Posible hostilidad','Riesgo de privacidad','Control normativo pendiente','Error de inferencia ONNX','Otra causa sintética registrada']
    for version,day in [('r77','2026-12-20T12:00:00Z'),('r78','2026-12-21T12:00:00Z')]:
        items=[]
        for i in range(32):
            label='REVISAR' if i<14 else ['APROBADO','FALLA_GRAVE','FALLA_MINIMA','APROBADO_ETIQUETA_CORREGIDA','NO_APROBADO','ERROR'][i%6]
            if version=='r77' and label=='APROBADO_ETIQUETA_CORREGIDA':label='REVISAR'
            text='EVIDENCIA SINTÉTICA; no corresponde a una llamada real.'
            meta={'engine_revision':version,'status_validation':{'matches':i%3!=0,'detected_status':'NO DEFINE FECHA DE PAGO','evidence':[{'quote':text,'start':4,'end':6}]}}
            if label=='REVISAR':meta['shared_classification']={'clasificacion':label,'decision_findings':[{'code':f'DEMO_{i:02}','severity':'REVIEW','reasons':[reasons[i%14]],'evidence':[{'quote':text,'start':4,'end':6}]}]}
            if label=='FALLA_GRAVE':meta['critical_failures']=[{'id':'PEN005','invalidates':True,'category':'Negociación fuera del plazo','reason':'Hallazgo DEMO automático; sin auditoría'}]
            if i%4==0:meta['treatment_validation']={'offensive_language_detected':False}
            row={'relation':{'id_llamada':f'DEMO-{i:03}','archivo_original':f'DEMO-{i:03}.wav','fecha':'2026-12-19',
                'gestor':f'Gestor DEMO {i%16+1:02}','supervisor':['Lucía','Daniela','Jovany','Isabel'][i%4],'mora':f'{i%3+1} PV','estatus_grabacion':'NO DEFINE FECHA DE PAGO'},
                'classification':{'clasificacion':label,'motivo':'DEMOSTRACIÓN SINTÉTICA; no audio real.'},'analytics_metadata':meta,
                'analytics':{'analysis_date':day},'compliance_score':80+i%5*5,'status':'completado','result':{'texto':text}}
            items.append(row)
        p=output/f'batch_checkpoint_DEMO_{version}.json';p.write_text(json.dumps({'items':items,'version':version,'updated_at':day},ensure_ascii=False),encoding='utf-8');paths.append(p)
    hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    dataset=H.load(paths+[paths[0]]);exports=generate(dataset,output/'exportaciones')
    from openpyxl import load_workbook
    from pptx import Presentation
    from docx import Document
    verified=[]
    for raw in exports['files']:
        p=Path(raw)
        if p.suffix=='.xlsx':
            wb=load_workbook(p,read_only=True);verified.append({'file':p.name,'sheets':len(wb.sheetnames),'opened':True});wb.close()
        elif p.suffix=='.pptx':
            prs=Presentation(p);assert not any('whisper' in shape.text.casefold() for slide in prs.slides for shape in slide.shapes if shape.has_text_frame)
            verified.append({'file':p.name,'slides':len(prs.slides),'opened':True})
        elif p.suffix=='.docx':verified.append({'file':p.name,'paragraphs':len(Document(p).paragraphs),'opened':True})
        elif p.suffix=='.pdf':
            info=subprocess.check_output(['pdfinfo',str(p)],text=True);assert 'Pages:           1' in info
            verified.append({'file':p.name,'pages':1,'opened':True})
    if screen:
        import customtkinter as ctk
        from PIL import ImageGrab
        from app.ui.views.reports_view import ReportsView
        ctk.set_appearance_mode('light');window=ctk.CTk();window.geometry('1900x1040+0+0')
        window.title('MRS r78 · DEMO SINTÉTICA · Linux, no aceptación Windows 11')
        ctk.CTkLabel(window,text='DEMOSTRACIÓN SINTÉTICA · Linux · Sin audios/modelos · No aceptación física Windows 11',text_color='#9a3412').pack(fill='x')
        view=ReportsView(window);view.pack(fill='both',expand=True);window.update();panel=view.historical_panel;panel.load_dataset(dataset)
        def settle():
            for _ in range(15):window.update();time.sleep(.035)
        def shot(name):
            settle();ImageGrab.grab(bbox=(0,0,window.winfo_width(),window.winfo_height())).save(output/(name+'.png'))
        try:
            shot('01_resumen_1920')
            for index,name in enumerate(('General','Supervisores','Gestores','Dictaminación','Histórico','REVISAR','Graves','Cobertura','Fuentes'),2):
                panel.set_section(name);settle()
                # This is the production scrollable frame, not a mock screenshot.
                panel.body._parent_canvas.yview_moveto(panel.content_frame.winfo_y()/max(1,panel.body.winfo_height()));shot(f'{index:02}_{name}')
            panel.toggle_groups();settle();panel.body._parent_canvas.yview_moveto(panel.groups_editor.winfo_y()/max(1,panel.body.winfo_height()));shot('11_grupos_visuales')
            panel.toggle_groups();window.geometry('1340x730+0+0');panel.body._parent_canvas.yview_moveto(0);shot('12_resumen_1366')
            panel.set_section('Gestores');settle();panel.body._parent_canvas.yview_moveto(panel.content_frame.winfo_y()/max(1,panel.body.winfo_height()));shot('13_gestores_1366')
            window.geometry('1900x1040+0+0')
            for section,name in [('Graves','14_detalle_grave'),('Histórico','15_detalle_historico')]:
                panel.set_section(section);settle();tree=panel.tables[section]
                tree.selection_set(tree.get_children()[0]);tree.event_generate('<<TreeviewSelect>>');settle()
                panel.body._parent_canvas.yview_moveto(1.0);shot(name)
        finally:window.destroy()
    assert hashes=={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    result={'synthetic':True,'models_executed':False,'audio_executed':False,'native_windows_acceptance':False,
        'source_unchanged':True,'duplicate_files_omitted':dataset['duplicate_checkpoints'],'unique_calls':len(dataset['calls']),
        'evaluations':len(dataset['evaluations']),'metrics':metrics(dataset['calls']),'exports_opened':verified,'screenshots':screen}
    (output/'EVIDENCIA_DEMO.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--screenshots',action='store_true');a=p.parse_args()
    print(json.dumps(run(a.output,a.screenshots),ensure_ascii=False,indent=2))
