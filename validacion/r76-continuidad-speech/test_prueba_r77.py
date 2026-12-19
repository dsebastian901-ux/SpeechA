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


class RendimientoRecuperacionValidacionTest(unittest.TestCase):
    """A-E: rendimiento adaptativo, recuperación, validación y humano."""

    def _model(self, base: Path, name="small") -> Path:
        model = base / name
        model.mkdir(parents=True, exist_ok=True)
        for filename in P.WHISPER_FILES:
            (model / filename).write_bytes(b"x" * 32)
        return model

    def _audios(self, base: Path, count=4):
        audios = []
        for index in range(count):
            audio = base / f"llamada{index}.wav"
            audio.write_bytes(b"wav-" + bytes([index]))
            audios.append(audio)
        return audios

    def test_recursos_y_presupuestos_ultra7_32gb(self):
        resources = P.detect_resources(logical=16, physical=14, ram_gb=32)
        self.assertEqual(resources["logical_cores"], 16)
        candidates = P.performance_candidates(resources, "hibrida")
        self.assertTrue(candidates)
        for candidate in candidates:
            self.assertLessEqual(candidate["total_threads"], 14)
            self.assertLessEqual(candidate["estimated_ram_gb"], 24)
            self.assertNotEqual(
                (candidate["workers"], candidate["cpu_threads"]), (1, 4)
                if candidate["workers"] == 1 else None)
        conservative = P.conservative_config(resources, "small")
        self.assertEqual(conservative["workers"], 2)
        self.assertGreater(conservative["cpu_threads"], 4)
        with self.assertRaises(L.DataError):
            P.validate_config(resources, "medium", workers=4, cpu_threads=8)
        with self.assertRaises(L.DataError):
            P.validate_config(
                P.detect_resources(logical=4, physical=4, ram_gb=8),
                "medium", workers=4, cpu_threads=1)

    def test_precarga_recibe_hilos_adaptativos(self):
        with tempfile.TemporaryDirectory() as tmp:
            model = self._model(Path(tmp))
            seen = {}

            class Recognizer:
                def __init__(self, path, threads=None):
                    seen["threads"] = threads
                    self._model = None
                    self.loads = 0

            preloaded = P.preload_whisper(
                ("small", model), recognizer_factory=Recognizer,
                model_loader=lambda src, threads, workers:
                seen.update(loader_threads=threads, workers=workers)
                or object(),
                cpu_threads=7, num_workers=2)
            self.assertEqual(seen["threads"], 7)
            self.assertEqual(seen["loader_threads"], 7)
            self.assertEqual(preloaded["cpu_threads"], 7)

    def test_benchmark_mide_y_elige_por_pared_real(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            audios = self._audios(base, 4)
            resources = P.detect_resources(logical=16, physical=14,
                                           ram_gb=32)
            candidates = P.performance_candidates(resources, "small")[:2]
            loads = []

            class Recognizer:
                def transcribe(self, audio):
                    return {"text": "x", "duration_seconds": 60}, {}

            def make(config):
                loads.append(config["workers"])
                return Recognizer()

            result = P.benchmark_configurations(
                audios, candidates, make,
                durations={a.name: 60 for a in audios},
                ram_monitor=P.RamMonitor(sampler=lambda: 512.0))
            self.assertEqual(len(result["measurements"]), 2)
            self.assertIsNotNone(result["selected"])
            self.assertEqual(
                result["selected"]["selection"], "medicion_local_muestra_pipeline_completo")
            for measurement in result["measurements"]:
                self.assertIsNotNone(measurement["real_time_factor"])
                self.assertEqual(measurement["ram_peak_mib"], 512.0)

    def test_concurrencia_reutiliza_instancias_y_cache_asr_separada(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            audios = self._audios(base, 6)
            model = self._model(base)
            identity = P.batch_identity(audios, None, ("small", model), {})
            asr_id = P.asr_cache_identity(("small", model), {})
            calls = []
            lock = __import__("threading").Lock()

            class Recognizer:
                def __init__(self, tag):
                    self.tag = tag

                def transcribe(self, audio):
                    with lock:
                        calls.append((self.tag, Path(audio).name))
                    return {"text": "hola", "duration_seconds": 120,
                            "segments": [{"end": 120,
                                          "avg_logprob": -0.2}]}, {}

            recognizers = [Recognizer(1), Recognizer(2)]
            batch = P.run_audio_batch(
                audios, recognizers,
                lambda a, payload: {"r77": {"quality": "APROBADO",
                                            "intent": "COMPROMISO",
                                            "firm": True}},
                base / "ck", identity, base / "parcial.json", workers=2,
                transcription_cache=base / "cache", asr_identity=asr_id,
                ram_monitor=P.RamMonitor(sampler=lambda: 256.0))
            self.assertEqual(batch["completed"], 6)
            self.assertEqual(len(calls), 6)
            self.assertEqual({tag for tag, _ in calls}, {1, 2})
            report = P.performance_report(batch, batch["wall_time_s"], 1.0)
            self.assertEqual(report["audio_duration_total_s"], 720)
            self.assertIsNotNone(report["real_time_factor_asr"])
            self.assertIsNotNone(
                report["projected_hours_for_500_from_total_wall_time"])
            self.assertFalse(report["target_500_in_8h_verified"])
            # Reanálisis con otra identidad de lote: caché ASR evita
            # retranscribir aunque cambie la evaluación.
            identity2 = P.batch_identity(
                audios, None, ("small", model), {"evaluacion": "v2"})
            calls.clear()
            batch2 = P.run_audio_batch(
                audios, recognizers, lambda a, payload: {"r77": {}},
                base / "ck", identity2, base / "parcial2.json", workers=2,
                transcription_cache=base / "cache", asr_identity=asr_id)
            self.assertEqual(calls, [])
            self.assertEqual(batch2["completed"], 6)
            self.assertTrue(all(r["transcription_from_cache"]
                                for r in batch2["results"]))
            # Cambio de configuración ASR invalida la caché.
            asr_id2 = P.asr_cache_identity(("small", model),
                                           {"beam": 5})
            identity3 = P.batch_identity(
                audios, None, ("small", model), {"evaluacion": "v3"})
            P.run_audio_batch(
                audios, recognizers, lambda a, payload: {},
                base / "ck", identity3, base / "parcial3.json", workers=2,
                transcription_cache=base / "cache", asr_identity=asr_id2)
            self.assertEqual(len(calls), 6)

    def test_hibrida_segunda_escucha_focalizada_registrada(self):
        reasons = P.second_listen_reasons(
            {"segments": [{"avg_logprob": -1.4, "end": 5}]},
            {"r77": {"quality": "REVISAR", "intent": "COMPROMISO",
                     "firm": None}})
        self.assertTrue(any("baja_confianza" in r for r in reasons))
        self.assertTrue(any("impacto_normativo" in r for r in reasons))
        self.assertEqual(P.second_listen_reasons(
            {"segments": [{"avg_logprob": -0.1}]},
            {"r77": {"quality": "APROBADO", "firm": True}}), [])
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            audios = self._audios(base, 2)
            model = self._model(base)
            identity = P.batch_identity(audios, None, ("small", model), {})
            medium_calls = []

            class Small:
                def transcribe(self, audio):
                    return {"text": "dudoso", "duration_seconds": 60,
                            "segments": [{"end": 60,
                                          "avg_logprob": -1.2}]}, {}

            class Medium:
                def transcribe(self, audio):
                    medium_calls.append(Path(audio).name)
                    return {"text": "claro", "duration_seconds": 60,
                            "segments": [{"end": 60,
                                          "avg_logprob": -0.1}]}, {}

            batch = P.run_audio_batch(
                audios, Small(),
                lambda a, payload: {"r77": {
                    "quality": "APROBADO" if payload["text"] == "claro"
                    else "REVISAR", "firm": payload["text"] == "claro"}},
                base / "ck", identity, base / "p.json",
                second_listen=Medium())
            self.assertEqual(len(medium_calls), 2)
            self.assertTrue(all(r["second_listen"]["used"]
                                for r in batch["results"]))
            self.assertTrue(all(
                r["summary"]["r77"]["quality"] == "APROBADO"
                for r in batch["results"]))

    def test_historico_737_checkpoints_no_repite_y_no_mezcla(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            inputs = [{"key": f"k{i}", "text": f"texto {i}"}
                      for i in range(737)]
            prepared = {"inputs_sha256": "a" * 64,
                        "references_sha256": "b" * 64,
                        "origin": "RULE_ASSISTED_TEXT"}
            identity = P.historical_identity(
                prepared, {"engine_id": "e1", "trained_model_sha256": {}})
            calls = []

            def evaluate(row):
                calls.append(row["key"])
                return {"predictions": {"r74": {"key": row["key"]},
                                        "r77": {"key": row["key"]}},
                        "diagnostic": {"key": row["key"]}}

            first = P.run_historical_comparison(
                inputs, evaluate, base / "ck", identity,
                base / "parcial.json")
            self.assertEqual(first["completed"], 737)
            self.assertEqual(len(calls), 737)
            calls.clear()
            second = P.run_historical_comparison(
                inputs, evaluate, base / "ck", identity,
                base / "parcial.json")
            self.assertEqual(calls, [])
            self.assertEqual(second["recovered_from_checkpoint"], 737)
            changed = P.historical_identity(
                prepared, {"engine_id": "e2", "trained_model_sha256": {}})
            self.assertNotEqual(changed["identity_id"],
                                identity["identity_id"])
            third = P.run_historical_comparison(
                inputs[:3], evaluate, base / "ck", changed)
            self.assertEqual(third["recovered_from_checkpoint"], 0)
            self.assertEqual(len(calls), 3)

    def test_identidad_hashes_completos_modelo_y_motor(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            audios = self._audios(base, 1)
            model = self._model(base)
            first = P.batch_identity(audios, None, ("small", model), {},
                                     engine={"engine_id": "a"})
            (model / "model.bin").write_bytes(b"y" * 32)
            second = P.batch_identity(audios, None, ("small", model), {},
                                      engine={"engine_id": "a"})
            self.assertNotEqual(first["batch_id"], second["batch_id"])
            self.assertEqual(
                len(first["whisper"]["files"]["model.bin"]["sha256"]), 64)

    def test_resumen_operativo_separa_excel_y_no_inventa_falsos(self):
        results = [
            {"status": "completed", "audio_name": "a.wav",
             "summary": {"r77": {"quality": "APROBADO", "intent": "COMPROMISO",
                                 "firm": True}}},
            {"status": "completed", "audio_name": "b.wav",
             "summary": {"r77": {"quality": "REVISAR", "intent": "RECHAZO",
                                 "firm": False}}},
            {"status": "completed", "audio_name": "c.wav",
             "summary": {"r77": {"quality": "FALLA_GRAVE",
                                 "intent": "RECADO", "firm": False}}},
        ]
        summary = P.summarize_audio_results(results, {"a.wav"})
        self.assertEqual(summary["excel_relacionados"]["audios"], 1)
        self.assertEqual(summary["sin_relacion_excel"]["audios"], 2)
        self.assertEqual(
            summary["sin_relacion_excel"]["negativas_detectadas"], 1)
        self.assertEqual(summary["sin_relacion_excel"]["fallas_graves"], 1)
        self.assertIsNone(summary["excel_relacionados"]["falsos_aprobados"])

    def test_revision_humana_no_sobrescribe_adjudicaciones(self):
        import warnings
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            destination = base / "revision_humana_ciega.xlsx"
            key = base / "clave.jsonl"
            sample = [{"key": "k1", "stratum": "s"},
                      {"key": "k2", "stratum": "s"}]
            texts = {"k1": "uno", "k2": "dos"}
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                first = P.write_blind_review(sample, texts, {},
                                             destination, key)
            self.assertEqual(first["rows"], 2)
            from openpyxl import load_workbook
            book = load_workbook(destination)
            sheet = book["Revision_humana"]
            headers = [c.value for c in sheet[1]]
            sheet.cell(row=2, column=headers.index("convenio_confirmado") + 1,
                       value="SI")
            sheet.cell(row=2, column=headers.index("observaciones") + 1,
                       value="adjudicado por Daniela")
            book.save(destination)
            book.close()
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                second = P.write_blind_review(
                    sample + [{"key": "k3", "stratum": "s"}],
                    {**texts, "k3": "tres"}, {}, destination, key)
            self.assertTrue(second["existing_file_preserved"])
            self.assertEqual(second["adjudicated_rows_preserved"], 1)
            book = load_workbook(destination, data_only=True)
            sheet = book["Revision_humana"]
            rows = list(sheet.iter_rows(values_only=True))
            headers = list(rows[0])
            self.assertEqual(
                rows[1][headers.index("convenio_confirmado")], "SI")
            self.assertEqual(
                rows[1][headers.index("observaciones")],
                "adjudicado por Daniela")
            self.assertEqual(len(rows), 4)  # encabezado + 3, sin perder
            book.close()


class ComparabilidadEIntegracionTest(unittest.TestCase):
    """A-G: benchmark comparable, fragmentos, RAM/CPU, integración."""

    def _audios(self, base, count):
        audios = []
        for index in range(count):
            audio = base / f"llamada{index}.wav"
            audio.write_bytes(b"wav-" + bytes([index]))
            audios.append(audio)
        return audios

    def test_benchmark_pipeline_completo_no_solo_asr(self):
        # Reproduce 44.23 vs 7.67: ASR rápido, normativa lenta. El
        # benchmark debe medir el pipeline y declarar su alcance.
        import time as _time
        with tempfile.TemporaryDirectory() as tmp:
            audios = self._audios(Path(tmp), 3)
            resources = P.detect_resources(logical=16, physical=14,
                                           ram_gb=32)
            candidates = P.performance_candidates(resources, "small")[:1]

            class Recognizer:
                def transcribe(self, audio):
                    _time.sleep(0.01)
                    return {"text": "x", "duration_seconds": 60,
                            "segments": [{"start": 0, "end": 60,
                                          "text": "x",
                                          "avg_logprob": -0.1}]}, {}

            def process(audio, payload):
                _time.sleep(0.05)
                return {"r77": {"quality": "APROBADO", "firm": True}}

            result = P.benchmark_configurations(
                audios, candidates, lambda config: Recognizer(),
                process=process)
            measurement = result["measurements"][0]
            self.assertGreater(
                measurement["stage_work_s"]["semantic_normative_s"], 0.1)
            self.assertLess(measurement["throughput_audios_per_hour"],
                            measurement[
                                "throughput_asr_only_not_comparable"])
            self.assertIn("evaluación normativa r74/r77",
                          measurement["scope"]["includes"])
            self.assertIn("44.23", result["comparability_note"])

    def test_comparar_estrategias_mismos_tres_audios(self):
        with tempfile.TemporaryDirectory() as tmp:
            audios = self._audios(Path(tmp), 3)
            seen = []

            class Recognizer:
                def __init__(self, tag):
                    self.tag = tag

                def transcribe(self, audio):
                    seen.append((self.tag, Path(audio).name))
                    weak = self.tag == "small"
                    return {"text": "t", "duration_seconds": 60,
                            "segments": [{"start": 0, "end": 60,
                                          "text": "t",
                                          "avg_logprob":
                                              -1.2 if weak else -0.1}]}, {}

                def transcribe_fragment(self, audio, start, end):
                    seen.append(("fragmento", Path(audio).name))
                    return {"text": "claro", "segments": [
                        {"start": start, "end": end, "text": "claro",
                         "avg_logprob": -0.1}]}, {}

            def make_for(strategy):
                if strategy == "hibrida":
                    return [Recognizer("small")], Recognizer("medium")
                return [Recognizer(strategy)], None

            result = P.compare_strategies_same_sample(
                audios, make_for,
                process=lambda a, payload: {"r77": {
                    "quality": "REVISAR" if payload["segments"][0][
                        "avg_logprob"] < -0.8 else "APROBADO",
                    "intent": "COMPROMISO", "firm": True}},
                workers=1, cpu_threads=7)
            self.assertTrue(result["same_audios_same_conditions"])
            self.assertEqual(result["sample_audios"], 3)
            for strategy in ("small", "medium", "hibrida"):
                self.assertEqual(
                    result["strategies"][strategy]["audios"], 3)
            self.assertEqual(
                result["strategies"]["hibrida"][
                    "second_listen_activations"], 3)

    def test_segunda_escucha_por_fragmentos_no_completa(self):
        payload = {"text": "uno dos tres", "duration_seconds": 300,
                   "segments": [
                       {"start": 0, "end": 100, "text": "uno",
                        "avg_logprob": -0.1},
                       {"start": 100, "end": 120, "text": "dos",
                        "avg_logprob": -1.5},
                       {"start": 120, "end": 300, "text": "tres",
                        "avg_logprob": -0.1}]}
        plan = P.second_listen_windows(payload, 300)
        self.assertEqual(plan["mode"], "fragmentos")
        self.assertEqual(plan["windows"], [[95.0, 125.0]])
        calls = []

        class Medium:
            def transcribe(self, audio):
                calls.append("completa")
                return {"text": "todo"}, {}

            def transcribe_fragment(self, audio, start, end):
                calls.append((start, end))
                return {"text": "DOS", "segments": [
                    {"start": start, "end": end, "text": "DOS",
                     "avg_logprob": -0.1}]}, {}

        merged, record = P.transcribe_second_listen(
            Medium(), Path("a.wav"), payload, 300)
        self.assertEqual(calls, [(95.0, 125.0)])
        self.assertEqual(record["mode"], "fragmentos")
        self.assertEqual(record["listened_s"], 30.0)
        self.assertIn("DOS", merged["text"])
        self.assertIn("uno", merged["text"])
        # Sin timestamps: completa registrada, no silenciosa.
        plan2 = P.second_listen_windows(
            {"segments": [{"text": "x", "avg_logprob": -2.0}]}, 60)
        self.assertEqual(plan2["mode"], "completa")

    def test_monitor_ram_cpu_real_con_sampler(self):
        values = iter([
            {"rss_mib": 100.0, "system_ram_used_mib": 8000.0,
             "system_ram_total_mib": 32000.0, "cpu_system_pct": 40.0,
             "cpu_process_pct_one_core": 320.0},
            {"rss_mib": 300.0, "system_ram_used_mib": 9000.0,
             "system_ram_total_mib": 32000.0, "cpu_system_pct": 80.0,
             "cpu_process_pct_one_core": 640.0}])
        monitor = P.ResourceMonitor(sampler=lambda: next(values))
        monitor.sample()
        monitor.sample()
        summary = monitor.summary()
        self.assertTrue(summary["ram_measured"])
        self.assertEqual(summary["ram_process_peak_mib"], 300.0)
        self.assertEqual(summary["ram_system_used_peak_mib"], 9000.0)
        self.assertTrue(summary["cpu_measured"])
        self.assertEqual(summary["cpu_system_mean_pct"], 60.0)
        self.assertIsNotNone(summary["cpu_process_mean_pct_of_machine"])

    def test_desglose_etapas_reconcilia_con_pared(self):
        results = [
            {"status": "completed", "asr_s": 10, "semantic_s": 30,
             "total_s": 40, "duration_s": 120,
             "second_listen": {"used": True, "mode": "fragmentos",
                               "listened_s": 20},
             "timings_s": {"small_asr_s": 8,
                           "medium_second_listen_s": 2,
                           "semantic_normative_first_s": 15,
                           "semantic_normative_second_s": 15,
                           "semantic_r74_s": 10, "semantic_r77_s": 20,
                           "checkpoint_io_s": 1, "queue_wait_s": 5}},
            {"status": "completed", "asr_s": 10, "semantic_s": 30,
             "total_s": 40, "duration_s": 120,
             "second_listen": {"used": False},
             "timings_s": {"small_asr_s": 10,
                           "medium_second_listen_s": 0,
                           "semantic_normative_first_s": 30,
                           "semantic_normative_second_s": 0,
                           "semantic_r74_s": 10, "semantic_r77_s": 20,
                           "checkpoint_io_s": 1, "queue_wait_s": 0}},
        ]
        breakdown = P.stage_breakdown(results, wall_s=50, workers=2,
                                      load_s=5,
                                      extra_stages_s={
                                          "historical_737_wall_s": 100})
        self.assertEqual(breakdown["small_asr_s"], 18)
        self.assertEqual(breakdown["medium_second_listen_s"], 2)
        self.assertEqual(breakdown["semantic_normative_s"], 60)
        self.assertEqual(breakdown["work_sum_s"], 82)
        self.assertEqual(breakdown["concurrency_factor_work_over_wall"],
                         1.64)
        self.assertEqual(breakdown["historical_737_wall_s"], 100)
        self.assertEqual(breakdown["second_listen_fragment_mode"], 1)

    def test_integracion_aprendida_cambia_calidad_y_conserva_seguridad(self):
        import importlib.util
        helper_path = (Path(__file__).resolve().parent.parent
                       / "r75-inteligencia-conversacional-20261213"
                       / "especializado" / "incremental"
                       / "integracion_calidad.py")
        spec = importlib.util.spec_from_file_location(
            "integracion_calidad", helper_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        meta = {
            "shared_classification": {"clasificacion": "REVISAR",
                                      "score": 90},
            "status_validation": {"detected_status": "",
                                  "excel_status": None, "matches": None,
                                  "valid": False,
                                  "reasons": ["sin estatus"]},
            "negotiation_validation": {"valid": False,
                                       "review_required": True,
                                       "reasons": ["sin cierre"]},
            "privacy_validation": {"review_required": True,
                                   "reason": "posible divulgación"},
            "penalties": [{"id": "PEN_SIN_INTENTO_NEGOCIACION"},
                          {"id": "PEN003", "invalidates": True}],
            "quality_contact_type": "CONTACTO NO DETERMINADO",
        }
        resolution = {"evidence": [1, 2], "conflict": False,
                      "reason": "ACEPTACION_CON_TERMINOS",
                      "firm_blockers": []}
        plan = {"amounts": [{"quote": "1000"}],
                "dates": [{"quote": "viernes"}]}
        combined, trace = module.learned_metadata(
            meta, resolution, plan, "CONVENIO", "TITULAR", "FIRME",
            context_present=False)
        # r78: naked indices are not source-bound evidence. The old test
        # explicitly expected unconditional valid=True; this was the unsafe
        # r77 integration contract, not a normative operating expectation.
        self.assertFalse(trace["propagated"])
        self.assertEqual(combined, meta)
        self.assertTrue(combined["privacy_validation"]["review_required"])
        self.assertEqual([p["id"] for p in combined["penalties"]],
                         ["PEN_SIN_INTENTO_NEGOCIACION", "PEN003"])
        # Duración desconocida histórica no invalida; real sí pasa.
        self.assertIsNone(module.gate_duration(0))
        self.assertIsNone(module.gate_duration(None))
        self.assertEqual(module.gate_duration(120), 120.0)
        # Sin evidencia no se propaga nada.
        combined2, trace2 = module.learned_metadata(
            meta, {"evidence": [], "conflict": False}, plan, "CONVENIO",
            "TITULAR", "FIRME")
        self.assertFalse(trace2["propagated"])
        self.assertFalse(combined2["negotiation_validation"]["valid"])
        # Discrepancia real con Excel permanece.
        meta_excel = {**meta, "status_validation": {
            "excel_status": "NEGATIVA DE PAGO", "matches": None,
            "valid": False}}
        combined3, _ = module.learned_metadata(
            meta_excel, resolution, plan, "CONVENIO", "TITULAR", "FIRME",
            context_present=True)
        self.assertIsNone(combined3["status_validation"]["matches"])


class VerifiedCheckpointBridgeTest(unittest.TestCase):
    def test_explicit_checkpoint_id_bridges_different_excel_name(self):
        row = record(audio='nombre_excel.wav',id_llamada='LL-unique')
        result = P.match_operational([Path('audio_real.wav')],
            [{'file_name':'audio_real.wav','id_llamada':'LL-unique'}],[row],['LL-unique'])
        self.assertEqual(result['counts']['audios_matched'],1)
        self.assertEqual(result['matched'][0]['via'],'checkpoint_verified_id')
        self.assertEqual(result['counts']['historical_keys_matched_by_name'],0)

    def test_conflicting_checkpoint_bridges_are_not_selected(self):
        rows=[record(audio='excel1.wav',id_llamada='LL-1'),
              record(audio='excel2.wav',id_llamada='LL-2')]
        result=P.match_operational([Path('audio_real.wav')],
            [{'file_name':'audio_real.wav','id_llamada':r['id_llamada']} for r in rows],rows)
        self.assertEqual(result['counts']['audios_matched'],0)
        self.assertEqual(result['counts']['audios_ambiguous'],1)


class HistoricalKeyProvenanceTest(unittest.TestCase):
    def test_key_equal_to_filename_still_does_not_link_historical_text(self):
        result=P.match_operational([],[],[record(audio='historical-key.wav')],['historical-key'])
        self.assertEqual(result['counts']['historical_keys_matched_by_name'],0)
        self.assertEqual(result['counts']['historical_keys_unmatched'],1)


class ProductGateCacheIdentityTest(unittest.TestCase):
    def test_product_adapter_change_invalidates_verdict_but_not_asr(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);product=P.operative_project(root)
            file=product/'app/services/learned_quality.py'
            file.parent.mkdir(parents=True);file.write_text('# first adapter')
            before=P.engine_identity(root/'private',root)
            asr=P.asr_cache_identity(None,{})
            file.write_text('# changed adapter')
            after=P.engine_identity(root/'private',root)
            self.assertNotEqual(before['engine_id'],after['engine_id'])
            self.assertEqual(asr,P.asr_cache_identity(None,{}))
            self.assertIn('app/services/learned_quality.py',after['engine_code_sha256'])
