"""Anti-sustitución silenciosa de la cabeza ONNX (hallazgo Windows).

El localizador seleccionaba incremental/semillas (etapa intermedia
sintética) en vez de incremental/real01 (entrenada con llamadas reales),
aunque ambos manifiestos coincidían. real01 es la única autorizada.
"""
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PKG = ROOT / "validacion/r78-validacion-portable"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, PKG / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


loc = _load("localizar_modelos_r78")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _etapa(base: Path, nombre: str, head: bytes, *, previous=None,
           synthetic=10, total=10, added=10, corrected=0, learning=False,
           schema=None):
    folder = base / "models" / "incremental" / nombre
    folder.mkdir(parents=True)
    (folder / "hechos.int8.onnx").write_bytes(head)
    (folder / "estado.npz").write_bytes(b"estado-" + nombre.encode())
    (folder / "registro.json").write_text("{}", encoding="utf-8")
    rec = {"schema": "mrs-r75-reconstructed-backbone-1",
           "original_weights_reproduced": False,
           "privacy_sha256": _sha(b"privacidad")}
    (folder / "reconstruction.json").write_text(json.dumps(rec),
                                                encoding="utf-8")
    (folder / "privacy").mkdir()
    (folder / "privacy" / "hechos.int8.onnx").write_bytes(b"privacidad")
    meta = {"contract": _sha(b"contrato"), "encoder": _sha(b"encoder"),
            "schema": schema or loc.SCHEMA_ETIQUETAS,
            "previous": previous, "added": added, "corrected": corrected,
            "skipped": 0, "total": total, "synthetic": synthetic,
            "estado.npz": _sha(b"estado-" + nombre.encode()),
            "registro.json": _sha(b"{}"),
            "hechos.int8.onnx": _sha(head),
            "reconstruction_sha256": _sha(
                (folder / "reconstruction.json").read_bytes())}
    (folder / "version.json").write_text(json.dumps(meta), encoding="utf-8")
    if learning:
        (folder / "learning.json").write_text(json.dumps({
            "conversations": 1541, "added": added, "changed": corrected,
            "skipped": 0, "methods": {"RULE_ASSISTED_TEXT": added},
            "annotations_sha256": _sha(b"anotaciones"),
            "human_confirmations_added": 0,
            "original_weights_reproduced": False, "selected": False}),
            encoding="utf-8")
    return folder


def _privado(tmp_path, *, con_real=True, con_semillas=True):
    base = tmp_path / "mrs-r76-privado"
    semillas = real = None
    if con_semillas:
        semillas = _etapa(base, "semillas", b"SEMILLAS" * 20)
    if con_real:
        prev = _sha((semillas / "version.json").read_bytes()) \
            if semillas else _sha(b"version-semillas")
        real = _etapa(base, "real01", b"REAL01" * 20, previous=prev,
                      synthetic=10, total=3475, added=3465, learning=True)
    return base, semillas, real


def test_ambos_presentes_elige_real01_no_semillas(tmp_path):
    _base, semillas, real = _privado(tmp_path)
    informe = loc.locate([str(tmp_path)], amplio=False)
    cabeza = informe["cabeza_onnx_hechos"]
    assert cabeza["verificado"]["ruta"] == str(real / "hechos.int8.onnx")
    assert cabeza["verificado"]["etapa_detectada"] == "real01_autorizada"
    assert cabeza["identidad_autorizada"]["sha256_hechos"] == _sha(b"REAL01" * 20)
    rechazadas = cabeza["rechazadas"]
    assert len(rechazadas) == 1
    assert rechazadas[0]["etapa_detectada"] == "semillas"
    assert "no sustituye a real01" in rechazadas[0]["motivo"]
    assert cabeza["solo_semillas"] is False
    # La copia de privacidad dentro de real01 no es candidata principal.
    assert all("privacy" not in c["ruta"] for c in cabeza["candidatos"])


def test_solo_semillas_bloquea_sin_completo(tmp_path):
    _privado(tmp_path, con_real=False)
    informe = loc.locate([str(tmp_path)], amplio=False)
    cabeza = informe["cabeza_onnx_hechos"]
    assert cabeza["verificado"] is None
    assert cabeza["solo_semillas"] is True
    destino = tmp_path / "modelos_reparados_r78"
    loc.repair(informe, destino)
    assert not (destino / "incremental" / "real01"
                / "hechos.int8.onnx").exists()


def test_manifiesto_cruzado_y_etiquetas_bloquean(tmp_path):
    base, semillas, real = _privado(tmp_path)
    # Manifiesto de semillas copiado sobre real01 (cruce clásico).
    (real / "version.json").write_bytes(
        (semillas / "version.json").read_bytes())
    cand = loc.clasificar_cabeza(real / "hechos.int8.onnx")
    assert cand["autorizada"] is False
    assert cand["etapa_detectada"] == "real01_incompatible"
    assert any("no coincide" in b for b in cand["bloqueos_identidad"])
    # Etiquetas distintas del contrato también bloquean.
    base2 = tmp_path / "otro"
    real2 = _etapa(base2, "real01", b"OTRA" * 20, previous=_sha(b"prev"),
                   synthetic=10, total=100, added=90, learning=True,
                   schema=_sha(b"etiquetas-distintas"))
    cand2 = loc.clasificar_cabeza(real2 / "hechos.int8.onnx")
    assert cand2["autorizada"] is False
    assert any("etiquetas" in b for b in cand2["bloqueos_identidad"])
    # Sin learning.json no acredita etapa real.
    base3 = tmp_path / "tercero"
    real3 = _etapa(base3, "real01", b"SINLEARNING" * 10,
                   previous=_sha(b"prev"), synthetic=10, total=100,
                   added=90, learning=False)
    cand3 = loc.clasificar_cabeza(real3 / "hechos.int8.onnx")
    assert cand3["autorizada"] is False
    assert any("learning" in b for b in cand3["bloqueos_identidad"])


def test_schema_etiquetas_coincide_con_contrato_real():
    contract = (ROOT / "proyecto/MRS_Speech_Analytics_v3.6.19_Revision"
                / "app/conversation_core/sequential/contract.py")
    import ast
    ns = {}
    arbol = ast.parse(contract.read_text(encoding="utf-8"))
    for nodo in arbol.body:
        if isinstance(nodo, ast.Assign) and getattr(
                nodo.targets[0], "id", None) == "FIELDS":
            exec(compile(ast.Module(body=[nodo], type_ignores=[]),
                         "contract", "exec"), ns)
    digest = hashlib.sha256(json.dumps(
        ns["FIELDS"], ensure_ascii=False, sort_keys=True,
        separators=(",", ":")).encode()).hexdigest()
    assert loc.SCHEMA_ETIQUETAS == digest
    assert loc.ETIQUETAS_CABEZA == ns["FIELDS"]


def test_reparacion_aparta_copia_semillas_contaminada(tmp_path):
    _base, _semillas, real = _privado(tmp_path)
    informe = loc.locate([str(tmp_path)], amplio=False)
    destino = tmp_path / "modelos_reparados_r78"
    contaminado = destino / "incremental" / "real01"
    contaminado.mkdir(parents=True)
    (contaminado / "hechos.int8.onnx").write_bytes(b"SEMILLAS" * 20)
    (contaminado / "version.json").write_text("{}", encoding="utf-8")
    rep = loc.repair(informe, destino)
    final = contaminado / "hechos.int8.onnx"
    assert final.read_bytes() == b"REAL01" * 20
    apartados = list(contaminado.glob("hechos.int8.onnx.contaminado-*"))
    assert len(apartados) == 1
    assert apartados[0].read_bytes() == b"SEMILLAS" * 20  # preservado
    assert rep["identidad_cabeza"]["sha256_hechos"] == _sha(b"REAL01" * 20)
    # Paquete completo copiado y segunda pasada sin sobrescribir.
    for nombre in ("version.json", "learning.json", "reconstruction.json",
                   "estado.npz", "registro.json"):
        assert (contaminado / nombre).is_file()
    assert (contaminado / "privacy" / "hechos.int8.onnx").is_file()
    # La copia reparada también acredita identidad real01.
    assert loc.clasificar_cabeza(final)["autorizada"] is True
    rep2 = loc.repair(informe, destino)
    assert all(list(a.values())[0]["accion"] == "ya_existia_no_sobrescrito"
               for a in rep2["acciones"])
    # Originales intactos.
    assert (real / "hechos.int8.onnx").read_bytes() == b"REAL01" * 20


def test_inferencia_bloquea_semillas_en_carpeta_real01(tmp_path):
    base, semillas, _real = _privado(tmp_path)
    falsa = tmp_path / "modelos_reparados_r78" / "incremental" / "real01"
    falsa.mkdir(parents=True)
    for nombre in ("hechos.int8.onnx", "version.json", "estado.npz",
                   "registro.json", "reconstruction.json"):
        (falsa / nombre).write_bytes((semillas / nombre).read_bytes())
    resultado = loc.inference_probe(tmp_path / "mini", falsa)
    assert resultado["ejecutada"] is False
    assert resultado["ok"] is False
    assert "no autorizada" in resultado["error"]


def test_piloto_registra_identidad_y_aparta_checkpoint_contaminado(
        tmp_path, monkeypatch):
    validar = _load("validar_r78")
    identidad = {"etapa": "real01_autorizada",
                 "sha256_hechos": _sha(b"REAL01" * 20)}
    pf = {"estado": "COMPLETO", "inferencia": {"ok": True},
          "cabeza_onnx_hechos": {"identidad": identidad}}
    monkeypatch.setattr(validar, "preflight", lambda modelos: pf)
    salida = tmp_path / "resultados con espacios"
    salida.mkdir()
    (salida / "checkpoint_validacion.json").write_text(json.dumps({
        "identidad_modelo_cabeza": {"etapa": "semillas",
                                    "sha256_hechos": _sha(b"SEMILLAS" * 20)},
        "procesados": {"viejo.wav": {"estado": "registrado"}}}),
        encoding="utf-8")
    audio = tmp_path / "audio (1).wav"
    audio.write_bytes(b"RIFF")
    args = type("A", (), {"excel": None, "salida": str(salida),
                          "reiniciar": False, "autoprueba": False,
                          "audios": [str(audio)], "limite": 23,
                          "modalidad": "B", "modelos": None,
                          "permitir_degradado": False})()
    evidencia = validar.run(args)
    assert evidencia["identidad_modelo_cabeza"] == identidad
    assert evidencia["checkpoint_previo_apartado"] is not None
    assert evidencia["audios_registrados"] == 1  # no mezcló el contaminado
    ckpt = json.loads((salida / "checkpoint_validacion.json")
                      .read_text(encoding="utf-8"))
    assert ckpt["identidad_modelo_cabeza"] == identidad
    apartados = list(salida.glob("checkpoint_validacion.contaminado-*.json"))
    assert len(apartados) == 1
