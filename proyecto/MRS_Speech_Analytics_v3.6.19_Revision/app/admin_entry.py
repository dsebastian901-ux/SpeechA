"""Run existing administrative tools in the bundled interpreter, behind local roles."""
import importlib
import os
from pathlib import Path
import sys


ADMIN_TOOLS = (
    'compare_recovery_checkpoints', 'confirm_privacy_disclosure',
    'confirm_recado_acceptance', 'confirm_recados_batch',
    'import_audio_block_evidence', 'import_checkpoint_reviews',
    'operational_acceptance', 'reanalyze_checkpoint', 'rebuild_checkpoint_base',
    'recover_checkpoint_amounts', 'review_audio_block', 'review_checkpoint_amounts',
)


def prepare_admin_console():
    if os.name != 'nt' or not getattr(sys, 'frozen', False):
        return
    import ctypes
    kernel = ctypes.windll.kernel32
    if not kernel.AttachConsole(-1):
        kernel.AllocConsole()
    if sys.stdout is None:
        sys.stdout = open('CONOUT$', 'w', encoding='utf-8', errors='backslashreplace')
    if sys.stderr is None:
        sys.stderr = open('CONOUT$', 'w', encoding='utf-8', errors='backslashreplace')
    if sys.stdin is None:
        sys.stdin = open('CONIN$', 'r', encoding='utf-8')


def dispatch(arguments=None):
    """Return None for ordinary GUI startup. No arbitrary Python/file execution."""
    args = list(sys.argv[1:] if arguments is None else arguments)
    if args and args[0] == '--mrs-runtime-check':
        if len(args) != 2:
            raise ValueError('Indique un archivo nuevo para el informe de runtime.')
        from app.packaging_check import check
        return check(args[1])
    if not args or args[0] != '--mrs-admin-tool':
        return None
    if len(args) < 2 or args[1] not in ADMIN_TOOLS:
        raise ValueError('Herramienta administrativa no autorizada.')
    prepare_admin_console()
    from app.services.access_service import require_admin_tool
    require_admin_tool()  # Also required before importing or parsing a tool.
    previous = sys.argv
    try:
        sys.argv = [args[1]] + args[2:]
        module = importlib.import_module('tools.' + args[1])
        return int(module.main() or 0)
    finally:
        sys.argv = previous


def tool_launchers(destination):
    """Portable/installed shortcuts use the same EXE, never Python from PATH."""
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    for name in ADMIN_TOOLS:
        content = ('@echo off\r\nsetlocal\r\n'
            'start "" /wait "%~dp0..\\MRS-Speech-Analytics.exe" '
            '--mrs-admin-tool ' + name + ' %*\r\n'
            'if errorlevel 1 echo La herramienta no se completo.\r\npause\r\n')
        (destination / (name + '.cmd')).write_bytes(content.encode('utf-8'))
