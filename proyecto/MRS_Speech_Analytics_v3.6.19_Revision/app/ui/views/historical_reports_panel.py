"""Reports tab: asynchronous import/export, unique calls and retained evaluations."""
import json
from queue import Queue,Empty
from threading import Event,Thread
from tkinter import filedialog,messagebox,ttk,Canvas
import customtkinter as ctk
from app.services.consolidated_report_service import _common
from app.services.access_service import view_permission
from app.services.historical_report_service import HistoricalReportService as H,DEFAULT_GROUPS,metrics,historical_metrics


class HistoricalReportsPanel(ctk.CTkFrame):
    def __init__(self,parent):
        super().__init__(parent,fg_color='transparent')
        self.dataset=None;self.rows=[];self.queue=Queue();self.cancel=Event();self.busy=False;self.page=0;self.page_size=200;self.poll_id=None
        self.grid_columnconfigure(0,weight=1);self.grid_rowconfigure(4,weight=1)
        bar=ctk.CTkFrame(self);bar.grid(row=0,column=0,sticky='ew',padx=8,pady=8)
        self.import_button=ctk.CTkButton(bar,text='Importar checkpoints',command=self.import_files);self.import_button.pack(side='left',padx=8,pady=8)
        self.export_button=ctk.CTkButton(bar,text='Exportar Excel / PPT / Word / PDF',command=self.export);self.export_button.pack(side='left',padx=8)
        ctk.CTkButton(bar,text='Cancelar operación',command=self.cancel.set,width=130).pack(side='right',padx=8)
        filters=ctk.CTkFrame(self);filters.grid(row=1,column=0,sticky='ew',padx=8)
        self.filters={}
        people=ctk.CTkFrame(filters,fg_color='transparent');people.pack(fill='x',pady=3)
        period=ctk.CTkFrame(filters,fg_color='transparent');period.pack(fill='x',pady=3)
        for key,title in [('gestor','Gestor'),('supervisor','Supervisor'),('mora','Mora')]:
            ctk.CTkLabel(people,text=title).pack(side='left',padx=(8,3))
            combo=ctk.CTkComboBox(people,values=['Todos'],width=140,command=lambda _:self.refresh());combo.set('Todos');combo.pack(side='left');self.filters[key]=combo
        self.start=ctk.CTkEntry(period,placeholder_text='Desde dd/mm/aaaa',width=145);self.start.pack(side='left',padx=8)
        self.end=ctk.CTkEntry(period,placeholder_text='Hasta dd/mm/aaaa',width=145);self.end.pack(side='left')
        ctk.CTkButton(period,text='Aplicar',width=75,command=self.refresh).pack(side='left',padx=8)
        self.summary=ctk.CTkLabel(self,text='Importe varios lotes. Se conservan las evaluaciones y se cuentan llamadas únicas.',anchor='w',wraplength=1100)
        self.summary.grid(row=2,column=0,sticky='ew',padx=16,pady=8)
        navigation=ctk.CTkFrame(self,fg_color='transparent');navigation.grid(row=3,column=0,sticky='ew',padx=16)
        ctk.CTkButton(navigation,text='Página anterior',width=125,command=lambda:self.navigate(-1)).pack(side='left')
        ctk.CTkButton(navigation,text='Página siguiente',width=125,command=lambda:self.navigate(1)).pack(side='left',padx=8)
        self.page_label=ctk.CTkLabel(navigation,text='Tablas paginadas · 200 filas por página',wraplength=300,justify='left');self.page_label.pack(side='left',expand=True,fill='x')
        self.chart_mode=ctk.CTkOptionMenu(navigation,values=['Promedio por persona','Evolución por checkpoint'],command=lambda _:self.refresh());self.chart_mode.pack(side='right')
        self.tabs=ctk.CTkTabview(self,height=440);self.tabs.grid(row=4,column=0,sticky='nsew',padx=8)
        self.tables={}
        columns={
            'General':('Resultado','Llamadas'),
            'Supervisores':('Grupo','Llamadas','Promedio concluyente','REVISAR','Graves'),
            'Gestores':('Gestor','Llamadas','Promedio concluyente','REVISAR','Graves'),
            'Dictaminación':('Audio','Calidad','Registrado','Detectado','Motivo / evidencia pendiente'),
            'Histórico':('Audio','Versión anterior','Versión posterior','Anterior','Posterior','Verificación'),
            'Errores recurrentes':('Código','Categoría','Llamadas','Graves','Motivo reportado'),
            'REVISAR':('Audio','Gestor','Motivo','Cronología ambigua'),
            'Fuentes':('Archivo','SHA-256','Evaluaciones','Versión')}
        for name,cols in columns.items():
            frame=self.tabs.add(name);frame.grid_rowconfigure(1,weight=1);frame.grid_columnconfigure(0,weight=1)
            if name in {'General','Supervisores','Gestores','Histórico'}:
                canvas=Canvas(frame,height=150,background='#f6f8fc',highlightthickness=0);canvas.grid(row=0,column=0,sticky='ew');setattr(self,'chart_'+name,canvas)
            tree=ttk.Treeview(frame,columns=cols,show='headings',height=9)
            for col in cols:tree.heading(col,text=col);tree.column(col,width=160,minwidth=90)
            tree.grid(row=1,column=0,sticky='nsew');scroll=ttk.Scrollbar(frame,orient='vertical',command=tree.yview);scroll.grid(row=1,column=1,sticky='ns');tree.configure(yscrollcommand=scroll.set)
            horizontal=ttk.Scrollbar(frame,orient='horizontal',command=tree.xview);horizontal.grid(row=2,column=0,sticky='ew');tree.configure(xscrollcommand=horizontal.set)
            self.tables[name]=tree
        footer=ctk.CTkFrame(self);footer.grid(row=5,column=0,sticky='ew',padx=8,pady=8)
        ctk.CTkLabel(footer,text='Grupos (JSON):').pack(side='left',padx=8)
        self.group_entry=ctk.CTkEntry(footer,width=400);self.group_entry.insert(0,json.dumps(DEFAULT_GROUPS,ensure_ascii=False));self.group_entry.pack(side='left')
        ctk.CTkButton(footer,text='Actualizar grupos',width=135,command=self.refresh).pack(side='left',padx=8)
        self.status=ctk.CTkLabel(self,text='Sin archivos. No se retranscriben ni redictaminan llamadas.',anchor='w',wraplength=1100);self.status.grid(row=6,column=0,sticky='ew',padx=16)
        self.poll_id=self.after(100,self.poll)
        self.bind('<Configure>',self.resize_text)
    def resize_text(self,event):
        self.summary.configure(wraplength=max(250,event.width-40))
        self.status.configure(wraplength=max(250,event.width-40))
        self.page_label.configure(wraplength=max(150,event.width-550))
    def start_job(self,work):
        if self.busy:return
        self.busy=True;self.cancel.clear();self.import_button.configure(state='disabled');self.export_button.configure(state='disabled')
        def worker():
            try:self.queue.put(('done',work()))
            except Exception as e:self.queue.put(('error',str(e)))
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
                if operation=='loaded':
                    self.dataset=payload
                    for key,widget in self.filters.items():widget.configure(values=['Todos']+sorted({r[key] for r in payload['calls']}));widget.set('Todos')
                    self.refresh()
                else:self.status.configure(text='Exportación terminada: '+payload['directory'])
        except Empty:pass
        if self.winfo_exists():self.poll_id=self.after(100,self.poll)
    def configuration(self):
        value=json.loads(self.group_entry.get());H.groups(self.rows,value);return value
    def navigate(self,step):
        self.page=max(0,self.page+step);self.refresh(preserve_page=True)
    def refresh(self,*,preserve_page=False):
        if not preserve_page:self.page=0
        if not self.dataset:return
        try:
            self.rows=H.select(self.dataset,**{k:('' if w.get()=='Todos' else w.get()) for k,w in self.filters.items()},date_from=self.start.get(),date_to=self.end.get())
            groups=H.groups(self.rows,self.configuration());m=metrics(self.rows)
        except (ValueError,TypeError) as e:messagebox.showerror('Filtros',str(e),parent=self);return
        self.summary.configure(text=f"{m['calls']} llamadas únicas · {len(self.dataset['evaluations'])} evaluaciones conservadas · Promedio concluyente: {m['quality_average'] if m['quality_average'] is not None else 'NO EVALUABLE'} · REVISAR: {m['review']} · Graves: {m['severe']} · Mínimas: {m['minor']} · Hostilidad reportada: {m['hostility']} · Etiquetas corregidas: {m['corrected_labels']}")
        for tree in self.tables.values():tree.delete(*tree.get_children())
        counts={name:0 for name in self.tables}
        def insert(name,values):
            index=counts[name];counts[name]+=1
            if self.page*self.page_size <= index < (self.page+1)*self.page_size:self.tables[name].insert('', 'end', values=values)
        for k,v in m['classifications'].items():insert('General',(k,v))
        for record in _common(self.rows,()):insert('Errores recurrentes',record)
        gestores={g:[r for r in self.rows if r['gestor']==g] for g in sorted({r['gestor'] for r in self.rows})}
        for name,buckets in [('Supervisores',groups),('Gestores',gestores)]:
            for group,rs in buckets.items():
                v=metrics(rs);insert(name,(group,len(rs),v['quality_average'] if v['quality_average'] is not None else 'NO EVALUABLE',v['review'],v['severe']))
            # Quality bars by person/group; no inconclusive score is converted to zero.
            if self.chart_mode.get()=='Evolución por checkpoint':
                self.draw_trends(getattr(self,'chart_'+name),[(g,historical_metrics(self.dataset,{r['call_key'] for r in rs})) for g,rs in list(buckets.items())[:6]])
            else:self.draw(getattr(self,'chart_'+name),[(g,metrics(rs)['quality_average']) for g,rs in buckets.items()],100)
        self.draw(self.chart_General,list(m['classifications'].items()))
        selected={r['call_key'] for r in self.rows}
        self.draw_trends(self.chart_Histórico,[('Selección',historical_metrics(self.dataset,selected))])
        for r in self.rows:
            insert('Dictaminación',(r['file'],r['classification'],r['recorded_status'],r['detected_status'] or 'SIN EVIDENCIA GUARDADA',r['review_reason']))
            if r['classification']=='REVISAR' or r['ambiguous_history']:insert('REVISAR',(r['file'],r['gestor'],r['review_reason'],r['ambiguous_history']))
        for h in self.dataset['history']:
            if h['call_key'] in selected:insert('Histórico',(h['file'],h['before']['version'],h['after']['version'],h['before']['classification'],h['after']['classification'],h['verification']))
        for s in self.dataset['sources']:insert('Fuentes',(s['name'],s['sha256'],s['calls'],s['version']))
        self.page_label.configure(text=f'Página {self.page+1} · 200 filas por tabla · Máximo {max(counts.values(),default=0)} filas. Gráficas: primeras 6 personas; use filtros para seleccionar.')
        self.status.configure(text=f"{len(self.dataset['warnings'])} advertencias de procedencia. Cambios automáticos ≠ mejoras verificadas. Las exportaciones incluyen el detalle completo.")
    @staticmethod
    def draw(canvas,values,maximum=None):
        canvas.delete('all');plot_width=max(150,canvas.winfo_width()-410);values=values[:6];scale=maximum or max([v for _,v in values if v is not None] or [1]) or 1
        for i,(name,value) in enumerate(values):
            y=8+i*23;canvas.create_text(10,y+8,text=name,anchor='w',fill='#162c4a')
            if value is not None:canvas.create_rectangle(270,y,270+min(plot_width,plot_width*value/scale),y+17,fill='#3069a6',outline='')
            canvas.create_text(280+plot_width,y+8,text=str(value) if value is not None else 'NO EVALUABLE',anchor='w',fill='#162c4a')
    @staticmethod
    def draw_trends(canvas,groups):
        canvas.delete('all');right=max(400,canvas.winfo_width()-190);canvas.create_line(50,10,50,115,right,115,fill='#64748b')
        for value in (0,50,100):canvas.create_text(24,115-value,text=str(value),fill='#162c4a')
        colors=['#3069a6','#a16207','#166534','#7e22ce','#be123c','#0e7490']
        for group_index,(name,timeline) in enumerate(groups[:6]):
            previous=None;color=colors[group_index]
            for i,row in enumerate(timeline):
                x=65+(right-90)*i/max(1,len(timeline)-1);value=row['metrics']['quality_average']
                if value is None:previous=None;continue
                y=115-value
                if previous:canvas.create_line(*previous,x,y,fill=color,width=2)
                canvas.create_oval(x-3,y-3,x+3,y+3,fill=color,outline=color);previous=(x,y)
            canvas.create_text(70+group_index*175,135,text=name,anchor='w',fill=color)
        canvas.create_text(right+10,45,text='Checkpoints →\nCambios automáticos\nSin adjudicación humana',anchor='w',fill='#64748b')

    @view_permission('reports')
    def export(self):
        if not self.dataset:messagebox.showinfo('Reportes','Importe checkpoints primero.',parent=self);return
        try:configuration=self.configuration()
        except (ValueError,TypeError) as e:messagebox.showerror('Grupos',str(e),parent=self);return
        directory=filedialog.askdirectory(parent=self,title='Carpeta privada de exportación')
        if directory:
            from app.services.historical_report_exports import generate
            dataset=self.dataset;rows=list(self.rows)
            self.start_job(lambda:('exported',generate(dataset,directory,rows=rows,groups=configuration,cancel=self.cancel)))
    def destroy(self):
        self.cancel.set()
        if self.poll_id is not None:self.after_cancel(self.poll_id)
        super().destroy()
