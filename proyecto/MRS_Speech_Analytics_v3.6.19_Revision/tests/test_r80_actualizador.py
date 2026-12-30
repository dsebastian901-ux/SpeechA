"""Actualizador r80: autolocalización tras el primer fallo real en
Windows (paquete en Descargas, destino no detectado, py -3 del sistema).
"""
import argparse
import importlib.util
import os
import sys
from pathlib import Path

import pytest

MODULE_PATH = (Path(__file__).resolve().parents[3]
               / "validacion/r80-segundo-motor-reportes/actualizar_r80.py")
spec = importlib.util.spec_from_file_location("actualizar_r80", MODULE_PATH)
updater = importlib.util.module_from_spec(spec)
spec.loader.exec_module(updater)


def make_install(base: Path) -> Path:
    (base / "app").mkdir(parents=True)
    (base / "main.py").write_text("# programa\n", encoding="utf-8")
    return base


def make_venv(base: Path) -> Path:
    relative = (Path("Scripts") / "python.exe" if os.name == "nt"
                else Path("bin") / "python")
    interpreter = base / relative
    interpreter.parent.mkdir(parents=True)
    interpreter.write_text("", encoding="utf-8")
    (base / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    return interpreter


def args(destino=None, verificar=False):
    return argparse.Namespace(destino=destino, verificar_solo=verificar)


DLL_ERROR = ("DLL load failed while importing _ext: Una directiva de "
             "Control de aplicaciones bloqueó este archivo.")


def fake_probe_runner(ok_interpreters=(), dll_interpreters=()):
    """Subproceso de importación simulado por ruta de intérprete."""
    import json as _json
    ok = {str(Path(p).absolute()) for p in ok_interpreters}
    dll = {str(Path(p).absolute()) for p in dll_interpreters}

    class Done:
        returncode = 0
        stderr = ""

        def __init__(self, stdout):
            self.stdout = stdout

    def runner(command, capture_output=True, text=True, timeout=None):
        interpreter = command[0]
        result = {}
        for module in updater.CORE_IMPORTS:
            if interpreter in ok:
                result[module] = {"ok": True, "version": "1.0"}
            elif interpreter in dll:
                result[module] = {"ok": False,
                                  "error_type": "ImportError",
                                  "error": DLL_ERROR}
            else:
                result[module] = {
                    "ok": False, "error_type": "ModuleNotFoundError",
                    "error": f"No module named '{module}'"}
        return Done(_json.dumps(result))

    return runner


def test_autodetect_unique_known_install(tmp_path):
    install = make_install(tmp_path / "MRS_Desarrollo/SpeechA/proyecto/Rev")
    package = tmp_path / "Descargas/paquete"
    package.mkdir(parents=True)
    found = updater.find_installations(
        package_root=package, known=install,
        search_roots=(tmp_path / "MRS_Desarrollo",))
    assert found == [install.resolve()]


def test_autodetect_excludes_package_backups_and_venv(tmp_path):
    package = tmp_path / "paquete"
    make_install(package / "programa")  # el paquete nunca se actualiza
    root = tmp_path / "MRS_Desarrollo"
    make_install(root / "respaldos_r80/copia")
    make_install(root / "venv/copia")
    real = make_install(root / "SpeechA/proyecto/Rev")
    found = updater.find_installations(
        package_root=package, known=tmp_path / "no-existe",
        search_roots=(root,))
    assert found == [real.resolve()]


def test_autodetect_multiple_and_none(tmp_path):
    root = tmp_path / "MRS_Desarrollo"
    one = make_install(root / "a/Rev")
    two = make_install(root / "b/Rev")
    found = updater.find_installations(
        package_root=tmp_path / "paquete", known=tmp_path / "no",
        search_roots=(root,))
    assert found == [one.resolve(), two.resolve()]
    assert updater.find_installations(
        package_root=tmp_path / "paquete", known=tmp_path / "no",
        search_roots=(tmp_path / "vacio",)) == []


def test_single_candidate_confirmation_accept_and_reject(tmp_path, capsys):
    install = make_install(tmp_path / "Rev")
    chosen = updater.resolve_destination(
        args(), input_fn=lambda prompt: "sí",
        finder=lambda: [install.resolve()])
    assert chosen == install.resolve()
    assert "Instalación detectada" in capsys.readouterr().out
    rejected = updater.resolve_destination(
        args(), input_fn=lambda prompt: "no",
        finder=lambda: [install.resolve()])
    assert rejected is None
    assert "No se escribió nada" in capsys.readouterr().out
    # Verificar solo no pide confirmación: no escribe.
    verified = updater.resolve_destination(
        args(verificar=True),
        input_fn=lambda prompt: (_ for _ in ()).throw(AssertionError),
        finder=lambda: [install.resolve()])
    assert verified == install.resolve()


def test_multiple_candidates_console_selector_and_manual(tmp_path):
    one = make_install(tmp_path / "a")
    two = make_install(tmp_path / "b")
    chosen = updater.resolve_destination(
        args(), input_fn=lambda prompt: "2",
        finder=lambda: [one.resolve(), two.resolve()], use_gui=False)
    assert chosen == two.resolve()
    manual = make_install(tmp_path / "manual")
    chosen = updater.resolve_destination(
        args(), input_fn=lambda prompt: "0",
        finder=lambda: [one.resolve(), two.resolve()],
        chooser=lambda: manual, use_gui=False)
    assert chosen == manual.resolve()


def test_no_candidate_falls_back_to_manual_chooser(tmp_path):
    manual = make_install(tmp_path / "manual")
    chosen = updater.resolve_destination(
        args(), finder=lambda: [], chooser=lambda: manual)
    assert chosen == manual.resolve()


def test_venv_next_to_destination_and_parent(tmp_path):
    install = make_install(tmp_path / "proyecto/Rev")
    interpreter = make_venv(install / "venv")
    found, checked = updater.find_venv_interpreter(install)
    assert found == interpreter.absolute()
    assert len(checked) == 6
    interpreter.unlink()
    (install / "venv/pyvenv.cfg").unlink()
    parent_venv = make_venv(tmp_path / "proyecto/.venv")
    found, _ = updater.find_venv_interpreter(install)
    assert found == parent_venv.absolute()


def test_venv_interpreter_symlink_keeps_venv_identity(tmp_path):
    install = make_install(tmp_path / "Rev")
    relative = (Path("Scripts") / "python.exe" if os.name == "nt"
                else Path("bin") / "python")
    interpreter = install / "venv" / relative
    interpreter.parent.mkdir(parents=True)
    try:
        interpreter.symlink_to(sys.executable)
    except OSError:
        pytest.skip("sin enlaces simbólicos en este sistema")
    (install / "venv/pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    found, _ = updater.find_venv_interpreter(install)
    assert found == interpreter.absolute()


def test_reexec_uses_venv_and_propagates_exit_code(tmp_path, monkeypatch):
    install = make_install(tmp_path / "Rev con espacios")
    interpreter = make_venv(install / "venv")
    calls = {}

    class Done:
        returncode = 4

    def runner(command, env):
        calls["command"] = command
        calls["env"] = env
        return Done()

    monkeypatch.delenv(updater.ENV_REEXEC, raising=False)
    code = updater.maybe_reexec_with_venv(
        install, ["--verificar-solo"], runner=runner,
        probe_runner=fake_probe_runner(ok_interpreters=[interpreter]))
    assert code == 4
    assert calls["command"][0] == str(interpreter.absolute())
    assert calls["command"][2:] == ["--verificar-solo"]
    assert calls["env"][updater.ENV_CONFIRMED] == str(install)
    assert calls["env"][updater.ENV_REEXEC] == "1"
    assert calls["env"][updater.ENV_VENV_VALIDATED] == str(
        interpreter.absolute())


def test_package_in_downloads_without_venv_blocks_without_writing(
        tmp_path, capsys, monkeypatch):
    # Sin venv candidato y el intérprete actual tampoco carga el núcleo:
    # bloquea sin escribir, con el resultado exacto, sin instalar nada.
    install = make_install(tmp_path / "Rev")
    monkeypatch.delenv(updater.ENV_REEXEC, raising=False)
    with pytest.raises(ValueError, match="Ningún entorno virtual probado"):
        updater.maybe_reexec_with_venv(
            install, [], probe_runner=fake_probe_runner())
    out = capsys.readouterr().out
    assert "Intérprete actual probado" in out
    assert "NO CARGA" in out
    assert not (install / "respaldos_r80").exists()


def test_invalid_destination_blocks_without_writing(tmp_path):
    invalid = tmp_path / "Descargas/paquete"
    invalid.mkdir(parents=True)
    with pytest.raises(ValueError, match="faltan app/ o main.py"):
        updater.preflight(invalid)
    assert list(invalid.iterdir()) == []


def test_package_folder_itself_never_destination(tmp_path, monkeypatch):
    package = tmp_path / "paquete"
    make_install(package / "programa")
    monkeypatch.setattr(updater, "ROOT", package)
    with pytest.raises(ValueError, match="carpeta del paquete"):
        updater.preflight(package / "programa")


def _hide_modules(monkeypatch, missing):
    real_find_spec = updater.importlib.util.find_spec
    monkeypatch.setattr(
        updater.importlib.util, "find_spec",
        lambda name, *a, **k: None if name in missing
        else real_find_spec(name, *a, **k))


@pytest.mark.parametrize("module,formato,package", [
    ("pptx", "PowerPoint", "python-pptx"),
    ("docx", "Word", "python-docx"),
])
def test_missing_optional_export_dep_degrades_not_blocks(
        tmp_path, monkeypatch, module, formato, package):
    # Caso real Danny 2026-12-29: venv sin pptx bloqueaba todo.
    install = make_install(tmp_path / "Rev")
    _hide_modules(monkeypatch, {module})
    report = updater.preflight(  # no bloquea
        install, probe_runner=fake_probe_runner(
            ok_interpreters=[sys.executable]))
    assert report["core_imports_probe"]["ok"] is True
    assert report["required_imports_missing"] == []
    assert report["optional_export_imports_missing"] == [
        {"module": module, "format": formato, "package": package}]
    warnings = updater.optional_export_warnings(report)
    assert len(warnings) == 1
    assert formato in warnings[0] and package in warnings[0]
    assert "pip install" in warnings[0]
    assert "no se instaló" in warnings[0]


def test_missing_openpyxl_still_blocks_without_writing(tmp_path, monkeypatch):
    install = make_install(tmp_path / "Rev")
    _hide_modules(monkeypatch, {"openpyxl"})
    with pytest.raises(ValueError, match="openpyxl"):
        updater.preflight(install)
    assert not (install / "respaldos_r80").exists()


def test_reexec_message_not_duplicated_in_child(tmp_path, monkeypatch, capsys):
    install = make_install(tmp_path / "Rev")
    make_venv(install / "venv")
    monkeypatch.setenv(updater.ENV_REEXEC, "1")
    assert updater.maybe_reexec_with_venv(install, []) is None
    assert capsys.readouterr().out == ""
    monkeypatch.delenv(updater.ENV_REEXEC)
    interpreter = install / "venv" / (
        Path("Scripts") / "python.exe" if os.name == "nt"
        else Path("bin") / "python")
    class Done:
        returncode = 4
    assert updater.maybe_reexec_with_venv(
        install, [], runner=lambda command, env: Done(),
        probe_runner=fake_probe_runner(
            ok_interpreters=[interpreter])) == 4
    out = capsys.readouterr().out
    assert out.count("Entorno virtual validado por importación real") == 1
    assert out.count("Intérprete que se usará") == 1


def test_dll_blocked_venv_skipped_for_validated_r76(tmp_path, capsys):
    # Fallo real Danny 2026-12-29: el .venv existía pero Control de
    # aplicaciones bloqueó la DLL de ctranslate2; el entorno validado
    # r76 junto a la instalación sí carga y debe elegirse ese.
    install = make_install(tmp_path / "SpeechA/proyecto/Rev con espacios")
    blocked = make_venv(tmp_path / "SpeechA/.venv")
    good = make_venv(tmp_path / "SpeechA/r76-py312")
    selection = updater.select_validated_venv(
        install, runner=fake_probe_runner(
            ok_interpreters=[good], dll_interpreters=[blocked]))
    assert selection["interpreter"] == good.absolute()
    assert selection["venv_root"] == (tmp_path / "SpeechA/r76-py312").absolute()
    out = capsys.readouterr().out
    assert "NO CARGA" in out and "Control de aplicaciones" in out
    assert "CARGA" in out
    # La prueba del bloqueado clasifica la causa de política.
    blocked_probe = selection["probes"][0]
    assert blocked_probe["classification"] == \
        "DLL_BLOQUEADA_CONTROL_APLICACIONES"


def test_no_venv_loads_blocks_with_exact_message(tmp_path):
    install = make_install(tmp_path / "SpeechA/proyecto/Rev")
    blocked = make_venv(tmp_path / "SpeechA/.venv")
    selection = updater.select_validated_venv(
        install, runner=fake_probe_runner(dll_interpreters=[blocked]),
        print_fn=lambda *a: None)
    assert selection["interpreter"] is None
    message = updater.format_venv_block_message(selection)
    assert "No se escribió nada" in message
    assert ".venv" in message and "Control de aplicaciones" in message
    assert "ctranslate2._ext" in message
    assert "No desactive el Control de aplicaciones" in message
    assert "administrador" in message
    assert "no instale paquetes sueltos" in message.lower()


def test_discover_venv_roots_bounded_and_known_names(tmp_path):
    install = make_install(tmp_path / "SpeechA/proyecto/Rev")
    make_venv(tmp_path / "SpeechA/.venv")
    make_venv(tmp_path / "SpeechA/r76-py312")
    make_venv(tmp_path / "SpeechA/entornos/venv-pruebas")
    make_venv(tmp_path / "SpeechA/a/b/c/venv-profundo")  # fuera de cota
    (tmp_path / "SpeechA/r76-sin-pyvenv").mkdir(parents=True)
    roots = updater.discover_venv_roots(
        install, package_root=tmp_path / "paquete")
    names = [root.name for root in roots]
    assert names[0] == ".venv"  # histórico primero
    assert "r76-py312" in names
    assert "venv-pruebas" in names
    assert "venv-profundo" not in names
    assert "r76-sin-pyvenv" not in names


def test_probe_interpreter_real_subprocess(tmp_path):
    # Importación real en subproceso con el intérprete en uso: un módulo
    # estándar carga y uno inexistente se reporta sin fingir éxito.
    probe = updater.probe_interpreter(
        Path(sys.executable), modules=("json", "modulo_que_no_existe_mrs"))
    assert probe["ok"] is False
    assert probe["modules"]["json"]["ok"] is True
    assert probe["classification"] == "MODULO_AUSENTE"
    ok_probe = updater.probe_interpreter(
        Path(sys.executable), modules=("json",))
    assert ok_probe["ok"] is True
