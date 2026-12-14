"""Run existing administrative tools in the bundled interpreter, behind local roles."""
import importlib
import os
from pathlib import Path
import sys


ADMIN_TOOLS = (
    'review_semantic_facts',
    'compare_recovery_checkpoints', 'confirm_privacy_disclosure',
    'confirm_recado_acceptance', 'confirm_recados_batch',
    'import_audio_block_evidence', 'import_checkpoint_reviews',
    'operational_acceptance', 'reanalyze_checkpoint', 'rebuild_checkpoint_base',
    'recover_checkpoint_amounts', 'review_audio_block', 'review_checkpoint_amounts',
)

TOOL_LAUNCHERS = {
    'VALIDAR_HECHOS_EXPERIMENTAL': ('review_semantic_facts',),
    'ACTUALIZAR_MORAS_Y_REANALIZAR': ('reanalyze_checkpoint', '--fill-mora-from-excel'),
    'CONFIRMAR_ACEPTACION_RECADO': ('confirm_recado_acceptance',),
    'CONFIRMAR_ADVERTENCIA_DOMICILIO': ('confirm_privacy_disclosure', '--home-warning'),
    'CONFIRMAR_DIVULGACION_A_TERCERO': ('confirm_privacy_disclosure',),
    'CONFIRMAR_RECADOS_LOTE': ('confirm_recados_batch',),
    'CONFIRMAR_RECADO_Y_CONTACTO': ('confirm_recado_acceptance', '--delivered-recado'),
    'INCORPORAR_LECTURAS_BLOQUE': ('import_audio_block_evidence',),
    'INCORPORAR_Y_CONFIRMAR_PARENTESCO': ('import_audio_block_evidence', '--confirm-family'),
    'REANALIZAR_CON_TARJETA_EXCEL': ('reanalyze_checkpoint', '--use-excel-card'),
    'REVISAR_BLOQUE_AUDIOS': ('review_audio_block',),
    'REANALIZAR_CHECKPOINT': ('reanalyze_checkpoint',),
    'RECUPERAR_IMPORTES': ('recover_checkpoint_amounts',),
    'INCORPORAR_VALIDACIONES': ('import_checkpoint_reviews',),
    'RECONSTRUIR_BASE_R25': ('rebuild_checkpoint_base', '--use-excel-card', '--expected-calls', '95', '--expected-readings', '10'),
    'VALIDAR_IMPORTES': ('review_checkpoint_amounts',),
    'REANALIZAR_Y_CORREGIR_ETIQUETAS': ('reanalyze_checkpoint', '--copy-corrected-labels'),
    'COMPARAR_CHECKPOINTS': ('compare_recovery_checkpoints',),
    'ACEPTACION_OPERATIVA': ('operational_acceptance',),
}


def prepare_admin_console():
    if os.name != 'nt' or not getattr(sys, 'frozen', False):
        return
    import ctypes
    kernel = ctypes.windll.kernel32
    if not kernel.AttachConsole(-1):
        kernel.AllocConsole()
    kernel.SetConsoleOutputCP(65001)
    kernel.SetConsoleCP(65001)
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
    for name, arguments in TOOL_LAUNCHERS.items():
        if arguments[0] not in ADMIN_TOOLS:
            raise ValueError('Herramienta no autorizada en el acceso administrativo.')
        content = ('@echo off\r\nsetlocal\r\n'
            'cd /d "%~dp0.."\r\n'
            'start "" /wait "%~dp0..\\MRS-Speech-Analytics.exe" '
            '--mrs-admin-tool ' + ' '.join(arguments) + ' %*\r\n'
            'if errorlevel 1 echo La herramienta no se completo.\r\npause\r\n')
        (destination / (name + '.cmd')).write_bytes(content.encode('utf-8'))
