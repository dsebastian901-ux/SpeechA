from pathlib import Path
from types import SimpleNamespace
import sys
import pytest
from app import admin_entry as E


def test_admin_gate_precedes_import_and_execution(monkeypatch):
    from app.services import access_service as A
    def deny():raise PermissionError('operator cannot use reviews')
    monkeypatch.setattr(A,'require_admin_tool',deny)
    monkeypatch.setattr(E.importlib,'import_module',lambda *a:pytest.fail('Do not import a denied tool'))
    with pytest.raises(PermissionError):E.dispatch(['--mrs-admin-tool','reanalyze_checkpoint','--help'])


@pytest.mark.parametrize('name',['os','../reanalyze_checkpoint','C:/other.py','tools.reanalyze_checkpoint','', '__main__'])
def test_no_arbitrary_module_or_python_entry(name):
    with pytest.raises(ValueError):E.dispatch(['--mrs-admin-tool',name])


def test_admin_arguments_and_exit_status_are_preserved_and_restored(monkeypatch):
    from app.services import access_service as A
    events=[];original=sys.argv
    monkeypatch.setattr(A,'require_admin_tool',lambda:events.append('authorized'))
    def load(name):
        events.append(name)
        def run():assert sys.argv==['reanalyze_checkpoint','--checkpoint','C:/Path with spaces/input.json'];return 7
        return SimpleNamespace(main=run)
    monkeypatch.setattr(E.importlib,'import_module',load)
    assert E.dispatch(['--mrs-admin-tool','reanalyze_checkpoint','--checkpoint','C:/Path with spaces/input.json'])==7
    assert events==['authorized','tools.reanalyze_checkpoint']and sys.argv is original
    assert E.dispatch([])is None


def test_every_existing_admin_tool_is_in_the_frozen_registry():
    folder=Path(__file__).resolve().parents[1]/'tools'
    required={p.stem for p in folder.glob('*.py')if 'require_admin_tool()'in p.read_text()}
    assert required==set(E.ADMIN_TOOLS)
    for name in required:assert callable(__import__('importlib').import_module('tools.'+name).main)


def test_portable_launchers_never_require_external_python(tmp_path):
    E.tool_launchers(tmp_path)
    assert len(list(tmp_path.glob('*.cmd')))==len(E.TOOL_LAUNCHERS)
    for p in tmp_path.glob('*.cmd'):
        s=p.read_text();assert 'MRS-Speech-Analytics.exe'in s and 'start "" /wait'in s
        assert '--mrs-admin-tool '+' '.join(E.TOOL_LAUNCHERS[p.stem])+' %*'in s and 'python'not in s.lower()


def test_legacy_administrative_shortcuts_keep_every_preset_option():
    import re
    source=Path(__file__).resolve().parents[1]
    for path in source.glob('*.bat'):
        matches=re.findall(r'tools\\(\w+)\.py([^\r\n]*)',path.read_text())
        for name, arguments in matches:
            if name in E.ADMIN_TOOLS:
                assert E.TOOL_LAUNCHERS[path.stem]==(name,*arguments.split())
    assert {a[0]for a in E.TOOL_LAUNCHERS.values()}==set(E.ADMIN_TOOLS)


def test_current_unknown_debtor_email_requires_literal_or_spoken_digit_one():
    from app.services.arco_official_channel import unknown_debtor_email as email
    assert email('Gestor: Envíe al correo privacidad1@bradesco.com.mx.')
    assert email('Gestor: El correo es privacidad uno arroba bradesco punto com punto mx.')
    for s in ['Gestor: Envíe al correo privacidad@bradesco.com.mx.','Tercero: Es privacidad1@bradesco.com.mx.',
              'Gestor: No envíe a privacidad1@bradesco.com.mx.','Gestor: privacidad1@bradesco.com.mx.ejemplo.com']:
        assert not email(s)


def test_id_and_property_proof_belong_to_line_owner_not_debtor():
    from app.services.arco_validation import assess_arco
    base='Gestor: Para ejercer sus derechos ARCO envíe '
    good=assess_arco(base+'su ID oficial y un comprobante que acredite propiedad de la línea.',email_given=True)
    assert good['complete_procedure']and good['both_documents_requested']
    wrong=assess_arco(base+'INE del deudor y un comprobante de la línea.',email_given=True)
    assert wrong['owner_document_mismatch']and not wrong['complete_procedure']


def test_latest_operator_arco_criterion_is_limited_to_unknown_debtor():
    from app.services.analytics_service import AnalyticsService as A
    relation={'estatus_grabacion':'NO CONOCEN A DEUDOR'}
    text=('Habla MRS. No lo conozco. Puede ejercer sus derechos ARCO. Tengo dos años con esta línea. '
          'Envíe identificación oficial y comprobante de teléfono a privacidad1@bradesco.com.mx.')
    good=A.calculate_basic_compliance(text,relation)
    assert good['arco_validation']['valid']
    wrong=A.calculate_basic_compliance(text.replace('privacidad1@','privacidad@'),relation)
    assert not wrong['arco_validation']['valid']and not wrong['arco_validation']['email_given']
    holder=A.calculate_basic_compliance('Habla MRS. Soy yo. Quiero cancelar mi tarjeta.',{})
    assert not holder['arco_validation']['applies']


def test_candidate_gate_cannot_be_used_as_production_approval():
    import importlib.util
    root=Path(__file__).resolve().parents[3]
    spec=importlib.util.spec_from_file_location('candidate_build_support',root/'packaging/windows/build_support.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    r={'purpose':'PHYSICAL_VALIDATION_CANDIDATE','production_ready':False,'operational_acceptance_passed':False,
       'validation_candidate_requested':True,'engine_fingerprint':'fixture','full_regression_passed':True,
       'open_operational_limitations':['Physical validation pending']}
    module.check_candidate_readiness(r,'fixture')
    with pytest.raises(ValueError):module.check_readiness(r,'fixture')
    for changes in [{'production_ready':True},{'full_regression_passed':False},{'open_operational_limitations':[]},
                    {'engine_fingerprint':'different'},{'operational_acceptance_passed':True}]:
        with pytest.raises(ValueError):module.check_candidate_readiness(dict(r,**changes),'fixture')


def test_runtime_diagnostic_failure_is_recorded_without_a_hanging_error_dialog(tmp_path,monkeypatch):
    import json
    from app import packaging_check as P
    def failed():raise ImportError('Synthetic missing runtime DLL')
    monkeypatch.setattr(P,'runtime_result',failed)
    destination=tmp_path/'result.json'
    assert P.check(destination)==1
    result=json.loads(destination.read_text())
    assert result['success']is False and result['production_ready']is False
    assert result['error_type']=='ImportError'
    before=destination.read_bytes()
    with pytest.raises(FileExistsError):P.check(destination)
    assert destination.read_bytes()==before
