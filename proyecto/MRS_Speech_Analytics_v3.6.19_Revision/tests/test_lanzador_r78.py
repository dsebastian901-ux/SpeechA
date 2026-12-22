"""Regresión del lanzador r78 (hallazgos Windows sobre 7661dba).

Intento 1 (rutas con comillas): ``No se esperaba Noviembre.xlsx""==""``.
Intento 2 (sin comillas): ``validar_r78.py: error: unrecognized
arguments: Noviembre.xlsx`` al partirse una ruta con espacios.
Ambos nacían de capturar con ``set /p`` y concatenar variables CMD.
Ahora captura/normaliza/valida Python y los argumentos viajan como lista
estructurada sin shell. Recorrido completo selección -> procesamiento con
audios sintéticos locales, sin datos sensibles.
"""
import importlib.util, json, subprocess, sys, wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PORTABLE = ROOT / "validacion/r78-validacion-portable"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, PORTABLE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod; spec.loader.exec_module(mod)
    return mod


lanzar = _load("lanzar_r78")
validar = _load("validar_r78")


def _wav(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
        w.writeframes(b"\x00\x00" * 800)


def _escenario(tmp_path):
    carpeta = tmp_path / "audios piloto (23) áéí" / "sub carpeta extensa"
    _wav(carpeta / "llamada uno.wav"); _wav(carpeta / "llamada (dos).wav")
    excel = tmp_path / "Relación Noviembre.xlsx"
    excel.write_bytes(b"PK\x03\x04sintetico")
    return carpeta, excel


def test_cmd_sin_captura_ni_concatenacion():
    cmd = (PORTABLE / "INICIAR_VALIDACION_R78.cmd").read_text(encoding="utf-8")
    assert "set /p" not in cmd and "%AUDIOS%" not in cmd
    assert "%EXCEL%" not in cmd and "lanzar_r78.py" in cmd
    assert "ERRORLEVEL" in cmd and "pause" in cmd


def test_rutas_con_comillas_espacios_acentos_y_parentesis(tmp_path):
    carpeta, excel = _escenario(tmp_path)
    for fuente_txt, excel_txt in (
            (f'"{carpeta}"', f'"{excel}"'),          # intento 1: con comillas
            (str(carpeta), str(excel)),               # intento 2: sin comillas
            (f"  ''{carpeta}''  ", f" '{excel}' ")):
        sel = lanzar.validar_seleccion(lanzar.Seleccion(
            fuente=fuente_txt, excel=excel_txt, modalidad="ABC",
            resultados=str(tmp_path / "resultados (piloto) á")))
        args = lanzar.construir_argumentos(sel)
        # Cada ruta es UN argumento: Noviembre.xlsx no se separa jamás.
        assert str(excel) in args and "Noviembre.xlsx" not in args
        assert args[args.index("--excel") + 1] == str(excel)
        assert args[args.index("--audios") + 1] == str(carpeta)


def test_validaciones_existencias_formatos_y_excel_vacio(tmp_path):
    carpeta, excel = _escenario(tmp_path)
    sel = lanzar.validar_seleccion(lanzar.Seleccion(
        fuente=str(carpeta), excel="", modalidad="B",
        resultados=str(tmp_path / "salida")))
    assert sel.excel_path is None
    assert "--excel" not in lanzar.construir_argumentos(sel)
    for sel_mala, fragmento in (
            (lanzar.Seleccion(fuente=str(tmp_path / "no existe")),
             "no existe"),
            (lanzar.Seleccion(fuente=str(excel)), "no admitido"),
            (lanzar.Seleccion(fuente=str(carpeta),
                              excel=str(tmp_path / "falta.xlsx")),
             "no existe"),
            (lanzar.Seleccion(fuente=str(carpeta), modalidad="A"),
             "modalidad A"),
            (lanzar.Seleccion(fuente=str(carpeta), modalidad="Z"),
             "Modalidad no válida")):
        try:
            lanzar.validar_seleccion(sel_mala)
            raise AssertionError("debió rechazar")
        except ValueError as exc:
            assert fragmento in str(exc)


def test_consola_reintenta_tras_error_y_normaliza(tmp_path):
    carpeta, excel = _escenario(tmp_path)
    respuestas = iter([str(tmp_path / "no existe"), "", "B", "salida",
                       "s", f'"{carpeta}"', f'"{excel}"', "ABC",
                       str(tmp_path / "resultados")])
    sel = lanzar.seleccionar_consola(entrada=lambda _p: next(respuestas),
                                     salida=lambda *_a: None)
    assert sel.fuente_path == carpeta and sel.excel_path == excel


def test_recorrido_completo_seleccion_a_procesamiento(tmp_path, capsys):
    carpeta, excel = _escenario(tmp_path)
    salida = tmp_path / "resultados (piloto) á"
    sel = lanzar.validar_seleccion(lanzar.Seleccion(
        fuente=f'"{carpeta}"', excel=f'"{excel}"', modalidad="ABC",
        resultados=str(salida)))
    # Preflight ya acreditado COMPLETO en Windows; aquí se ejerce el
    # procesamiento real de validar_r78.py como subproceso estructurado.
    # --permitir-degradado solo para esta prueba local sin modelos: el
    # lanzador de producción nunca lo pasa.
    codigo = lanzar.ejecutar(sel, extra=["--permitir-degradado"],
                             preflight=False)
    out = capsys.readouterr().out
    assert codigo == 0 and "Procesamiento exitoso" in out
    assert "[PROGRESO] 2/2 audios (100%)" in out
    assert "motores:" in out and "checkpoints guardados: 2" in out
    evidencia = json.loads(
        (salida / "EVIDENCIA_VALIDACION_R78.json").read_text("utf-8"))
    assert evidencia["audios_registrados"] == 2
    ckpt = json.loads((salida / "checkpoint_validacion.json").read_text())
    assert len(ckpt["procesados"]) == 2
    assert (salida / "DIAGNOSTICO_LANZADOR_R78.json").exists()


def test_error_no_anuncia_evidencia_y_deja_diagnostico(tmp_path, capsys):
    carpeta, _excel = _escenario(tmp_path)
    salida = tmp_path / "resultados"
    sel = lanzar.validar_seleccion(lanzar.Seleccion(
        fuente=str(carpeta), modalidad="B", resultados=str(salida)))
    # validar_r78.py falla de verdad: Excel inexistente pasado por extra.
    codigo = lanzar.ejecutar(
        sel, extra=["--excel", str(tmp_path / "Noviembre.xlsx")],
        preflight=False)
    out = capsys.readouterr().out
    assert codigo == 2 and "Procesamiento exitoso" not in out
    assert "No se generó evidencia válida" in out
    diag = json.loads((salida / "DIAGNOSTICO_LANZADOR_R78.json")
                      .read_text("utf-8"))
    assert diag["fases"]["procesamiento"]["codigo_salida"] == 2
    assert diag["error"]


def test_preflight_fallido_no_procesa(tmp_path, capsys):
    carpeta, _excel = _escenario(tmp_path)
    sel = lanzar.validar_seleccion(lanzar.Seleccion(
        fuente=str(carpeta), modalidad="B",
        resultados=str(tmp_path / "resultados")))
    llamadas = []
    codigo = lanzar.ejecutar(sel, runner=lambda args: llamadas.append(args)
                             or 3)
    out = capsys.readouterr().out
    assert codigo == 3 and len(llamadas) == 1  # solo preflight
    assert "Preflight no exitoso" in out and "exitoso. Evidencia" not in out


def test_validar_directo_rutas_con_espacios_sin_argumentos_sueltos(tmp_path):
    carpeta, excel = _escenario(tmp_path)
    salida = tmp_path / "salida directa"
    proc = subprocess.run(
        [sys.executable, str(PORTABLE / "validar_r78.py"),
         "--audios", str(carpeta), "--excel", str(excel),
         "--modalidad", "ABC", "--salida", str(salida),
         "--permitir-degradado"],
        capture_output=True, text=True, shell=False)
    assert proc.returncode == 0, proc.stderr
    assert "unrecognized arguments" not in proc.stderr
    assert "[PROGRESO]" in proc.stdout
    assert (salida / "EVIDENCIA_VALIDACION_R78.json").exists()
