import importlib.util, json, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    "validar_r78", ROOT / "validacion/r78-validacion-portable/validar_r78.py")
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)


class Args:
    audios = []; excel = None; modalidad = "ABC"; modelos = None
    limite = 23; salida = ""; autoprueba = True; reiniciar = False


def test_autoprueba_evidencia_y_checkpoint(tmp_path):
    a = Args(); a.salida = str(tmp_path)
    ev = mod.run(a)
    assert ev["audios_registrados"] == 3 and ev["modalidades"] == ["A", "B", "C"]
    assert ev["objetivo_audios_hora"] == 62.5 and ev["objetivo_alcanzado"] is None
    assert ev["estado_funcionamiento"] in ("COMPLETO", "DEGRADADO")
    assert "rendimiento" in ev and "preflight" in ev
    pf = mod.preflight(None)
    assert pf["estado"] in ("COMPLETO", "DEGRADADO") and pf["sin_internet"] is True
    assert (tmp_path / "EVIDENCIA_VALIDACION_R78.json").exists()
    ev2 = mod.run(a)  # reanuda, no duplica
    assert ev2["reanudados_desde_checkpoint"] == 3 and ev2["audios_registrados"] == 3


def test_zip_seguro_y_limite_23(tmp_path):
    z = tmp_path / "lote.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("a.wav", b"x"); zf.writestr("../fuera.wav", b"x")
    try:
        mod.collect_audios([str(z)], tmp_path)
        raise AssertionError("debió rechazar zip-slip")
    except ValueError:
        pass
    assert mod.PILOT_LIMIT == 23
