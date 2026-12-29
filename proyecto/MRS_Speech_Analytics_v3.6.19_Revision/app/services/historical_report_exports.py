"""Private management exports of saved evaluations; never an acoustic audit."""
from collections import defaultdict,Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import tempfile
import textwrap

from app.services.consolidated_report_service import ADVICE, _common, _recommendations
from app.services.historical_report_tables import rows_for_reports,recommendations,person_metrics
from app.services.historical_report_audit import ND
from app.services.historical_report_service import HistoricalReportService as H, metrics, historical_metrics, _score,timestamp_label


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
        d.rectangle((570,y,570+length,y+30),fill='#b45309' if name=='REVISAR' else '#7657D5')
        d.text((1085,y),str(count),font=_font(21),fill='#162c4a')
    image.save(path)


def _safe(name):
    return re.sub(r'[^\w -]','_',name)[:70] or 'Sin nombre'


def _summary(rows):
    m=metrics(rows);a=m['percentages']['approval'];review=m['percentages']['review']
    def show(v):return ND if v is None else str(v)
    return [f"Llamadas únicas: {m['calls']} | Concluyentes con puntaje: {m['conclusive']}",
        f"Promedio: {show(m['quality_average'])}; suma {m['quality_sum']:g} / denominador {m['average_denominator']}",
        f"Aprobación concluyente: {show(a['value'])} % ({a['numerator']}/{a['denominator']})",
        f"No aprobadas: {m['not_approved']} | REVISAR: {m['review']} ({show(review['value'])} % de {m['calls']})",
        f"Graves guardadas: {m['severe']} | Mínimas: {m['minor']} | Errores técnicos: {m['technical_errors']}",
        f"Etiquetas automáticas: {m['corrected_labels']} | Confirmadas por humano: {show(m['human_confirmed_corrections'])}",
        f"Excluidas del promedio: {m['excluded_calls']}; las causas pueden ser múltiples.",
        'La gravedad registrada no equivale a corroboración humana; consultar evidencia.',
        'REVISAR, errores y registros inconsistentes se excluyen; no se cambian los puntos.',
        'Comparaciones descriptivas; cambios de versión o población no acreditan mejoras de desempeño.']


def generate(dataset,directory,*,rows=None,groups=None,formats=('xlsx','pptx','docx','pdf'),cancel=None):
    formats=tuple(formats)
    if not formats or set(formats)-{'xlsx','pptx','docx','pdf'}: raise ValueError('Formato de exportación inválido')
    rows=dataset['calls'] if rows is None else rows
    selected={r['call_key'] for r in rows}
    groups=H.groups(rows,groups)
    # docx/pptx son exportaciones opcionales: si su paquete falta, ese
    # formato se reporta no disponible y los demás sí se generan; nunca
    # un ImportError crudo ni un éxito anunciado de un formato ausente.
    unavailable=[]
    def _optional(module,fmt,label,package):
        if fmt not in formats:return None
        try:
            __import__(module);return True
        except ImportError:
            unavailable.append({'format':fmt,'label':label,'package':package,
                'message':f'{label} no disponible: falta {package} en este entorno; no se generó ese formato.'})
            return False
    pptx_ok=_optional('pptx','pptx','PowerPoint','python-pptx')
    docx_ok=_optional('docx','docx','Word','python-docx')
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
                    row=[ND if v is None else __import__('json').dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for v in row]
                    # Literal text cannot become a formula when imported from a checkpoint.
                    from app.services.excel_rows import append_literal_row
                    append_literal_row(ws,row)
                ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
                for c in ws[1]:c.font=Font(color='FFFFFF',bold=True);c.fill=PatternFill('solid',fgColor='24476B')
                for col in ws.columns:ws.column_dimensions[col[0].column_letter].width=min(65,max(14,max(len(str(c.value or '')) for c in col)+2))
                return ws
            summary=sheet('General',['Indicador','Valor'],[(k,v) for k,v in metrics(rows).items() if not isinstance(v,dict)])
            m=metrics(rows);audit=rows_for_reports(dataset,rows)
            sheet('Denominadores',['Indicador','Valor %','Numerador','Denominador','Población'],[[k,v['value'],v['numerator'],v['denominator'],v['population']] for k,v in m['percentages'].items()])
            sheet('Filtros y alcance',['Campo','Valor'],list((dataset.get('filters') or {}).items())+[['Población','Último registro disponible por llamada dentro de la selección; no nueva evaluación'],['Evaluaciones conservadas',len(dataset['evaluations'])],['Checkpoints seleccionados',len(dataset['sources'])],['Checkpoints solicitados',dataset.get('requested_checkpoints',len(dataset['sources']))],['Archivos idénticos omitidos',dataset.get('duplicate_checkpoints',0)]])
            ws=sheet('Dictámenes',['Resultado','Llamadas'],sorted(metrics(rows)['classifications'].items()))
            if ws.max_row>1:
                c=BarChart();c.title='Llamadas únicas por resultado';c.add_data(Reference(ws,min_col=2,min_row=1,max_row=ws.max_row),titles_from_data=True);c.set_categories(Reference(ws,min_col=1,min_row=2,max_row=ws.max_row));summary.add_chart(c,'D2')
            fields=['evaluation_id','version_basis','evaluation_time_basis','exclusions','call_key','file','date','gestor','supervisor','mora','classification','score','conclusive','severe','recorded_status','detected_status','review_reason','version','source','ambiguous_history','evaluation_timestamp','source_hash','analysis_engine_fingerprint','policy_identity']
            def values(calls):return [[timestamp_label(r[k]) if k=='evaluation_timestamp' else str(r[k]) if k=='date' and r[k] else r[k] for k in fields] for r in calls]
            sheet('Llamadas únicas',fields,values(rows))
            sheet('Todas las evaluaciones',fields,values([r for r in dataset['evaluations'] if r['call_key'] in selected]))
            sheet('Comparativo histórico',['Audio','Versión anterior','Versión posterior','Fecha evaluación anterior UTC','Fecha evaluación posterior UTC','Origen anterior','Origen posterior','Resultado anterior','Resultado posterior','Puntos anteriores','Puntos posteriores','Cronología verificable','Mejora verificada','Verificación'],
                [[h['file'],h['before']['version'],h['after']['version'],timestamp_label(h['before']['evaluation_timestamp']),timestamp_label(h['after']['evaluation_timestamp']),h['before']['source_hash'],h['after']['source_hash'],h['before']['classification'],h['after']['classification'],h['before']['score'],h['after']['score'],h['chronology_verified'],h['verified_improvement'],h['verification']] for h in dataset['history'] if h['call_key'] in selected])
            sheet('Errores y evidencia',['Audio','Gestor','Supervisor','Código','Grave','Motivo','Evidencia','Tiempo'],[[r['file'],r['gestor'],r['supervisor'],e['code'],e['grave'],e['reason'],e['evidence'],e['window']] for r in rows for e in r['errors']])
            sheet('Errores recurrentes',['Supervisor','Gestor','Código','Categoría','Llamadas','Graves','Motivo reportado'],_common(rows,('supervisor','gestor')))
            sheet('Prioridades',['Supervisor','Gestor','Código','Llamadas','Atención','Acción sugerida'],[r[:6] for r in recommendations(rows)])
            sheet('REVISAR',['Audio','Gestor','Supervisor','Categorías','Código','Motivo guardado','Atención','Evidencia','Tiempo'],audit['review'])
            sheet('REVISAR categorías',['Categoría','Llamadas únicas','Denominador REVISAR','Nota'],[[k,v,m['review'],'Una llamada puede tener varias categorías; no sumar como llamadas distintas'] for k,v in m['review_categories'].items()])
            sheet('Graves y acreditación',['Audio','Gestor','Supervisor','Mora','Clasificación','Código','Regla','Motivo','Evidencia','Tiempo','Puntos originales','Acreditación','Base','Reincidencia','Prioridad'],audit['graves'])
            sheet('Hostilidad',['Audio','Gestor','Supervisor','Estado'],[[r['file'],r['gestor'],r['supervisor'],r['hostility_state']] for r in rows])
            sheet('Exclusiones',['Audio','Gestor','Clasificación guardada','Puntos guardados','Motivo exclusión'],audit['exclusions'])
            sheet('Cobertura',['Campo','Disponible','Negativo','NO DISPONIBLE','% disponibles en la selección','Numerador','Denominador','Población'],[[k,v['available'],v['negative'],v['not_available'],v['percentage']['value'],v['percentage']['numerator'],v['percentage']['denominator'],v['percentage']['population']] for k,v in m['coverage'].items()])
            sheet('Dictaminación auditada',['Audio','Gestor','Supervisor','Estatus Excel','Detectado','Etiqueta final','Corrección propuesta','Aplicada','Confirmación humana','Atribución','Motivo','Evidencia'],audit['dictamination'])
            sheet('Especialista guardado',['Audio','Estado','Ejecución registrada','Modelo','Propuesta','Consumida','Evidencia consumida','Decisión normativa','Puntos cambiados','Calidad cambiada','Acreditación','Linaje','Entrada coincide','Comprobaciones fallidas','Alcance'],audit['inference'])
            sheet('Aciertos con evidencia',['Audio','Gestor','Supervisor','Criterio','Evidencia','Alcance'],audit['strengths'])
            sheet('Motivos no pago',['Audio','Gestor','Motivo detectado','Evidencia','Origen'],[[r['file'],r['gestor'],r['motive'],r['motive_evidence'],r['motive_basis']] for r in rows])
            sheet('CCC oficial',['Audio','Gestor','Supervisor','Política','Estado','Estatus detectado','Estatus registrado','Motivos expresados','Motivo registrado','Pregunta','Origen','Coincidencia dictamen','Coincidencia motivo','Incumplimiento','REVISAR','Evidencia con tiempo'],
                [[r['file'],r['gestor'],r['supervisor'],r['ccc_policy'].get('policy_version','LEGACY_MRS'),r['ccc_policy'].get('state','NO DOCUMENTADO'),r['ccc_policy'].get('status_detected'),r['ccc_policy'].get('status_registered'),json.dumps(r['ccc_policy'].get('client_reasons',[]),ensure_ascii=False),r['ccc_policy'].get('reason_registered'),r['ccc_policy'].get('question_asked'),r['ccc_policy'].get('reason_origin'),r['ccc_policy'].get('dictamination_matches'),r['ccc_policy'].get('reason_matches'),r['ccc_policy'].get('normative_noncompliance'),r['ccc_policy'].get('review_required'),json.dumps(r['ccc_policy'].get('evidence',[]),ensure_ascii=False)] for r in rows])
            sheet('Evolución por checkpoint',['Grupo','Checkpoint','Versión','Guardado checkpoint UTC (no fecha de evaluación)','Llamadas','Promedio concluyente','REVISAR','Graves'],
                [[g,t['source'],t['version'],timestamp_label(t['timestamp']),t['metrics']['calls'],t['metrics']['quality_average'],t['metrics']['review'],t['metrics']['severe']] for g,rs in [('GENERAL',rows)]+list(groups.items()) for t in historical_metrics(dataset,{r['call_key'] for r in rs})])
            person_headers=['Persona / grupo','Llamadas','Concluyentes','Promedio','Denominador promedio','Aprobadas concluyentes','Aprobación %','Numerador aprobación','Denominador aprobación','No aprobadas','REVISAR','Graves guardadas','Mínimas','Etiquetas automáticas','Humanas acreditadas','Excluidas','Discrepancias de dictaminación','Coincidencia no disponible','Llamadas con aciertos evidenciados']
            sheet('Supervisores',person_headers,[person_metrics(g,rs) for g,rs in groups.items()])
            gestores=defaultdict(list)
            for r in rows:gestores[r['gestor']].append(r)
            sheet('Gestores',person_headers,[person_metrics(g,rs) for g,rs in gestores.items()])
            sheet('Fuentes',['Archivo','SHA-256','Evaluaciones','Versión'],[[s['name'],s['sha256'],s['calls'],s['version']] for s in dataset['sources']])
            sheet('Advertencias',['Advertencia'],[[w] for w in dataset['warnings']])
            p=target/'MRS_r78_Historico.xlsx';wb.save(p);files.append(p)
        check()
        if 'pptx' in formats and pptx_ok:
            from pptx import Presentation
            from pptx.util import Inches,Pt
            all_groups=[('General',rows)]+list(groups.items())
            decks=[('Consolidado',all_groups)]+[(name,[(name,values)]) for name,values in all_groups]
            for deck_index,(deck_name,deck_groups) in enumerate(decks):
                prs=Presentation();prs.slide_width=Inches(13.333);prs.slide_height=Inches(7.5)
                for index,(title,rs) in enumerate(deck_groups):
                    check();s=prs.slides.add_slide(prs.slide_layouts[5]);s.shapes.title.text='MRS · '+title
                    p=target/f'grafica_{deck_index}_{index}.png';chart(rs,p,title);files.append(p)
                    s.shapes.add_picture(str(p),Inches(.3),Inches(1.1),width=Inches(8.2),height=Inches(4.3))
                    box=s.shapes.add_textbox(Inches(8.7),Inches(1.2),Inches(4.2),Inches(5.9))
                    box.text_frame.word_wrap=True
                    for line in _summary(rs):
                        paragraph=box.text_frame.add_paragraph();paragraph.text=line;paragraph.font.size=Pt(15)
                    # Management presentation intentionally contains no transcript or account data.
                    s=prs.slides.add_slide(prs.slide_layouts[5]);s.shapes.title.text='Aciertos y prioridades reportadas · '+title
                    box=s.shapes.add_textbox(Inches(.7),Inches(1.2),Inches(12),Inches(5.8));frame=box.text_frame;frame.word_wrap=True
                    v=metrics(rs)
                    paragraphs=[f"Aprobaciones registradas: {v['approved_conclusive']} de {v['conclusive']} concluyentes. No acreditan aciertos específicos sin evidencia.",
                        f"Atención prioritaria: {v['severe']} graves registradas y {v['review']} REVISAR; revisar niveles de acreditación."]
                    strengths=Counter(criterion for r in rs for criterion in {f['criterion'] for f in r['strengths']} if 'whisper' not in criterion.casefold())
                    if strengths:
                        paragraphs[0]='Criterios cumplidos con evidencia guardada (sin nueva auditoría): '+ '; '.join(str(name)[:80]+': '+str(count)+' llamada(s)' for name,count in strengths.most_common(3))
                    else:paragraphs[0]='Fortalezas específicas: NO DISPONIBLE; no se inventan aciertos a partir de la etiqueta.'
                    common=_common(rs,())
                    for code,category,count,graves,reason in common[:5]:
                        label=category if 'whisper' not in str(category).casefold() else 'Validación de evidencia'
                        paragraphs.append(f"{label}: {count} llamada(s); {graves} con gravedad registrada. Auditar evidencia y atribución antes de imputar incumplimientos.")
                    if not common:paragraphs.append('Sin errores desglosados en origen; no acredita cumplimiento de criterios ausentes.')
                    paragraphs.append('Resultados guardados: sin nueva escucha ni adjudicación humana. Los cambios automáticos no prueban mejoras.')
                    for text in paragraphs:
                        paragraph=frame.add_paragraph();paragraph.text=text;paragraph.font.size=Pt(19)
                    timeline=historical_metrics(dataset,{r['call_key'] for r in rs})
                    if len(timeline)>1:
                        s=prs.slides.add_slide(prs.slide_layouts[5]);s.shapes.title.text='Comparación descriptiva · '+title
                        p=target/f'evolucion_{deck_index}_{index}.png';trend_chart(timeline,p,title);files.append(p)
                        s.shapes.add_picture(str(p),Inches(.5),Inches(1.2),width=Inches(12),height=Inches(4.7))
                        box=s.shapes.add_textbox(Inches(.6),Inches(6.1),Inches(12),Inches(.7));box.text='Cada punto corresponde a un checkpoint; su población puede cambiar. No acredita mejora sin adjudicación humana.'
                p=target/('MRS_r78_Supervision.pptx' if deck_index==0 else f'MRS_{deck_index:02d}_{_safe(deck_name)}.pptx');prs.save(p);files.append(p)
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
            trend=f"Comparaciones: {len(transitions)}; cambios: {changed}. Incrementos de puntaje automáticos: {rises}; descensos: {falls}. Mejoras de evaluación confirmadas: {sum(h['verified_improvement'] for h in transitions)}; no equivale a desempeño del gestor."
            dated=defaultdict(list)
            for r in rs:dated[str(r['date'] or 'SIN FECHA')].append(r)
            if 'docx' in formats and docx_ok:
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
                doc.add_paragraph(f"Aprobaciones concluyentes registradas: {m['approved_conclusive']}/{m['conclusive']}. No equivale a auditoría humana ni acredita aciertos no documentados.")
                strengths=[f for r in rs for f in r['strengths']]
                for f in strengths:doc.add_paragraph(f['criterion']+': '+' | '.join(e['quote'] for e in f['evidence']))
                if not strengths:doc.add_paragraph('Fortalezas específicas: NO DISPONIBLE; no se inventan elogios individuales.')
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
                for rec in recommendations(rs):doc.add_paragraph(rec[4]+' · '+rec[2]+': '+rec[5])
                doc.add_heading('REVISAR y acreditación de graves',1)
                for rec in rows_for_reports(dataset,rs)['review']:doc.add_paragraph(' · '.join(map(str,rec)))
                for rec in rows_for_reports(dataset,rs)['graves']:doc.add_paragraph(str(rec[5])+': '+str(rec[11])+' | '+str(rec[8]))
                doc.add_heading('Dictaminación y pendientes',1)
                for r in rs:
                    if r['review_reason'] or r['recorded_status']!=r['detected_status']:
                        doc.add_paragraph(f"{r['file']}: {r['classification']} | {r['recorded_status']} → {r['detected_status'] or 'SIN EVIDENCIA GUARDADA'} | {r['review_reason']}")
                p=target/(base+'.docx');doc.save(p);files.append(p)
            if 'pdf' in formats:
                from PIL import Image,ImageDraw
                page=Image.new('RGB',(1240,1754),'white');draw=ImageDraw.Draw(page);y=65
                lines=['MRS · Resumen individual',name]+_summary(rs)+[trend,'Prioridades / errores reportados:']+[f'{code}: {count} llamada(s)' for code,count in recurring[:4]]+['Word no disponible en este entorno: falta python-docx.' if 'docx' in formats and not docx_ok else 'Prioridades completas y evidencia en el Word individual.','Fuente: evaluaciones guardadas; sin nueva escucha ni validación humana.']
                for line in lines:
                    for part in textwrap.wrap(str(line),78):draw.text((65,y),part,font=_font(20),fill='#162c4a');y+=31
                    y+=12
                p=target/(base+'_UnaPagina.pdf');page.save(p,'PDF',resolution=150);files.append(p)
        check()
        p=target/'Candidatos_revision_humana.jsonl';H.supervised_candidates(dict(dataset,calls=rows),p);files.append(p)
        manifest={'schema':'mrs-r78-historical-exports-1','created_at':datetime.now(timezone.utc).isoformat(),
            'scope':'SAVED_EVALUATIONS_NOT_ACOUSTIC_VALIDATION','filters':dataset.get('filters') or {},'metrics':metrics(rows),
            'evaluations':sum(r['call_key'] in selected for r in dataset['evaluations']),
            'supervisor_groups':{g:sorted({r['supervisor'] for r in rs}) for g,rs in groups.items()},
            'sources':dataset['sources'],'warnings':dataset['warnings'],
            'requested_formats':list(formats),'unavailable_formats':unavailable,
            'application_identity':__import__('app.services.application_identity',fromlist=['current']).current(),
            'files':[{'name':p.name,'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]}
        p=target/'MANIFIESTO.json';p.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8');files.append(p)
        return {'directory':str(target),'files':[str(p) for p in files],'metrics':metrics(rows),'unavailable_formats':unavailable}
    except Exception:
        (target/'INCOMPLETO.txt').write_text('Exportación incompleta. No utilizar como entrega validada.',encoding='utf-8');raise


def trend_chart(timeline,path,title):
    from PIL import Image,ImageDraw
    image=Image.new('RGB',(1200,460),'#f6f8fc');d=ImageDraw.Draw(image)
    d.text((25,18),'Comparación descriptiva por checkpoint · '+title,font=_font(23),fill='#162c4a')
    d.line((75,85,75,345,1140,345),fill='#64748b',width=2)
    for score in (0,50,100):
        y=345-int(score*2.5);d.text((22,y-10),str(score),font=_font(18),fill='#162c4a')
    # Every snapshot is represented. Labels are sampled to keep long histories readable.
    for i,t in enumerate(timeline):
        x=85+int(i*1030/max(1,len(timeline)-1));value=t['metrics']['quality_average']
        if value is not None:
            y=345-int(value*2.5)
            d.ellipse((x-5,y-5,x+5,y+5),fill='#7657D5')
        if i%max(1,len(timeline)//8)==0 or i==len(timeline)-1:
            d.text((min(x,1060),360),str(t['version'])[:12],font=_font(16),fill='#162c4a')
            d.text((min(x,1060),385),'n='+str(t['metrics']['calls']),font=_font(16),fill='#162c4a')
    d.text((25,426),'Puntos independientes; versiones/cohortes pueden variar. No prueba mejora de desempeño.',font=_font(18),fill='#475569')
    image.save(path)
