"""Pruebas de la prueba operativa r77 con fixtures propios, sin datos reales."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
import unittest.mock
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lanzador as L  # noqa: E402
import prueba_r77 as P  # noqa: E402
import validar as V  # noqa: E402


def record(audio="llamada1.wav", **extra):
    base = {"archivo_original": audio, "gestor": "Gestor A",
            "estatus_grabacion": "CONVENIO", "nombre_final": "final1.wav",
            "id_llamada": "LL-1", "fecha": "2026-12-01", "campana": "X",
            "mora": "30", "pago_minimo": "100", "saldo_total": "5000",
            "numero_de_tarjeta": "1234", "datos_excel_original": {}}
    base.update(extra)
    return base


class FakeRelationService:
    REQUIRED_COLUMNS = ("archivo_original", "gestor", "estatus_grabacion",
                        "nombre_final")

    def __init__(self):
        self.records = []

    def load_excel(self, path):
        from openpyxl import load_workbook
        book = load_workbook(path, read_only=True, data_only=True)
        sheet = book["Relacion_Audios"]
        rows = list(sheet.iter_rows(values_only=True))
        headers = [str(h).strip().lower() for h in rows[0]]
        for row in rows[1:]:
            data = dict(zip(headers, row))
            self.records.append(type("R", (), {
                "to_dict": lambda self, d=data: d})())
        book.close()
        return {"total_registros": len(self.records), "errores": []}


def make_excel(path: Path, rows: list[dict]) -> Path:
    from openpyxl import Workbook
    book = Workbook()
    sheet = book.active
    sheet.title = "Relacion_Audios"
    headers = ["archivo_original", "gestor", "estatus_grabacion",
               "nombre_final", "id_llamada", "fecha", "campana", "mora",
               "pago_minimo", "saldo_total", "numero_de_tarjeta"]
    sheet.append(headers)
    for row in rows:
        sheet.append([row.get(h) for h in headers])
    book.save(path)
    return path


def make_whisper(base: Path, name: str) -> Path:
    folder = base / name
    folder.mkdir(parents=True)
    for filename in P.WHISPER_FILES:
        (folder / filename).write_bytes(b"x" * 16)
    return folder


def prediction(key, quality, intent="FIRME", role="TITULAR", firm=True):
    return {"key": key, "role": role, "intent": intent, "quality": quality,
            "firm": firm, "categories": dict.fromkeys(V.CATEGORIES),
            "privacy_states": {},
            "integration": {"events": 2, "memory_plans": 1}}


class ExcelOperativoTest(unittest.TestCase):
    def test_lector_operativo_y_columnas_reales(self):
        with tempfile.TemporaryDirectory() as tmp:
            excel = make_excel(Path(tmp) / "lote.xlsx", [record()])
            loaded = P.load_relation_records(
                excel, Path(tmp), service_factory=FakeRelationService)
            self.assertEqual(loaded["summary"]["total_registros"], 1)
            self.assertIn("archivo_original", loaded["required_columns"])
            context = P.operational_context(loaded["records"][0])
            self.assertEqual(context["mora"], "30")
            self.assertNotIn("gestor", context)  # etiqueta no entra al motor

    def test_cero_coincidencias_no_silencioso(self):
        match = P.match_operational(
            [Path("otro.wav")], [], [record()], ["clave-historica-1"])
        self.assertEqual(match["counts"]["audios_matched"], 0)
        self.assertEqual(match["counts"]["historical_keys_unmatched"], 1)
        self.assertFalse(match["historical_keys_assumed_equal_to_excel_ids"])
        with self.assertRaises(L.DataError) as caught:
            P.require_matches(match, Path("lote.xlsx"))
        self.assertIn("CERO coinciden", str(caught.exception))

    def test_mapeo_audio_checkpoint_y_ambiguedad(self):
        records = [record(),
                   record(audio="dup.wav", nombre_final="a.wav",
                          id_llamada="LL-3"),
                   record(audio="dup.wav", nombre_final="b.wav",
                          id_llamada="LL-2")]
        match = P.match_operational(
            [Path("LLAMADA1.WAV"), Path("dup.wav")],
            [{"id_llamada": "LL-1"}, {"archivo_original": "final1.wav"}],
            records, [])
        self.assertEqual(match["counts"]["audios_matched"], 1)
        self.assertEqual(match["counts"]["audios_ambiguous"], 1)
        self.assertEqual(match["counts"]["checkpoints_matched"], 2)


class WhisperYAudiosTest(unittest.TestCase):
    def test_localiza_small_medium_y_respeta_configuracion(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data" / "models"
            make_whisper(base, "small")
            make_whisper(base, "medium")
            models = P.find_whisper_models(Path(tmp), Path(tmp), bases=[base])
            self.assertEqual(sorted(models), ["medium", "small"])
            self.assertEqual(P.choose_whisper(models, None, "small")[0],
                             "small")
            self.assertEqual(P.choose_whisper(models, "medium", "small")[0],
                             "medium")
            self.assertIsNone(P.choose_whisper({}, "small", "small"))

    def test_ruta_operativa_windows_en_busqueda(self):
        bases = [str(b) for b in P.whisper_search_bases(
            Path("/tmp/privado"), Path("/tmp/repo"))]
        self.assertTrue(any("MRS_Desarrollo" in b and "data" in b
                            for b in bases))

    def test_selector_carpeta_zip_y_ruta_insegura(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "audios"
            folder.mkdir()
            (folder / "a.wav").write_bytes(b"wav")
            (folder / "nota.txt").write_text("x")
            self.assertEqual(
                [p.name for p in P.collect_audios(folder, root, 10)],
                ["a.wav"])
            archive = root / "lote.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("sub/b.mp3", b"mp3")
                zf.writestr("leeme.txt", b"x")
            self.assertEqual(
                [p.name for p in P.collect_audios(archive, root, 10)],
                ["b.mp3"])
            evil = root / "evil.zip"
            with zipfile.ZipFile(evil, "w") as zf:
                zf.writestr("../fuera.wav", b"wav")
            with self.assertRaises(L.DataError):
                P.collect_audios(evil, root, 10)


class ComparacionTripleTest(unittest.TestCase):
    def test_triple_separa_comprension_dictaminacion_calidad(self):
        references = [
            {"key": "k1", "role": "TITULAR", "intent": "FIRME",
             "categories": dict.fromkeys(V.CATEGORIES)},
            {"key": "k2", "role": "FAMILIAR", "intent": "RECHAZO",
             "categories": dict.fromkeys(V.CATEGORIES)}]
        predictions = {
            "r74": [prediction("k1", "REVISAR"),
                    prediction("k2", "REVISAR", "INCIERTO", "DESCONOCIDO",
                               False)],
            "r76": [prediction("k1", "REVISAR"),
                    prediction("k2", "REVISAR", "RECHAZO", "FAMILIAR",
                               False)],
            "r77": [prediction("k1", "APROBADO"),
                    prediction("k2", "REVISAR", "RECHAZO", "FAMILIAR",
                               False)]}
        result = P.compare_triple(references, predictions)
        self.assertEqual(result["calls_compared"], 2)
        self.assertEqual(result["revisar"],
                         {"r74": 2, "r76": 2, "r77": 1})
        self.assertEqual(result["decisions_changed_r76_to_r77"], 1)
        self.assertIn("comprension_conversacional",
                      result["separated"]["r77"])
        self.assertIn("dictaminacion", result["separated"]["r77"])
        self.assertFalse(result["improvement_demonstrated"])


class ExcelCiegoTest(unittest.TestCase):
    def test_excel_ciego_sin_fuga_de_prediccion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sample = [{"key": "clave-secreta-1", "stratum": "revisar"}]
            predictions = {system: {"clave-secreta-1": prediction(
                "clave-secreta-1", "APROBADO_SECRETO")}
                for system in ("r74", "r76", "r77")}
            result = P.write_blind_review(
                sample, {"clave-secreta-1": "Conversación de ejemplo"},
                predictions, root / "revision.xlsx", root / "clave.jsonl")
            self.assertTrue(result["blind"])
            with zipfile.ZipFile(root / "revision.xlsx") as archive:
                xml = b"".join(archive.read(name)
                               for name in archive.namelist()).decode(
                                   "utf-8", "ignore")
            self.assertNotIn("APROBADO_SECRETO", xml)
            self.assertNotIn("clave-secreta-1", xml)
            self.assertIn("REV-001", xml)
            key = json.loads((root / "clave.jsonl").read_text())
            self.assertEqual(key["key"], "clave-secreta-1")


class CmdTest(unittest.TestCase):
    def test_probar_cmd_selector_y_pausa(self):
        cmd = (Path(__file__).resolve().parents[2] / "PROBAR_R77.cmd")
        if not cmd.is_file():  # en repo: raíz junto a validacion/
            cmd = Path(__file__).resolve().parents[2] / "PROBAR_R77.cmd"
        text = cmd.read_text(encoding="utf-8")
        self.assertIn("prueba_r77.py", text)
        self.assertIn("pause", text)
        self.assertIn("informe_prueba_r77.json", text)


if __name__ == "__main__":
    unittest.main()


def make_book(path: Path, sheets: dict) -> Path:
    """sheets: nombre -> lista de filas (listas de valores)."""
    from openpyxl import Workbook
    book = Workbook()
    book.remove(book.active)
    for title, rows in sheets.items():
        sheet = book.create_sheet(title)
        for row in rows:
            sheet.append(row)
    book.save(path)
    return path


HEADERS = ["archivo_original", "gestor", "estatus_grabacion", "nombre_final"]
ROW = ["llamada1.wav", "Gestor A", "CONVENIO", "final1.wav"]


class HojasExcelTest(unittest.TestCase):
    def test_nombre_distinto_mismos_encabezados(self):
        with tempfile.TemporaryDirectory() as tmp:
            excel = make_book(Path(tmp) / "lote.xlsx",
                              {"Datos del lote": [HEADERS, ROW],
                               "Notas": [["texto libre"]]})
            loaded = P.load_relation_records(
                excel, Path(tmp), service_factory=FakeRelationService)
            self.assertEqual(loaded["selected_sheet"], "Datos del lote")
            self.assertEqual(loaded["summary"]["total_registros"], 1)
            self.assertEqual(loaded["records"][0]["archivo_original"],
                             "llamada1.wav")

    def test_acentos_mayusculas_espacios_y_titulo_previo(self):
        with tempfile.TemporaryDirectory() as tmp:
            headers = ["Archivo Original", "GESTOR", "Estatus de Grabación",
                       "Nombre-Final"]
            # estatus_de_grabacion no es la columna operativa; se usa la
            # forma con acentos/espacios de estatus_grabacion:
            headers[2] = "Estatus Grabación"
            excel = make_book(Path(tmp) / "lote.xlsm", {
                "Hoja1": [["Relación de audios del lote"], [],
                          headers, ROW]})
            loaded = P.load_relation_records(
                excel, Path(tmp), service_factory=FakeRelationService)
            self.assertEqual(loaded["header_row"], 3)
            self.assertEqual(loaded["summary"]["total_registros"], 1)
            self.assertIn(".xlsm", loaded["excel_formats_recognized"])

    def test_varias_compatibles_seleccion_manual_y_solicitada(self):
        with tempfile.TemporaryDirectory() as tmp:
            excel = make_book(Path(tmp) / "lote.xlsx", {
                "Primera": [HEADERS, ROW],
                "Segunda": [HEADERS,
                            ["otra.wav", "Gestor B", "BUZON", ""]],
                "Catalogos": [["estatus_autorizado"], ["CONVENIO"]]})
            loaded = P.load_relation_records(
                excel, Path(tmp), service_factory=FakeRelationService,
                interactive=True, input_fn=lambda prompt: "2",
                print_fn=lambda *a: None)
            self.assertEqual(loaded["selected_sheet"], "Segunda")
            self.assertEqual(loaded["sheet_selection_mode"], "manual")
            self.assertEqual(loaded["records"][0]["archivo_original"],
                             "otra.wav")
            by_name = P.load_relation_records(
                excel, Path(tmp), service_factory=FakeRelationService,
                sheet="Primera")
            self.assertEqual(by_name["selected_sheet"], "Primera")
            deterministic = P.load_relation_records(
                excel, Path(tmp), service_factory=FakeRelationService)
            self.assertEqual(deterministic["sheet_selection_mode"],
                             "determinista_mayor_puntaje")

    def test_incompatible_reporta_columnas_faltantes_por_hoja(self):
        with tempfile.TemporaryDirectory() as tmp:
            excel = make_book(Path(tmp) / "malo.xlsx", {
                "Resumen": [["archivo_original", "gestor"], ROW[:2]],
                "Otra": [["columna"], ["x"]]})
            with self.assertRaises(L.DataError) as caught:
                P.load_relation_records(
                    excel, Path(tmp), service_factory=FakeRelationService)
            message = str(caught.exception)
            self.assertIn("Resumen", message)
            self.assertIn("estatus_grabacion", message)
            self.assertIn("nombre_final", message)
            self.assertIn("archivo_original", message)  # faltante en Otra

    def test_reintento_segundo_excel_sin_reseleccionar_audios(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad = make_book(root / "malo.xlsx",
                            {"Hoja1": [["sin", "columnas"], ["a", "b"]]})
            zero = make_excel(root / "cero.xlsx",
                              [record(audio="distinto.wav")])
            good = make_book(root / "bueno.xlsx",
                             {"Lote 50": [HEADERS, ROW]})
            audios = [Path("llamada1.wav")]
            chosen = iter([zero, good])
            selector_calls = []

            def selector(kind, title):
                selector_calls.append((kind, title))
                return next(chosen)

            result = P.load_excel_with_retry(
                bad, audios, [], [], root, interactive=True,
                selector=selector, service_factory=FakeRelationService,
                print_fn=lambda *a: None)
            self.assertEqual(result["attempts"], 3)
            self.assertEqual(result["excel_path"], good)
            self.assertEqual(result["match"]["counts"]["audios_matched"], 1)
            self.assertEqual(audios, [Path("llamada1.wav")])
            self.assertTrue(all(kind == "excel"
                                for kind, _ in selector_calls))

    def test_cancelar_reintento_cierra_limpio(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = make_book(Path(tmp) / "malo.xlsx",
                            {"Hoja1": [["x"], ["y"]]})
            with self.assertRaises(L.MissingFileError) as caught:
                P.load_excel_with_retry(
                    bad, [Path("llamada1.wav")], [], [], Path(tmp),
                    interactive=True, selector=lambda k, t: None,
                    service_factory=FakeRelationService,
                    print_fn=lambda *a: None)
            self.assertIn("cancelada", str(caught.exception))


class DependenciasWhisperCheckpointsTest(unittest.TestCase):
    """faster_whisper faltante, precarga única, checkpoints y parciales."""

    def test_dependencia_faltante_antes_del_lote_con_instalacion(self):
        states = [
            {"ok": False,
             "missing": [{"module": "faster_whisper",
                          "package": "faster-whisper",
                          "error": "ModuleNotFoundError: No module named "
                                   "'faster_whisper'"}],
             "versions": {}, "pins": P.prueba_dependency_pins((3, 12))},
            {"ok": True, "missing": [], "versions": {"faster-whisper": "1.2.1"},
             "pins": P.prueba_dependency_pins((3, 12))},
        ]
        calls = []

        def runner(command, timeout=None):
            calls.append(command)
            return 0, "ok"

        with unittest.mock.patch.object(sys, "prefix", "/venv"), \
                unittest.mock.patch.object(sys, "base_prefix", "/usr"):
            report = P.ensure_prueba_dependencies(
                interactive=True, ask=lambda prompt: "S", runner=runner,
                checker=lambda: states.pop(0))
        self.assertTrue(report["installed_now"])
        self.assertEqual(
            [m["package"] for m in report["missing_before_install"]],
            ["faster-whisper"])
        # Primero resolución completa --dry-run, después instalación.
        self.assertIn("--dry-run", calls[0])
        self.assertNotIn("--dry-run", calls[1])
        self.assertIn("faster-whisper==1.2.1", calls[0])
        self.assertIn("ctranslate2==4.9.3", calls[0])
        self.assertIn("av==15.1.0", calls[0])
        self.assertIn("openpyxl==3.1.5", calls[0])

    def test_dependencia_rechazada_no_procesa_y_lista_faltantes(self):
        report = {"ok": False,
                  "missing": [{"module": "faster_whisper",
                               "package": "faster-whisper",
                               "error": "ModuleNotFoundError"}],
                  "versions": {}, "pins": []}
        with unittest.mock.patch.object(sys, "prefix", "/venv"), \
                unittest.mock.patch.object(sys, "base_prefix", "/usr"):
            with self.assertRaises(L.DependencyError) as caught:
                P.ensure_prueba_dependencies(
                    interactive=True, ask=lambda prompt: "N",
                    checker=lambda: report)
        self.assertIn("faster-whisper", str(caught.exception))
        self.assertIn("No se procesó ningún audio", str(caught.exception))

    def _whisper_dir(self, base: Path) -> Path:
        model = base / "small"
        model.mkdir(parents=True)
        for name in P.WHISPER_FILES:
            (model / name).write_bytes(b"x" * 16)
        return model

    def test_precarga_unica_y_reutilizacion_en_el_lote(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            model = self._whisper_dir(base)
            loads = []

            class FakeRecognizer:
                def __init__(self, path):
                    self._model = None
                    self.loads = 0
                    self.transcribed = []

                def transcribe(self, audio):
                    self.transcribed.append(Path(audio).name)
                    return {"text": "hola"}, {}

            preloaded = P.preload_whisper(
                ("small", model), recognizer_factory=FakeRecognizer,
                model_loader=lambda src: loads.append(src) or object())
            self.assertEqual(len(loads), 1)
            self.assertEqual(preloaded["loads"], 1)
            audios = []
            for index in range(3):
                audio = base / f"audio{index}.wav"
                audio.write_bytes(b"wav" + bytes([index]))
                audios.append(audio)
            identity = P.batch_identity(audios, None, ("small", model), {})
            batch = P.run_audio_batch(
                audios, preloaded["recognizer"],
                lambda audio, transcription: {"quality": "REVISAR"},
                base / "checkpoints", identity,
                base / "informe_parcial.json")
            self.assertEqual(batch["completed"], 3)
            self.assertEqual(len(loads), 1)  # nunca recargó por audio
            self.assertEqual(
                len(preloaded["recognizer"].transcribed), 3)

    def test_modelo_whisper_incompleto_error_claro_sin_descargar(self):
        with tempfile.TemporaryDirectory() as tmp:
            model = Path(tmp) / "small"
            model.mkdir()
            (model / "config.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(L.MissingFileError) as caught:
                P.preload_whisper(("small", model))
            self.assertIn("model.bin", str(caught.exception))
            self.assertIn("No se descarga", str(caught.exception))

    def _batch_fixture(self, base: Path, count=3):
        audios = []
        for index in range(count):
            audio = base / f"llamada{index}.wav"
            audio.write_bytes(b"wav-data-" + bytes([index]))
            audios.append(audio)
        model = self._whisper_dir(base)
        identity = P.batch_identity(audios, None, ("small", model), {})
        return audios, model, identity

    def test_checkpoint_reanuda_saltando_completados(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            audios, _model, identity = self._batch_fixture(base)

            class Recognizer:
                def __init__(self):
                    self.calls = []

                def transcribe(self, audio):
                    self.calls.append(Path(audio).name)
                    return {"text": "x"}, {}

            first = Recognizer()
            batch = P.run_audio_batch(
                audios, first, lambda a, t: {"quality": "APROBADO"},
                base / "ck", identity, base / "parcial.json")
            self.assertEqual(batch["completed"], 3)
            second = Recognizer()
            resumed = P.run_audio_batch(
                audios, second, lambda a, t: {"quality": "APROBADO"},
                base / "ck", identity, base / "parcial.json")
            self.assertEqual(second.calls, [])  # nada reprocesado
            self.assertEqual(resumed["recovered_from_checkpoint"], 3)
            self.assertEqual(resumed["completed"], 3)
            partial = json.loads(
                (base / "parcial.json").read_text(encoding="utf-8"))
            self.assertEqual(partial["completed"], 3)
            self.assertNotIn("llamada0", json.dumps(partial))

    def test_cambio_de_lote_no_mezcla_checkpoints(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            audios, model, identity = self._batch_fixture(base, count=2)

            class Recognizer:
                def transcribe(self, audio):
                    return {"text": "x"}, {}

            P.run_audio_batch(audios, Recognizer(), lambda a, t: {},
                              base / "ck", identity, base / "p.json")
            audios[0].write_bytes(b"otro-audio-distinto")
            changed = P.batch_identity(audios, None, ("small", model), {})
            self.assertNotEqual(changed["batch_id"], identity["batch_id"])
            batch = P.run_audio_batch(audios, Recognizer(), lambda a, t: {},
                                      base / "ck", changed, base / "p.json")
            self.assertEqual(batch["recovered_from_checkpoint"], 0)
            self.assertEqual(batch["completed"], 2)

    def test_error_por_audio_y_parcial_atomico_tras_cada_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            audios, _model, identity = self._batch_fixture(base)
            partial = base / "parcial.json"
            seen_partials = []

            class Recognizer:
                def transcribe(self, audio):
                    if Path(audio).name == "llamada1.wav":
                        raise RuntimeError("audio corrupto")
                    return {"text": "x"}, {}

            def process(audio, transcription):
                if partial.is_file():
                    seen_partials.append(json.loads(
                        partial.read_text(encoding="utf-8"))["completed"])
                return {"quality": "REVISAR"}

            batch = P.run_audio_batch(audios, Recognizer(), process,
                                      base / "ck", identity, partial)
            self.assertEqual(batch["completed"], 2)
            self.assertEqual(batch["errors"], 1)
            self.assertTrue(seen_partials)  # parcial existía durante el lote
            saved = json.loads(partial.read_text(encoding="utf-8"))
            self.assertEqual(saved["completed"], 2)
            self.assertEqual(saved["errors"], 1)
            self.assertFalse(partial.with_suffix(".json.tmp").exists())

    def test_interrupcion_deja_parcial_recuperable(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            audios, _model, identity = self._batch_fixture(base)

            class Recognizer:
                def transcribe(self, audio):
                    if Path(audio).name == "llamada1.wav":
                        raise KeyboardInterrupt
                    return {"text": "x"}, {}

            batch = P.run_audio_batch(audios, Recognizer(), lambda a, t: {},
                                      base / "ck", identity,
                                      base / "parcial.json")
            self.assertTrue(batch["interrupted"])
            self.assertEqual(batch["completed"], 1)
            saved = json.loads(
                (base / "parcial.json").read_text(encoding="utf-8"))
            self.assertTrue(saved["interrupted"])
            self.assertEqual(saved["completed"], 1)
            # Al reejecutar se recupera el completado y sigue con el resto.
            class Recognizer2:
                def __init__(self):
                    self.calls = []

                def transcribe(self, audio):
                    self.calls.append(Path(audio).name)
                    return {"text": "x"}, {}

            second = Recognizer2()
            resumed = P.run_audio_batch(audios, second, lambda a, t: {},
                                        base / "ck", identity,
                                        base / "parcial.json")
            self.assertEqual(resumed["recovered_from_checkpoint"], 1)
            self.assertEqual(resumed["completed"], 3)
            self.assertNotIn("llamada0.wav", second.calls)
