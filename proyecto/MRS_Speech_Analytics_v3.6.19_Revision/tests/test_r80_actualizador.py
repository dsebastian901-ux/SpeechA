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
        install, ["--verificar-solo"], runner=runner)
    assert code == 4
    assert calls["command"][0] == str(interpreter.absolute())
    assert calls["command"][2:] == ["--verificar-solo"]
    assert calls["env"][updater.ENV_CONFIRMED] == str(install)
    assert calls["env"][updater.ENV_REEXEC] == "1"


def test_package_in_downloads_without_venv_reports_checked_paths(
        tmp_path, capsys):
    install = make_install(tmp_path / "Rev")
    assert updater.maybe_reexec_with_venv(install, []) is None
    out = capsys.readouterr().out
    assert "No se encontró el entorno virtual" in out
    assert "venv" in out and sys.executable in out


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
    report = updater.preflight(install)  # no bloquea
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
    class Done:
        returncode = 4
    assert updater.maybe_reexec_with_venv(
        install, [], runner=lambda command, env: Done()) == 4
    out = capsys.readouterr().out
    assert out.count("Entorno virtual detectado") == 1
    assert out.count("Intérprete que se usará") == 1
