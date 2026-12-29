"""MRS production Reports: source-aware statistics, no inference or regrading."""
from collections import Counter,defaultdict
from copy import deepcopy
from math import ceil
import sys
from queue import Queue,Empty
from threading import Event,Thread
from tkinter import filedialog,messagebox,ttk,Canvas,Listbox,END
import customtkinter as ctk
from app.services.access_service import view_permission
from app.services.consolidated_report_service import _common
from app.services.historical_report_service import HistoricalReportService as H,DEFAULT_GROUPS,metrics,historical_metrics,normalized,timestamp_label
from app.services.historical_report_audit import ND,CONFIRMED,POSSIBLE,AUTOMATIC
from app.services import report_supervisor_groups as G
from app.ui.themes import Theme

C=Theme.colors
FONT='Segoe UI' if sys.platform=='win32' else 'Helvetica'


def shown(value):
    return ND if value is None or value=='' else str(value)


class HistoricalReportsPanel(ctk.CTkFrame):
    def __init__(self,parent,on_loaded=None):
        super().__init__(parent,fg_color=C.SURFACE,corner_radius=12)
        self.dataset=None;self.selection=None;self.rows=[];self.queue=Queue();self.cancel=Event();self.busy=False
        self.page=0;self.page_size=200;self.chart_page=0;self.chart_size=8;self.poll_id=None;self.render_id=None
        self.on_loaded=on_loaded;self._destroyed=False
        try:self.group_config=G.load();self.group_error=''
        except (OSError,ValueError):self.group_config=deepcopy(DEFAULT_GROUPS);self.group_error='Preferencias de grupos no disponibles; se usa la agrupación operativa.'
        self.grid_columnconfigure(0,weight=1);self.grid_rowconfigure(1,weight=1)
        self._toolbar()
        self.body=ctk.CTkScrollableFrame(self,fg_color=C.SURFACE,corner_radius=0)
        self.body.grid(row=1,column=0,sticky='nsew',padx=4,pady=4);self.body.grid_columnconfigure(0,weight=1)
        self._cards();self._filters();self._groups_editor();self._content()
        self.summary=ctk.CTkLabel(self,text='Sin datos cargados. Importe uno o varios checkpoints.',text_color=C.TEXT_SECONDARY,font=(FONT,12),anchor='w')
        self.summary.grid(row=2,column=0,sticky='ew',padx=14,pady=(4,0))
        self.status=ctk.CTkLabel(self,text=self.group_error or 'Los reportes leen evaluaciones guardadas; no transcriben audios.',text_color=C.TEXT_SECONDARY,font=(FONT,12),anchor='w',justify='left',wraplength=900)
        self.status.grid(row=3,column=0,sticky='ew',padx=14,pady=(0,8))
        self.bind('<Configure>',self.resize)
        self.poll_id=self.after(100,self.poll)

    def _button(self,parent,text,command,width=140):
        return ctk.CTkButton(parent,text=text,command=command,width=width,height=34,fg_color=C.BLUE,hover_color=C.BLUE_HOVER,font=(FONT,13))

    def _toolbar(self):
        bar=ctk.CTkFrame(self,fg_color=C.SURFACE);bar.grid(row=0,column=0,sticky='ew',padx=10,pady=8)
        self.import_button=self._button(bar,'Importar checkpoints',self.import_files,180);self.import_button.grid(row=0,column=0,padx=(0,8))
        self.export_button=self._button(bar,'Exportar selección',self.export,165);self.export_button.grid(row=0,column=1,padx=(0,8))
        self._button(bar,'Agrupar supervisores',self.toggle_groups,175).grid(row=0,column=2,padx=(0,8))
        self._button(bar,'Cancelar',self.cancel.set,95).grid(row=0,column=3)
        self.formats={}
        format_bar=ctk.CTkFrame(bar,fg_color=C.SURFACE);format_bar.grid(row=1,column=0,columnspan=4,sticky='w',pady=(9,0))
        ctk.CTkLabel(format_bar,text='Formatos:',text_color=C.TEXT_SECONDARY,font=(FONT,12)).pack(side='left',padx=(0,12))
        for key,label in [('xlsx','Excel'),('pptx','PowerPoint'),('docx','Word'),('pdf','PDF individual')]:
            var=ctk.IntVar(value=1);self.formats[key]=var
            ctk.CTkCheckBox(format_bar,text=label,variable=var,fg_color=C.PRIMARY,text_color=C.TEXT_PRIMARY,font=(FONT,12),width=115,checkbox_width=18,checkbox_height=18).pack(side='left',padx=6)

    def _cards(self):
        self.cards_frame=ctk.CTkFrame(self.body,fg_color=C.SURFACE);self.cards_frame.grid(row=0,column=0,sticky='ew',pady=(0,10))
        self.cards={};self.card_widgets=[]
        definitions=[('calls','Llamadas únicas'),('evaluations','Evaluaciones conservadas'),('conclusive','Concluyentes / denominador'),
            ('quality_average','Calidad concluyente'),('approval','Aprobación concluyente'),('review','REVISAR'),
            ('severe','Graves registradas'),('minor','Fallas mínimas'),('not_approved','No aprobadas'),
            ('technical_errors','Errores técnicos'),('without_excel','Sin vínculo válido Excel'),('corrected_labels','Etiquetas automáticas')]
        for index,(key,title) in enumerate(definitions):
            card=ctk.CTkFrame(self.cards_frame,fg_color=C.SURFACE,border_width=1,border_color=C.BORDER_LIGHT,corner_radius=10)
            name=ctk.CTkLabel(card,text=title,font=(FONT,11),text_color=C.TEXT_SECONDARY,anchor='w');name.pack(fill='x',padx=12,pady=(8,0))
            value=ctk.CTkLabel(card,text=ND,font=(FONT,22,'bold'),text_color=C.PRIMARY,anchor='w');value.pack(fill='x',padx=12)
            detail=ctk.CTkLabel(card,text='Sin población cargada',font=(FONT,10),text_color=C.TEXT_SECONDARY,anchor='w');detail.pack(fill='x',padx=12,pady=(0,8))
            self.cards[key]=(value,detail);self.card_widgets.append(card)
        self.card_columns=0;self._layout_cards(4)

    def _layout_cards(self,columns):
        if columns==self.card_columns:return
        for i in range(6):self.cards_frame.grid_columnconfigure(i,weight=1 if i<columns else 0,uniform='cards' if i<columns else '')
        for i,card in enumerate(self.card_widgets):card.grid(row=i//columns,column=i%columns,sticky='nsew',padx=5,pady=5)
        self.card_columns=columns

    def _filters(self):
        box=ctk.CTkFrame(self.body,fg_color=C.PRIMARY_SOFT,corner_radius=10);box.grid(row=1,column=0,sticky='ew',padx=5,pady=(0,10))
        self.filters={}
        for i,(key,title) in enumerate([('gestor','Gestor'),('supervisor','Supervisor'),('mora','Mora'),('checkpoint','Checkpoint'),('version','Versión declarada')]):
            cell=ctk.CTkFrame(box,fg_color='transparent');cell.grid(row=i//3,column=i%3,padx=9,pady=7,sticky='ew');box.grid_columnconfigure(i%3,weight=1)
            ctk.CTkLabel(cell,text=title,font=(FONT,12),text_color=C.PRIMARY_DARK,anchor='w').pack(fill='x')
            combo=ctk.CTkComboBox(cell,values=['Todos'],command=lambda _:self.refresh(),fg_color=C.SURFACE,button_color=C.BLUE,border_color=C.BORDER_LIGHT,text_color=C.TEXT_PRIMARY,font=(FONT,12),height=32)
            combo.set('Todos');combo.pack(fill='x');self.filters[key]=combo
        dates=ctk.CTkFrame(box,fg_color='transparent');dates.grid(row=1,column=2,sticky='ew',padx=9,pady=7)
        self.start=ctk.CTkEntry(dates,placeholder_text='Desde dd/mm/aaaa',fg_color=C.SURFACE,text_color=C.TEXT_PRIMARY,width=140)
        self.end=ctk.CTkEntry(dates,placeholder_text='Hasta dd/mm/aaaa',fg_color=C.SURFACE,text_color=C.TEXT_PRIMARY,width=140)
        self.start.grid(row=0,column=0,padx=3);self.end.grid(row=1,column=0,padx=3,pady=3)
        self._button(dates,'Aplicar',self.refresh,75).grid(row=0,column=1,rowspan=2,padx=3)

    def _groups_editor(self):
        self.groups_editor=ctk.CTkFrame(self.body,fg_color=C.SURFACE,border_width=1,border_color=C.BORDER_LIGHT)
        self.groups_editor.grid(row=2,column=0,sticky='ew',padx=5,pady=8);self.groups_editor.grid_remove();self.groups_open=False
        ctk.CTkLabel(self.groups_editor,text='Seleccione supervisores y asígnelos a un grupo',font=(FONT,14,'bold'),text_color=C.PRIMARY).grid(row=0,column=0,columnspan=3,padx=12,pady=8,sticky='w')
        self.supervisor_list=Listbox(self.groups_editor,selectmode='extended',exportselection=False,height=5,font=(FONT,12),background=C.SURFACE,foreground=C.TEXT_PRIMARY,selectbackground=C.PRIMARY)
        self.supervisor_list.grid(row=1,column=0,rowspan=3,padx=12,pady=8,sticky='nsew')
        for name in sorted({n for values in DEFAULT_GROUPS.values() for n in values}):self.supervisor_list.insert(END,name)
        self.group_name=ctk.CTkEntry(self.groups_editor,placeholder_text='Nombre del grupo',fg_color=C.SURFACE,text_color=C.TEXT_PRIMARY,width=230);self.group_name.grid(row=1,column=1,padx=8,pady=5)
        self._button(self.groups_editor,'Asignar selección',self.assign_group,160).grid(row=2,column=1,padx=8,pady=5)
        self._button(self.groups_editor,'Guardar grupos',self.save_groups,160).grid(row=3,column=1,padx=8,pady=5)
        self._button(self.groups_editor,'Restaurar grupos operativos',self.reset_groups,220).grid(row=4,column=0,columnspan=2,padx=12,pady=8,sticky='w')
        self.group_summary=ctk.CTkLabel(self.groups_editor,text='',font=(FONT,12),text_color=C.TEXT_PRIMARY,justify='left',wraplength=600)
        self.group_summary.grid(row=5,column=0,columnspan=2,padx=12,pady=8,sticky='nw');self.groups_editor.grid_columnconfigure(2,weight=1)
        self.update_group_summary()

    def toggle_groups(self):
        self.groups_open=not self.groups_open
        self.groups_editor.grid() if self.groups_open else self.groups_editor.grid_remove()

    def assign_group(self):
        group=self.group_name.get().strip();names=[self.supervisor_list.get(i) for i in self.supervisor_list.curselection()]
        if not group or not names:messagebox.showinfo('Grupos','Seleccione supervisores y escriba el nombre del grupo.',parent=self);return
        config=deepcopy(self.group_config);actual=list(self.supervisor_list.get(0,END))
        for selected in names:
            first=normalized(selected).split()[0]
            for label,values in config.items():
                config[label]=[n for n in values if normalized(n)!=normalized(selected) and not (normalized(n)==first and sum(normalized(a).split()[:1]==[first] for a in actual)==1)]
        config={g:ns for g,ns in config.items() if ns};config.setdefault(group,[]);config[group]=sorted(set(config[group]+names))
        H.groups(self.rows,config);self.group_config=config;self.update_group_summary();self.refresh()

    def save_groups(self):
        try:G.save(self.group_config);self.status.configure(text='Agrupación guardada en las preferencias locales de Reportes.')
        except (ValueError,OSError) as e:messagebox.showerror('Grupos',str(e),parent=self)

    def reset_groups(self):
        self.group_config=deepcopy(DEFAULT_GROUPS);self.update_group_summary();self.refresh()

    def update_group_summary(self):
        self.group_summary.configure(text='\n'.join(g+': '+', '.join(ns) for g,ns in self.group_config.items()))

    def configuration(self):
        return deepcopy(self.group_config)

    def _content(self):
        self.content_frame=ctk.CTkFrame(self.body,fg_color=C.SURFACE);self.content_frame.grid(row=3,column=0,sticky='ew',padx=5,pady=8)
        self.content_frame.grid_columnconfigure(0,weight=1)
        nav=ctk.CTkFrame(self.content_frame,fg_color=C.SURFACE);nav.grid(row=0,column=0,sticky='ew',pady=5)
        self.section_names=['General','Supervisores','Gestores','Dictaminación','Histórico','Errores recurrentes','REVISAR','Graves','Cobertura','Fuentes']
        self.section=ctk.CTkOptionMenu(nav,values=self.section_names,command=self.set_section,fg_color=C.PRIMARY,button_color=C.PRIMARY_HOVER,width=210,font=(FONT,13));self.section.pack(side='left')
        self._button(nav,'Página anterior',lambda:self.navigate(-1),120).pack(side='left',padx=8)
        self._button(nav,'Página siguiente',lambda:self.navigate(1),120).pack(side='left')
        self.page_label=ctk.CTkLabel(nav,text='Página 1',font=(FONT,12),text_color=C.TEXT_SECONDARY);self.page_label.pack(side='left',padx=8)
        self.tabs=ctk.CTkTabview(self.content_frame,fg_color=C.SURFACE,segmented_button_fg_color=C.PRIMARY_SOFT,
            segmented_button_selected_color=C.PRIMARY,segmented_button_selected_hover_color=C.PRIMARY_HOVER,
            segmented_button_unselected_color=C.SURFACE,segmented_button_unselected_hover_color=C.PRIMARY_SOFT,text_color=C.TEXT_PRIMARY,height=610,command=self._tab_changed)
        self.tabs.grid(row=1,column=0,sticky='ew');self.tables={};self.charts={}
        columns={
            'General':('Indicador','Valor','Numerador','Denominador','Población / alcance'),
            'Supervisores':('Grupo','Llamadas','Concluyentes','Promedio','Aprobación %','Aprobadas n/d','REVISAR','Graves','Etiquetas','Discrepancias','Coincidencia ND','Aciertos evidenciados'),
            'Gestores':('Gestor','Llamadas','Concluyentes','Promedio','Aprobación %','Aprobadas n/d','REVISAR','Graves','Mínimas','Etiquetas','Discrepancias','Coincidencia ND','Aciertos evidenciados'),
            'Dictaminación':('Audio','Registrado Excel','Detectado','Etiqueta final','Corrección propuesta','Corrección aplicada','Validación humana','Evidencia','Motivo / atribución'),
            'Histórico':('Audio','Versión anterior','Versión posterior','Fecha anterior','Fecha posterior','Dictamen anterior','Dictamen posterior','Puntos antes','Puntos después','Estado','Reglas comparables'),
            'Errores recurrentes':('Código','Categoría','Llamadas','Graves registradas','Motivo registrado'),
            'REVISAR':('Audio','Gestor','Categoría','Código','Motivo registrado','Atención','Evidencia'),
            'Graves':('Audio','Gestor','Supervisor','Mora','Clasificación','Código','Regla','Evidencia','Puntos','Acreditación','Reincidencia','Prioridad'),
            'Cobertura':('Campo','Disponible','Negativo registrado','NO DISPONIBLE','Denominador cobertura','Cobertura %'),
            'Fuentes':('Checkpoint','SHA-256','Evaluaciones guardadas','Versión de cabecera','Advertencias')}
        style=ttk.Style(self);style_name=f'MRSReports{id(self)}.Treeview'
        style.configure(style_name,background=C.SURFACE,fieldbackground=C.SURFACE,foreground=C.TEXT_PRIMARY,rowheight=30,font=(FONT,12))
        style.configure(style_name+'.Heading',background=C.PRIMARY_SOFT,foreground=C.PRIMARY_DARK,font=(FONT,12,'bold'))
        style.map(style_name,background=[('selected',C.PRIMARY)],foreground=[('selected',C.SURFACE)])
        for name,cols in columns.items():
            frame=self.tabs.add(name);frame.grid_columnconfigure(0,weight=1)
            if name in {'General','Supervisores','Gestores','Histórico'}:
                canvas=Canvas(frame,height=270,background=C.SURFACE,highlightthickness=0);canvas.grid(row=0,column=0,sticky='ew',pady=(5,10));self.charts[name]=canvas
                canvas.bind('<Configure>',lambda event:self.schedule_charts())
            tree=ttk.Treeview(frame,columns=cols,show='headings',height=8,style=style_name)
            for col in cols:tree.heading(col,text=col);tree.column(col,width=160,minwidth=100)
            tree.grid(row=1,column=0,sticky='ew');self.tables[name]=tree
            tree.bind('<<TreeviewSelect>>',lambda event,table=tree:self.show_detail(table))
            scroll=ttk.Scrollbar(frame,orient='vertical',command=tree.yview);scroll.grid(row=1,column=1,sticky='ns');tree.configure(yscrollcommand=scroll.set)
            scrollx=ttk.Scrollbar(frame,orient='horizontal',command=tree.xview);scrollx.grid(row=2,column=0,sticky='ew');tree.configure(xscrollcommand=scrollx.set)
        controls=ctk.CTkFrame(self.content_frame,fg_color=C.PRIMARY_SOFT);controls.grid(row=2,column=0,sticky='ew',pady=8)
        self.person_search=ctk.CTkEntry(controls,placeholder_text='Buscar persona en gráficas',fg_color=C.SURFACE,text_color=C.TEXT_PRIMARY,width=240);self.person_search.pack(side='left',padx=8,pady=8)
        self._button(controls,'Buscar',self.search_chart,80).pack(side='left')
        self._button(controls,'Gráfica anterior',lambda:self.navigate_chart(-1),130).pack(side='left',padx=8)
        self._button(controls,'Gráfica siguiente',lambda:self.navigate_chart(1),130).pack(side='left')
        self.chart_label=ctk.CTkLabel(self.content_frame,text='Sin datos',font=(FONT,12),text_color=C.TEXT_SECONDARY,anchor='w',justify='left',wraplength=850)
        self.chart_label.grid(row=3,column=0,sticky='ew',padx=8,pady=(0,8))
        self.detail=ctk.CTkLabel(self.content_frame,text='Seleccione una fila para leer su detalle completo.',font=(FONT,12),text_color=C.TEXT_PRIMARY,justify='left',anchor='w',wraplength=850)
        self.detail.grid(row=4,column=0,sticky='ew',padx=12,pady=8)

    def show_detail(self,tree):
        selected=tree.selection()
        if selected:self.detail.configure(text='\n'.join(str(k)+': '+str(v) for k,v in zip(tree['columns'],tree.item(selected[0],'values'))))

    def resize(self,event):
        width=max(500,event.width);self._layout_cards(6 if width>=1450 else 4 if width>=850 else 3)
        self.summary.configure(wraplength=width-40);self.status.configure(wraplength=width-40);self.detail.configure(wraplength=width-50)
        # A visible section selector remains available on narrow windows.
        button=getattr(self.tabs,'_segmented_button',None)
        if button is not None:
            if width<1200:button.grid_remove()
            else:button.grid(row=0,column=0,sticky='nswe',padx=10)
        self.schedule_charts()

    def _tab_changed(self):
        self.section.set(self.tabs.get());self.tabs.configure(height=610 if self.tabs.get() in self.charts else 330);self.page=0;self.refresh(preserve_page=True)

    def set_section(self,name):
        self.section.set(name);self.tabs.set(name);self.tabs.configure(height=610 if name in self.charts else 330);self.page=0;self.refresh(preserve_page=True);self.schedule_charts()

    def schedule_charts(self):
        if self.render_id is not None:self.after_cancel(self.render_id)
        self.render_id=self.after(120,self.render_charts)

    def search_chart(self):self.chart_page=0;self.render_charts()
    def navigate_chart(self,step):self.chart_page=max(0,self.chart_page+step);self.render_charts()
    def navigate(self,step):
        count=len(getattr(self,'table_rows',{}).get(self.tabs.get(),[]))
        self.page=min(max(0,(count-1)//self.page_size),max(0,self.page+step));self.refresh(preserve_page=True)

    def start_job(self,work):
        if self.busy:return
        self.busy=True;self.cancel.clear();self.import_button.configure(state='disabled');self.export_button.configure(state='disabled')
        def worker():
            try:self.queue.put(('done',work()))
            except Exception as error:self.queue.put(('error',str(error)))
        Thread(target=worker,daemon=True).start()

    @view_permission('reports')
    def import_files(self):
        paths=filedialog.askopenfilenames(parent=self,title='Checkpoints históricos',filetypes=[('Checkpoint JSON','*.json')])
        if paths:self.start_job(lambda:('loaded',H.load(paths,cancel=self.cancel,progress=lambda n,total,count:self.queue.put(('progress',f'Archivo {n}/{total} · {count} evaluaciones')))))

    def poll(self):
        try:
            while True:
                kind,data=self.queue.get_nowait()
                if kind=='progress':self.status.configure(text=data);continue
                self.busy=False;self.import_button.configure(state='normal');self.export_button.configure(state='normal')
                if kind=='error':self.status.configure(text=data);messagebox.showerror('Reportes',data,parent=self);continue
                operation,payload=data
                if operation=='loaded':self.load_dataset(payload)
                else:
                    unavailable=payload.get('unavailable_formats') or []
                    text='Exportación terminada: '+payload['directory']
                    if unavailable:
                        text+=' | No generado: '+'; '.join(item['message'] for item in unavailable)
                        messagebox.showwarning('Reportes',text,parent=self)
                    self.status.configure(text=text)
        except Empty:pass
        if not self._destroyed:self.poll_id=self.after(100,self.poll)

    def load_dataset(self,payload):
        self.dataset=payload
        for key,widget in self.filters.items():
            values=sorted({r[key] for r in payload['evaluations']}) if key not in {'checkpoint'} else [s['name'] for s in payload['sources']]
            widget.configure(values=['Todos']+values);widget.set('Todos')
        self.supervisor_list.delete(0,END)
        for name in sorted({r['supervisor'] for r in payload['calls']}):self.supervisor_list.insert(END,name)
        self.refresh()
        if self.on_loaded:self.on_loaded(payload)

    def refresh(self,*,preserve_page=False):
        if not preserve_page:self.page=0
        if not self.dataset:return
        try:
            filters={key:('' if widget.get()=='Todos' else widget.get()) for key,widget in self.filters.items()}
            self.selection=H.selection(self.dataset,**filters,date_from=self.start.get(),date_to=self.end.get())
            self.rows=self.selection['calls'];groups=H.groups(self.rows,self.configuration());m=metrics(self.rows)
        except (ValueError,TypeError) as error:messagebox.showerror('Filtros',str(error),parent=self);return
        self.detail.configure(text='Seleccione una fila para leer su detalle completo.')
        values={**m,'evaluations':len(self.selection['evaluations']),'approval':m['percentages']['approval']['value']}
        for key,(label,detail) in self.cards.items():
            value=values.get(key);suffix=' %' if key=='approval' and value is not None else ''
            label.configure(text=shown(value)+suffix)
            text=f"{m['calls']} llamadas seleccionadas"
            if key=='quality_average':text=f"Suma {m['quality_sum']:g} / {m['average_denominator']} puntajes válidos"
            elif key=='approval':text=f"{m['approved_conclusive']} / {m['conclusive']} concluyentes"
            elif key=='review':text=f"{m['review']} / {m['calls']} únicas · {shown(m['percentages']['review']['value'])} %"
            elif key=='severe':text='Clasificación guardada; consultar acreditación'
            elif key=='without_excel':text=f"{m['coverage']['excel_linked']['not_available']} vínculos NO DISPONIBLES"
            elif key=='corrected_labels':text=f"Humanas acreditadas: {shown(m['human_confirmed_corrections'])}"
            detail.configure(text=text)
        self.summary.configure(text=f"{m['calls']} llamadas únicas · {len(self.selection['evaluations'])} evaluaciones conservadas · {len(self.selection['sources'])} checkpoints · {m['excluded_calls']} excluidas del promedio")
        self.table_rows={name:[] for name in self.tables}
        add=lambda name,values:self.table_rows[name].append(values)
        for key in ('calls','conclusive','quality_average','average_denominator','quality_sum','not_approved','review','severe','minor','technical_errors','without_excel','corrected_labels','human_confirmed_corrections','excluded_calls'):
            add('General',({'calls':'Llamadas únicas','conclusive':'Evaluaciones concluyentes','quality_average':'Promedio de calidad concluyente','average_denominator':'Denominador del promedio','quality_sum':'Suma de puntajes válidos','not_approved':'No aprobadas','review':'REVISAR','severe':'Graves registradas','minor':'Fallas mínimas','technical_errors':'Errores técnicos','without_excel':'Sin relación válida Excel','corrected_labels':'Etiquetas automáticas','human_confirmed_corrections':'Correcciones humanas acreditadas','excluded_calls':'Excluidas del promedio'}[key],shown(m[key]),'','','Selección actual; resultados guardados'))
        for key,ratio in m['percentages'].items():add('General',(('Aprobación concluyente' if key=='approval' else 'REVISAR')+' %',shown(ratio['value']),ratio['numerator'],ratio['denominator'],ratio['population']))
        for reason,count in m['exclusion_reasons'].items():add('General',('Exclusión: '+reason,count,'','','Una llamada puede tener varias exclusiones'))
        for state,count in m['hostility_states'].items():add('General',(state,count,'','','No confundir ausencia de datos con ausencia de hostilidad'))
        for category,count in m['review_categories'].items():add('REVISAR',('TOTAL CATEGORÍA','',category,'',f'{count} llamadas únicas (categorías no sumables)','',''))
        gestores=defaultdict(list)
        for r in self.rows:gestores[r['gestor']].append(r)
        for name,buckets in [('Supervisores',groups),('Gestores',gestores)]:
            for group,rs in buckets.items():
                v=metrics(rs);ratio=v['percentages']['approval']
                line=(group,len(rs),v['conclusive'],shown(v['quality_average']),shown(ratio['value']),f"{ratio['numerator']}/{ratio['denominator']}",v['review'],v['severe'])
                add(name,line+((v['minor'],v['corrected_labels']) if name=='Gestores' else (v['corrected_labels'],))+(v['dictamination_discrepancies'],v['dictamination_not_available'],shown(v['evidenced_strength_calls'])))
        for record in _common(self.rows,()):add('Errores recurrentes',record)
        repeats=Counter((r['gestor'],f) for r in self.rows for f in {x['code'] for x in r['grave_findings']})
        for r in self.rows:
            d=r['dictamination'];quotes=' | '.join(e['quote'] for e in d['evidence'])
            add('Dictaminación',(r['file'],shown(d['registered']),shown(d['detected']),d['final_label'],shown(d['proposed_correction']),shown(d['applied_correction']),d['human_state'],quotes or ND,d['reason']+' · '+d['attribution']))
            if r['classification']=='REVISAR':
                for f in r['review_findings']:add('REVISAR',(r['file'],r['gestor'],' | '.join(f['categories']),f['code'],f['reason'],f['review_route'],' | '.join(e['quote'] for e in f['evidence']) or ND))
            for f in r['grave_findings']:add('Graves',(r['file'],r['gestor'],r['supervisor'],r['mora'],r['classification'],f['code'],f['rule'],f['evidence'],r['score'],f['state'],repeats[(r['gestor'],f['code'])],f['priority']))
        for h in self.selection['history']:add('Histórico',(h['file'],h['before']['version'],h['after']['version'],timestamp_label(h['before']['evaluation_timestamp']),timestamp_label(h['after']['evaluation_timestamp']),h['before']['classification'],h['after']['classification'],h['before']['score'],h['after']['score'],h['verification'],h['comparable_rules']))
        for name,value in m['coverage'].items():add('Cobertura',(name,value['available'],value['negative'],value['not_available'],value['percentage']['denominator'],shown(value['percentage']['value'])))
        for s in self.selection['sources']:add('Fuentes',(s['name'],s['sha256'],s.get('selected_evaluations',s['calls']),s['version'],' | '.join(w for w in self.selection['warnings'] if s['name'] in w) or 'Sin advertencias adicionales'))
        for name,tree in self.tables.items():
            tree.delete(*tree.get_children());records=self.table_rows[name]
            for row in records[self.page*self.page_size:(self.page+1)*self.page_size]:tree.insert('',END,values=tuple(shown(v) for v in row))
        count=len(self.table_rows[self.tabs.get()]);self.page_label.configure(text=f'Página {self.page+1} · hasta {self.page_size} filas / tabla · {count} filas en esta sección')
        self.status.configure(text=f"{len(self.selection['warnings'])} advertencias de procedencia. {m['excluded_calls']} excluidas del promedio. Consulte Fuentes y Cobertura. Nada se redictamina.")
        self.schedule_charts()

    def render_charts(self):
        self.render_id=None
        if not self.dataset or not self.selection:return
        m=metrics(self.rows)
        self.draw(self.charts['General'],list(m['classifications'].items()),'Distribución de resultados guardados')
        groups=H.groups(self.rows,self.configuration());gestores=defaultdict(list)
        for r in self.rows:gestores[r['gestor']].append(r)
        query=normalized(self.person_search.get())
        for name,buckets in [('Supervisores',groups),('Gestores',gestores)]:
            values=[(g,metrics(rs)['quality_average']) for g,rs in buckets.items() if query in normalized(g)]
            pages=max(1,ceil(len(values)/self.chart_size));page=min(self.chart_page,pages-1)
            self.draw(self.charts[name],values[page*self.chart_size:(page+1)*self.chart_size],f'Promedios descriptivos · página {page+1}/{pages}',100)
        timeline=historical_metrics(self.selection,{r['call_key'] for r in self.rows})
        self.draw_trends(self.charts['Histórico'],[('Selección',timeline)])
        self.chart_label.configure(text='Gráficas paginadas y búsqueda: todas las personas están disponibles. Los checkpoints comparan evaluaciones guardadas, no mejoras de desempeño.\nFiltre un gestor para su evolución; revise cohortes, fechas y reglas antes de comparar.')

    @staticmethod
    def draw(canvas,values,title='',maximum=None):
        canvas.delete('all');width=max(600,canvas.winfo_width());height=270
        canvas.create_text(16,15,text=title,anchor='w',fill=C.PRIMARY_DARK,font=(FONT,14,'bold'))
        scale=maximum or max([v for _,v in values if v is not None] or [1]) or 1
        left=min(300,width*.35);plot=max(130,width-left-180)
        if not values:canvas.create_text(20,65,text=ND,anchor='w',fill=C.TEXT_SECONDARY,font=(FONT,14));return
        for i,(name,value) in enumerate(values):
            y=45+i*27
            canvas.create_text(16,y+9,text=str(name)[:42],anchor='w',fill=C.TEXT_PRIMARY,font=(FONT,12))
            if value is not None:canvas.create_rectangle(left,y,left+plot*value/scale,y+18,fill=C.PRIMARY,outline='')
            canvas.create_text(left+plot+8,y+9,text=shown(value),anchor='w',fill=C.PRIMARY_DARK,font=(FONT,12))
        canvas.create_text(left,255,text=f'Escala: 0 a {scale:g}',anchor='w',fill=C.TEXT_SECONDARY,font=(FONT,11))

    @staticmethod
    def draw_trends(canvas,groups):
        canvas.delete('all');width=max(600,canvas.winfo_width())
        canvas.create_text(16,16,text='Comparación de evaluaciones por checkpoint',anchor='w',fill=C.PRIMARY_DARK,font=(FONT,14,'bold'))
        timeline=groups[0][1] if groups else []
        canvas.create_line(55,50,55,210,width-40,210,fill=C.BORDER_LIGHT)
        for score in (0,50,100):canvas.create_text(30,210-score*1.45,text=str(score),fill=C.TEXT_SECONDARY,font=(FONT,11))
        for i,t in enumerate(timeline):
            x=70+(width-130)*i/max(1,len(timeline)-1);value=t['metrics']['quality_average']
            if value is not None:
                y=210-value*1.45;canvas.create_oval(x-5,y-5,x+5,y+5,fill=C.PRIMARY,outline=C.PRIMARY)
            if i%max(1,ceil(len(timeline)/6))==0:canvas.create_text(x,230,text=t['version'][:18]+'\nn='+str(t['metrics']['conclusive']),fill=C.TEXT_PRIMARY,font=(FONT,10))
        if not timeline:canvas.create_text(70,95,text=ND,anchor='w',fill=C.TEXT_SECONDARY)
        canvas.create_text(16,263,text='Puntos sin conexión: cambios de versión o población no acreditan una tendencia de desempeño.',anchor='w',fill=C.TEXT_SECONDARY,font=(FONT,11))

    @view_permission('reports')
    def export(self):
        if not self.selection or not self.rows:messagebox.showinfo('Reportes','Seleccione una población con registros.',parent=self);return
        formats=tuple(k for k,v in self.formats.items() if v.get())
        if not formats:messagebox.showinfo('Reportes','Seleccione al menos un formato.',parent=self);return
        directory=filedialog.askdirectory(parent=self,title='Carpeta privada de exportación')
        if directory:
            from app.services.historical_report_exports import generate
            dataset=self.selection;configuration=self.configuration()
            self.start_job(lambda:('exported',generate(dataset,directory,groups=configuration,formats=formats,cancel=self.cancel)))

    def destroy(self):
        self._destroyed=True;self.cancel.set()
        for token in (self.poll_id,self.render_id):
            if token is not None:self.after_cancel(token)
        super().destroy()
