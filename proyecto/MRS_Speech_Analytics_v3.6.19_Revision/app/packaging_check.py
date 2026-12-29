"""Read-only installed-runtime verification; never authenticates an operator."""
import gc
import importlib
import json
from pathlib import Path
import socket
import sys


def check(destination):
    target = Path(destination)
    if target.exists():
        raise FileExistsError('El informe ya existe; no se sobrescribe.')
    try:
        result = runtime_result()
        result['success'] = True
    except Exception as error:
        result = {'success': False, 'production_ready': False,
                  'error_type': type(error).__name__, 'error': str(error)[:1600]}
    with target.open('x', encoding='utf-8') as output:
        json.dump(result, output, ensure_ascii=False, indent=2)
    return 0 if result['success'] else 1


def runtime_result():
    from tools.check_startup_environment import (
        missing_components, optional_missing_components)
    missing = missing_components()
    if missing:
        raise RuntimeError('Componentes del runtime incompletos: ' + str(missing))
    optional_missing = optional_missing_components()
    from app.admin_entry import ADMIN_TOOLS
    for name in ADMIN_TOOLS:
        assert callable(importlib.import_module('tools.' + name).main)
    from app.services.whisper_service import WhisperService
    from app.services.offline_model_service import local_model_source
    from app.services.local_model_catalog import inspect_model
    result = {'frozen': bool(getattr(sys, 'frozen', False)), 'python': sys.version.split()[0],
              'admin_tools_imported': list(ADMIN_TOOLS), 'models': [], 'network_attempts': 0,
              'optional_export_components_missing': [list(row) for row in optional_missing],
              'network_guard_scope': 'Python socket connects blocked; not OS firewall certification',
              'production_ready': False}
    original_connect, original_create = socket.socket.connect, socket.create_connection
    def blocked(*args, **kwargs):
        result['network_attempts'] += 1
        raise RuntimeError('Red prohibida durante la comprobación local.')
    socket.socket.connect = blocked
    socket.create_connection = blocked
    try:
        for name in ('small', 'medium'):
            folder = local_model_source(name)
            architecture = inspect_model(folder, name)
            service = WhisperService()
            service.load_model(name, 'cpu', 'int8')
            identity = id(service._model)
            service.load_model(name, 'cpu', 'int8')
            assert id(service._model) == identity
            result['models'].append({'name': name, 'architecture': architecture,
                                     'loaded': True, 'reused': True, 'device': 'cpu', 'compute_type': 'int8'})
            del service
            gc.collect()
    finally:
        socket.socket.connect, socket.create_connection = original_connect, original_create
    from app.services.batch_runtime_state import engine_fingerprint
    result['engine_fingerprint'] = engine_fingerprint()
    return result
