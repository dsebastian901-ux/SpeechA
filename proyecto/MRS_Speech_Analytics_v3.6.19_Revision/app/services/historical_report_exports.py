"""Private management exports of saved evaluations; never an acoustic audit."""
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import tempfile
import textwrap

from app.services.consolidated_report_service import ADVICE, _common, _recommendations
from app.services.historical_report_service import HistoricalReportService as H, metrics, historical_metrics, _score


def _font(size=22):
    from PIL import ImageFont
    for path in ('C:/Windows/Fonts/arial.ttf','/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'):
        if Path(path).is_file(): return ImageFont.truetype(path,size)
    return ImageFont.load_default()


def chart(rows,path,title):
    from PIL import Image,ImageDraw
    m=metrics(rows); data=m['classifications']; width=1200;height=max(340,110+len(data)*58)
    image=Image.new('RGB',(width,height),'#f6f8fc'); d=ImageDraw.Draw(image)
    d.text((28,20),title,font=_font(26),fill='#162c4a')
    maximum=max(data.values(),default=1)
    for i,(name,count) in enumerate(sorted(data.items())):
        y=80+i*58;d.text((28,y),name,font=_font(18),fill='#162c4a')
        length=int(500*count/maximum)
        d.rectangle((570,y,570+length,y+30),fill='#b45309' if name=='REVISAR' else '#3069a6')
        d.text((1085,y),str(count),font=_font(21),fill='#162c4a')
    image.save(path)


def _safe(name):
    return re.sub(r'[^\w -]','_',name)[:70] or 'Sin nombre'


def _summary(rows):
    m=metrics(rows)
    return [f"Llamadas únicas: {m['calls']} | Concluyentes con puntaje: {m['conclusive']}",
        f"Calidad promedio concluyente: {m['quality_average'] if m['quality_average'] is not None else 'NO EVALUABLE'}",
        f"REVISAR: {m['review']} | Fallas graves: {m['severe']} | Fallas mínimas: {m['minor']}",
        f"Etiquetas corregidas: {m['corrected_labels']} | Errores técnicos: {m['technical_errors']}",
        'El promedio conserva la rúbrica guardada; REVISAR y cronología ambigua se excluyen.',
        'Los cambios entre versiones no acreditan mejoras sin adjudicación humana.']


def generate(dataset,directory,*,rows=None,groups=None,formats=('xlsx','pptx','docx','pdf'),cancel=None):
    formats=tuple(formats)
    if not formats or set(formats)-{'xlsx','pptx','docx','pdf'}: raise ValueError('Formato de exportación inválido')
    rows=dataset['calls'] if rows is None else rows
    selected={r['call_key'] for r in rows}
    groups=H.groups(rows,groups)
    root=Path(directory);root.mkdir(parents=True,exist_ok=True)
    target=Path(tempfile.mkdtemp(prefix='MRS_r78_Reportes_',dir=root));files=[]
    def check():
        if cancel is not None and cancel.is_set(): raise InterruptedError('Exportación cancelada; carpeta incompleta conservada')
    try:
        check()
        if 'xlsx' in formats:
            from openpyxl import Workbook
            from openpyxl.chart import BarChart,Reference
            from openpyxl.styles import Font,PatternFill
            wb=Workbook();wb.remove(wb.active)
            def sheet(name,headers,values):
                ws=wb.create_sheet(name);ws.append(headers)
                for row in values:
                    # Literal text cannot become a formula when imported from a checkpoint.
                    from app.services.excel_rows import append_literal_row
                    append_literal_row(ws,row)
                ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
                for c in ws[1]:c.font=Font(color='FFFFFF',bold=True);c.fill=PatternFill('solid',fgColor='24476B')
                for col in ws.columns:ws.column_dimensions[col[0].column_letter].width=min(65,max(14,max(len(str(c.value or '')) for c in col)+2))
                return ws
            summary=sheet('General',['Indicador','Valor'],list(metrics(rows).items())[:-2])
            ws=sheet('Dictámenes',['Resultado','Llamadas'],sorted(metrics(rows)['classifications'].items()))
            if ws.max_row>1:
                c=BarChart();c.title='Llamadas únicas por resultado';c.add_data(Reference(ws,min_col=2,min_row=1,max_row=ws.max_row),titles_from_data=True);c.set_categories(Reference(ws,min_col=1,min_row=2,max_row=ws.max_row));summary.add_chart(c,'D2')
            fields=['call_key','file','date','gestor','supervisor','mora','classification','score','conclusive','severe','recorded_status','detected_status','review_reason','version','source','ambiguous_history']
            def values(calls):return [[str(r[k]) if k=='date' and r[k] else r[k] for k in fields] for r in calls]
            sheet('Llamadas únicas',fields,values(rows))
            sheet('Todas las evaluaciones',fields,values([r for r in dataset['evaluations'] if r['call_key'] in selected]))
            sheet('Comparativo histórico',['Audio','Versión anterior','Versión posterior','Resultado anterior','Resultado posterior','Puntos anteriores','Puntos posteriores','Cronología verificable','Mejora verificada','Verificación'],
                [[h['file'],h['before']['version'],h['after']['version'],h['before']['classification'],h['after']['classification'],h['before']['score'],h['after']['score'],h['chronology_verified'],False,h['verification']] for h in dataset['history'] if h['call_key'] in selected])
            sheet('Errores y evidencia',['Audio','Gestor','Supervisor','Código','Grave','Motivo','Evidencia','Tiempo'],[[r['file'],r['gestor'],r['supervisor'],e['code'],e['grave'],e['reason'],e['evidence'],e['window']] for r in rows for e in r['errors']])
            sheet('Errores recurrentes',['Supervisor','Gestor','Código','Categoría','Llamadas','Graves','Motivo reportado'],_common(rows,('supervisor','gestor')))
            sheet('Prioridades',['Supervisor','Gestor','Código','Llamadas','Atención','Acción sugerida'],_recommendations(rows,('supervisor','gestor')))
            sheet('REVISAR',['Audio','Gestor','Motivo','Observaciones pendientes'],[[r['file'],r['gestor'],r['review_reason'],json.dumps(r['pending_observations'],ensure_ascii=False)] for r in rows if r['classification']=='REVISAR' or r['ambiguous_history']])
            sheet('Motivos no pago',['Audio','Gestor','Motivo detectado','Evidencia','Origen'],[[r['file'],r['gestor'],r['motive'],r['motive_evidence'],r['motive_basis']] for r in rows])
            sheet('CCC oficial',['Audio','Gestor','Supervisor','Política','Estado','Estatus detectado','Estatus registrado','Motivos expresados','Motivo registrado','Pregunta','Origen','Coincidencia dictamen','Coincidencia motivo','Incumplimiento','REVISAR','Evidencia con tiempo'],
                [[r['file'],r['gestor'],r['supervisor'],r['ccc_policy'].get('policy_version','LEGACY_MRS'),r['ccc_policy'].get('state','NO DOCUMENTADO'),r['ccc_policy'].get('status_detected'),r['ccc_policy'].get('status_registered'),json.dumps(r['ccc_policy'].get('client_reasons',[]),ensure_ascii=False),r['ccc_policy'].get('reason_registered'),r['ccc_policy'].get('question_asked'),r['ccc_policy'].get('reason_origin'),r['ccc_policy'].get('dictamination_matches'),r['ccc_policy'].get('reason_matches'),r['ccc_policy'].get('normative_noncompliance'),r['ccc_policy'].get('review_required'),json.dumps(r['ccc_policy'].get('evidence',[]),ensure_ascii=False)] for r in rows])
            sheet('Evolución por checkpoint',['Grupo','Checkpoint','Versión','Fecha evaluación','Llamadas','Promedio concluyente','REVISAR','Graves'],
                [[g,t['source'],t['version'],t['timestamp'],t['metrics']['calls'],t['metrics']['quality_average'],t['metrics']['review'],t['metrics']['severe']] for g,rs in [('GENERAL',rows)]+list(groups.items()) for t in historical_metrics(dataset,{r['call_key'] for r in rs})])
            sheet('Supervisores',['Grupo','Llamadas','Promedio concluyente','REVISAR','Graves'],[[g,len(rs),metrics(rs)['quality_average'],metrics(rs)['review'],metrics(rs)['severe']] for g,rs in groups.items()])
            gestores=defaultdict(list)
            for r in rows:gestores[r['gestor']].append(r)
            sheet('Gestores',['Gestor','Llamadas','Promedio concluyente','REVISAR','Graves'],[[g,len(rs),metrics(rs)['quality_average'],metrics(rs)['review'],metrics(rs)['severe']] for g,rs in gestores.items()])
            sheet('Fuentes',['Archivo','SHA-256','Evaluaciones','Versión'],[[s['name'],s['sha256'],s['calls'],s['version']] for s in dataset['sources']])
            sheet('Advertencias',['Advertencia'],[[w] for w in dataset['warnings']])
            p=target/'MRS_r78_Historico.xlsx';wb.save(p);files.append(p)
        check()
        if 'pptx' in formats:
            from pptx import Presentation
            from pptx.util import Inches,Pt
            prs=Presentation();prs.slide_width=Inches(13.333);prs.slide_height=Inches(7.5)
            for index,(title,rs) in enumerate([('General',rows)]+list(groups.items())):
                check();s=prs.slides.add_slide(prs.slide_layouts[5]);s.shapes.title.text='MRS · '+title
                p=target/f'grafica_{index}.png';chart(rs,p,title);files.append(p)
                s.shapes.add_picture(str(p),Inches(.3),Inches(1.1),width=Inches(8.2),height=Inches(4.3))
                box=s.shapes.add_textbox(Inches(8.7),Inches(1.2),Inches(4.2),Inches(5.9))
                box.text_frame.word_wrap=True
                for line in _summary(rs):
                    paragraph=box.text_frame.add_paragraph();paragraph.text=line;paragraph.font.size=Pt(15)
                # Management presentation intentionally contains no transcript or account data.
                s=prs.slides.add_slide(prs.slide_layouts[5]);s.shapes.title.text='Aciertos y prioridades reportadas · '+title
                box=s.shapes.add_textbox(Inches(.7),Inches(1.2),Inches(12),Inches(5.8));frame=box.text_frame;frame.word_wrap=True
                v=metrics(rs)
                paragraphs=[f"Acierto reportado: {v['approved']} aprobaciones concluyentes sin falla grave guardada.",
                    f"Atención prioritaria: {v['severe']} fallas graves y {v['review']} llamadas REVISAR."]
                common=_common(rs,())
                for code,category,count,graves,reason in common[:5]:
                    label=category if 'whisper' not in str(category).casefold() else 'Validación de evidencia'
                    paragraphs.append(f"{label}: {count} llamada(s); {graves} con falla grave reportada. "+ADVICE.get(code,'Contrastar evidencia y retroalimentar sobre el criterio confirmado.'))
                if not common:paragraphs.append('Sin errores desglosados en origen; no acredita cumplimiento de criterios ausentes.')
                paragraphs.append('Resultados guardados: sin nueva escucha ni adjudicación humana. Los cambios automáticos no prueban mejoras.')
                for text in paragraphs:
                    paragraph=frame.add_paragraph();paragraph.text=text;paragraph.font.size=Pt(19)
                timeline=historical_metrics(dataset,{r['call_key'] for r in rs})
                if len(timeline)>1:
                    s=prs.slides.add_slide(prs.slide_layouts[5]);s.shapes.title.text='Evolución de evaluaciones · '+title
                    p=target/f'evolucion_{index}.png';trend_chart(timeline,p,title);files.append(p)
                    s.shapes.add_picture(str(p),Inches(.5),Inches(1.2),width=Inches(12),height=Inches(4.7))
                    box=s.shapes.add_textbox(Inches(.6),Inches(6.1),Inches(12),Inches(.7));box.text='Cada punto corresponde a un checkpoint; su población puede cambiar. No acredita mejora sin adjudicación humana.'
            p=target/'MRS_r78_Supervision.pptx';prs.save(p);files.append(p)
        by_gestor=defaultdict(list)
        for r in rows:by_gestor[r['gestor']].append(r)
        for index,(name,rs) in enumerate(sorted(by_gestor.items()),1):
            check();base=f'{index:03d}_{_safe(name)}';m=metrics(rs)
            recurring=list(m['recurrent_errors'].items())[:8]
            transitions=[h for h in dataset['history'] if h['call_key'] in {r['call_key'] for r in rs}]
            changed=sum(h['classification_changed'] or h['score_changed'] for h in transitions)
            score_pairs=[(_score(h['before']),_score(h['after'])) for h in transitions]
            rises=sum(a is not None and b is not None and b>a for a,b in score_pairs)
            falls=sum(a is not None and b is not None and b<a for a,b in score_pairs)
            trend=f"Comparaciones: {len(transitions)}; cambios: {changed}. Incrementos de puntaje automáticos: {rises}; descensos: {falls}. Mejoras verificadas: 0; requieren adjudicación humana."
            dated=defaultdict(list)
            for r in rs:dated[str(r['date'] or 'SIN FECHA')].append(r)
            if 'docx' in formats:
                from docx import Document
                from docx.shared import Inches
                doc=Document();doc.add_heading('MRS · Reporte individual',0);doc.add_heading(name,1)
                for line in _summary(rs):doc.add_paragraph(line)
                doc.add_heading('Evolución por fecha de llamada',1)
                table=doc.add_table(rows=1, cols=3)
                for c,v in zip(table.rows[0].cells,('Fecha','Llamadas','Promedio concluyente')):c.text=v
                for day,dr in sorted(dated.items()):
                    for c,v in zip(table.add_row().cells,(day,len(dr),metrics(dr)['quality_average'])):c.text=str(v if v is not None else 'NO EVALUABLE')
                p=target/(base+'_grafica.png');chart(rs,p,name);files.append(p);doc.add_picture(str(p),width=Inches(6.1))
                doc.add_heading('Aciertos reportados y prioridades',1)
                doc.add_paragraph(f"Aprobaciones concluyentes sin falla grave reportada: {m['approved']}. No equivale a auditoría humana.")
                doc.add_paragraph(trend)
                timeline=historical_metrics(dataset,{r['call_key'] for r in rs})
                if len(timeline)>1:
                    p=target/(base+'_evolucion.png');trend_chart(timeline,p,name);files.append(p);doc.add_picture(str(p),width=Inches(6.1))
                    doc.add_paragraph('Poblaciones por checkpoint pueden variar. La evolución automática no acredita mejoras humanas.')
                for code,count in recurring:doc.add_paragraph(f'{code}: {count} llamada(s). Contrastar evidencia y retroalimentar; priorizar fallas graves.')
                if not recurring:doc.add_paragraph('No hay errores desglosados en las evaluaciones seleccionadas; no acredita cumplimiento de criterios ausentes.')
                doc.add_heading('Errores normativos reportados y evidencia',1)
                for r in rs:
                    for error in r['errors']:
                        doc.add_paragraph(f"{r['file']} · {error['category']} · {'GRAVE' if error['grave'] else 'MENOR / DESCUENTO REPORTADO'}: {error['reason']}")
                        doc.add_paragraph(f"Evidencia guardada: {error['evidence'] or 'NO DISPONIBLE'} | Tiempo: {error['window'] or 'NO DISPONIBLE'}")
                doc.add_heading('Prioridades de corrección',1)
                for code,count in recurring:doc.add_paragraph(ADVICE.get(code,'Contrastar el criterio con la evidencia y confirmar antes de usarlo como aprendizaje.'))
                doc.add_heading('Dictaminación y pendientes',1)
                for r in rs:
                    if r['review_reason'] or r['recorded_status']!=r['detected_status']:
                        doc.add_paragraph(f"{r['file']}: {r['classification']} | {r['recorded_status']} → {r['detected_status'] or 'SIN EVIDENCIA GUARDADA'} | {r['review_reason']}")
                p=target/(base+'.docx');doc.save(p);files.append(p)
            if 'pdf' in formats:
                from PIL import Image,ImageDraw
                page=Image.new('RGB',(1240,1754),'white');draw=ImageDraw.Draw(page);y=65
                lines=['MRS · Resumen individual',name]+_summary(rs)+[trend,'Prioridades / errores reportados:']+[f'{code}: {count} llamada(s)' for code,count in recurring]+['Fuente: evaluaciones guardadas; sin nueva escucha ni validación humana.']
                for line in lines:
                    for part in textwrap.wrap(str(line),78):draw.text((65,y),part,font=_font(23),fill='#162c4a');y+=38
                    y+=12
                p=target/(base+'_UnaPagina.pdf');page.save(p,'PDF',resolution=150);files.append(p)
        check()
        p=target/'Candidatos_revision_humana.jsonl';H.supervised_candidates(dict(dataset,calls=rows),p);files.append(p)
        manifest={'schema':'mrs-r78-historical-exports-1','created_at':datetime.now(timezone.utc).isoformat(),
            'scope':'SAVED_EVALUATIONS_NOT_ACOUSTIC_VALIDATION','metrics':metrics(rows),
            'evaluations':sum(r['call_key'] in selected for r in dataset['evaluations']),
            'supervisor_groups':{g:sorted({r['supervisor'] for r in rs}) for g,rs in groups.items()},
            'sources':dataset['sources'],'warnings':dataset['warnings'],
            'files':[{'name':p.name,'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]}
        p=target/'MANIFIESTO.json';p.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8');files.append(p)
        return {'directory':str(target),'files':[str(p) for p in files],'metrics':metrics(rows)}
    except Exception:
        (target/'INCOMPLETO.txt').write_text('Exportación incompleta. No utilizar como entrega validada.',encoding='utf-8');raise


def trend_chart(timeline,path,title):
    from PIL import Image,ImageDraw
    image=Image.new('RGB',(1200,460),'#f6f8fc');d=ImageDraw.Draw(image)
    d.text((25,18),'Calidad concluyente por checkpoint · '+title,font=_font(23),fill='#162c4a')
    d.line((75,85,75,345,1140,345),fill='#64748b',width=2)
    for score in (0,50,100):
        y=345-int(score*2.5);d.text((22,y-10),str(score),font=_font(18),fill='#162c4a')
    previous=None
    # Every snapshot is represented. Labels are sampled to keep long histories readable.
    for i,t in enumerate(timeline):
        x=85+int(i*1030/max(1,len(timeline)-1));value=t['metrics']['quality_average']
        if value is not None:
            y=345-int(value*2.5)
            if previous:d.line((*previous,x,y),fill='#3069a6',width=4)
            d.ellipse((x-5,y-5,x+5,y+5),fill='#3069a6');previous=(x,y)
        else:previous=None
        if i%max(1,len(timeline)//8)==0 or i==len(timeline)-1:
            d.text((min(x,1060),360),str(t['version'])[:12],font=_font(16),fill='#162c4a')
            d.text((min(x,1060),385),'n='+str(t['metrics']['calls']),font=_font(16),fill='#162c4a')
    d.text((25,426),'Sin adjudicación humana; poblaciones variables. REVISAR excluido del promedio.',font=_font(18),fill='#475569')
    image.save(path)
