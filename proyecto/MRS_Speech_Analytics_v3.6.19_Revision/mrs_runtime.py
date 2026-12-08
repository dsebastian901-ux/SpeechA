"""Local startup preparation; no application, GUI or model imports."""
import os
from pathlib import Path
import sys


def prepare_tk_environment(environ=None, base_prefix=None):
    env = os.environ if environ is None else environ
    base = Path(sys.base_prefix if base_prefix is None else base_prefix)
    for key, filename, stem in [('TCL_LIBRARY', 'init.tcl', 'tcl'), ('TK_LIBRARY', 'tk.tcl', 'tk')]:
        supplied = env.get(key)
        if supplied and (Path(supplied) / filename).is_file():
            continue
        if supplied:
            env.pop(key, None)
        # Use this interpreter's installed libraries, never a temporary venv
        # or another machine's absolute path.
        try:
            import _tkinter
            version = _tkinter.TCL_VERSION if key == 'TCL_LIBRARY' else _tkinter.TK_VERSION
        except ImportError:
            continue
        candidates = [base / 'tcl' / (stem + version)]
        match = next((p for p in candidates if (p / filename).is_file()), None)
        if match is not None:
            env[key] = str(match)


def prepare_console():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(errors='backslashreplace')


def install_tk_compatibility():
    """Normalize Tk 9's empty menu index for older tkinter wrappers.

    Tk 9 returns an empty string where Tk 8 returned 'none'. Python 3.10's
    Menu.index otherwise attempts getint('') and crashes all ComboBoxes.
    This application-local adapter keeps the documented index-or-None API.
    """
    import tkinter
    if float(tkinter.TkVersion) < 9 or getattr(tkinter.Menu.index, '_mrs_normalized_index', False):
        return
    def menu_index(self, index):
        value = self.tk.call(self._w, 'index', index)
        return None if value in ('', 'none', None) else self.tk.getint(value)
    menu_index._mrs_normalized_index = True
    tkinter.Menu.index = menu_index
