"""Comprobación local de arranque. No abre GUI, modelos ni cuentas.

Se ejecuta con cada Python candidato antes de importar la aplicación.
No instala paquetes ni descarga dependencias o pesos de Whisper.
"""
import importlib
import struct
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mrs_runtime import prepare_tk_environment, prepare_console


COMPONENTS = (
    ('tkinter', 'Tkinter incluido con Python'),
    ('customtkinter', 'customtkinter'),
    ('PIL.Image', 'Pillow'),
    ('openpyxl', 'openpyxl'),
    ('faster_whisper', 'faster-whisper'),
    ('av', 'av'),
    ('imageio_ffmpeg', 'imageio-ffmpeg'),
    ('docx', 'python-docx'),
    ('pptx', 'python-pptx'),
    ('cryptography.hazmat.primitives.asymmetric.ed25519', 'cryptography'),
)


# docx/pptx solo se importan al exportar Word/PowerPoint: si faltan, el
# programa arranca y los reportes Excel funcionan; ese formato queda no
# disponible. No declaran inoperante todo el programa.
OPTIONAL_COMPONENTS = (('docx', 'python-docx'), ('pptx', 'python-pptx'))
OPTIONAL_MODULES = frozenset(module for module, _ in OPTIONAL_COMPONENTS)


def _probe(importer):
    missing, optional_missing = [], []
    for module, package in COMPONENTS:
        try:
            loaded = importer(module)
            if module == 'tkinter' and loaded is not None and hasattr(loaded, 'Tcl'):
                loaded.Tcl()
        except Exception as error:
            # Una dependencia presente con DLL incompatible tampoco sirve
            # para arrancar; no ocultar esa diferencia como instalacion lista.
            target = optional_missing if module in OPTIONAL_MODULES else missing
            target.append((package, type(error).__name__, str(error)))
    return missing, optional_missing


def missing_components(importer=None):
    """Faltantes del núcleo que sí impiden arrancar (sin opcionales)."""
    importer = importlib.import_module if importer is None else importer
    return _probe(importer)[0]


def optional_missing_components(importer=None):
    """Faltantes opcionales de exportación Word/PowerPoint."""
    importer = importlib.import_module if importer is None else importer
    return _probe(importer)[1]


def main():
    prepare_tk_environment()
    prepare_console()
    print('Python comprobado: ' + sys.executable, flush=True)
    if sys.version_info < (3, 10) or struct.calcsize('P') != 8:
        print('Se necesita Python 3.10 o posterior de 64 bits.')
        return 1
    missing = missing_components()
    optional_missing = optional_missing_components()
    for package, kind, reason in missing:
        print('  No disponible: ' + package + ' (' + kind + ': ' + reason + ')')
    for package, kind, reason in optional_missing:
        formato = 'Word' if package == 'python-docx' else 'PowerPoint'
        print('  Opcional no disponible: ' + package + ' (' + kind + ': '
              + reason + '). El programa puede arrancar y generar '
              'reportes Excel; la exportación ' + formato + ' queda no '
              'disponible hasta instalarlo en el venv con autorización.')
    if missing:
        return 1
    print('Componentes locales verificados. No se descargaron modelos ni paquetes.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
