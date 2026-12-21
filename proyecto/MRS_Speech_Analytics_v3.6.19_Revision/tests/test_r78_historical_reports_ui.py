"""Actual Tk widget contracts; only runs where a display is available."""
import os
import pytest
pytestmark=pytest.mark.skipif(not os.environ.get('DISPLAY') and os.name!='nt',reason='Actual display unavailable; not simulated')


def test_real_reports_tab_retains_project_and_paginates(tmp_path):
    import json
    import customtkinter as ctk
    from app.ui.views.reports_view import ReportsView
    from app.services.historical_report_service import HistoricalReportService as H
    items=[{'relation':{'archivo_original':f'2026122012{i:04d}_synthetic.wav','gestor':'Synthetic','supervisor':'Lucía'},
        'status':'completado','compliance_score':90,'classification':{'clasificacion':'APROBADO'}} for i in range(235)]
    path=tmp_path/'checkpoint.json';path.write_text(json.dumps({'items':items}))
    root=ctk.CTk();root.geometry('1500x950')
    try:
        panel=ReportsView(root);panel.pack(fill='both',expand=True);root.update()
        assert panel.report_tabs.tab('Proyecto actual') is not None
        view=panel.historical_panel;view.dataset=H.load([path]);view.refresh();root.update()
        assert len(view.tables['Dictaminación'].get_children())==200
        view.set_section('Dictaminación');view.navigate(1);root.update();assert len(view.tables['Dictaminación'].get_children())==35
        assert '235 llamadas únicas' in view.summary.cget('text')
        view.set_section('General');view.navigate(1);assert view.page==0
        first=view.tables['General'].get_children()[0];view.tables['General'].selection_set(first)
        view.tables['General'].event_generate('<<TreeviewSelect>>');root.update()
        assert 'Llamadas únicas' in view.detail.cget('text')
        view.filters['gestor'].set('Nobody');view.refresh();assert len(view.rows)==0
        assert view.detail.cget('text')=='Seleccione una fila para leer su detalle completo.'
    finally:root.destroy()


def test_actual_controls_fit_a_narrow_reports_view():
    import customtkinter as ctk
    from app.ui.views.reports_view import ReportsView
    root=ctk.CTk();root.geometry('900x760')
    try:
        view=ReportsView(root);view.pack(fill='both',expand=True);root.update()
        view.historical_panel.toggle_groups();root.update()
        found=[]
        def visit(widget):
            for child in widget.winfo_children():
                if isinstance(child,ctk.CTkButton) and child.cget('text') in {'Aplicar','Guardar grupos'}:
                    found.append(child);assert child.winfo_width()>=70
                    assert child.winfo_rootx()+child.winfo_width()<=root.winfo_rootx()+root.winfo_width()
                visit(child)
        visit(view);assert len(found)==2
    finally:root.destroy()


def test_visual_groups_and_format_controls_no_json_editing(tmp_path,monkeypatch):
    import customtkinter as ctk
    from app.ui.views.historical_reports_panel import HistoricalReportsPanel
    from app.services import report_supervisor_groups as G
    monkeypatch.setattr(G,'path',lambda:tmp_path/'groups.json')
    root=ctk.CTk();root.geometry('1366x768')
    try:
        panel=HistoricalReportsPanel(root);panel.pack(fill='both',expand=True);root.update()
        assert not hasattr(panel,'group_entry')
        assert set(panel.formats)=={'xlsx','pptx','docx','pdf'}
        assert panel.cget('fg_color')=='#FFFFFF'
        panel.toggle_groups();panel.supervisor_list.selection_set(0,1)
        panel.group_name.insert(0,'Equipo de prueba');panel.assign_group();panel.save_groups()
        assert 'Equipo de prueba' in G.load()
        panel.toggle_groups();root.update()
    finally:root.destroy()
