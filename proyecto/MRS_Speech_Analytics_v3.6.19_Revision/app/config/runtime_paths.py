"""Stable writable state for installed builds; source installations keep their paths."""
import ast
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


def profile_root():
    return Path(os.environ.get('LOCALAPPDATA') or Path.home()/'.local/share')/'MRS_Speech_Analytics'


def atomic_copy(source, target):
    """Copy without publishing a truncated file or replacing existing user state."""
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.mrs-migrate-', dir=target.parent)
    try:
        with os.fdopen(fd, 'wb') as out, source.open('rb') as incoming:
            shutil.copyfileobj(incoming, out, length=1024*1024)
            out.flush()
            os.fsync(out.fileno())
        # Hard links publish exclusively on NTFS and local POSIX filesystems.
        # Unlike replace(), a concurrent existing preference/model always wins.
        try:
            os.link(name, target)
        except FileExistsError:
            pass
    finally:
        Path(name).unlink(missing_ok=True)


def migrate_legacy(source, target):
    source, target = Path(source), Path(target)
    if not source.is_dir() or source.resolve() == target.resolve():
        return
    if source.resolve() in target.resolve().parents:
        raise ValueError('El destino no puede estar dentro del origen de migración.')
    # An existing model is one indivisible input, not a set of missing files
    # to fill with weights/tokenizers from a different installation.
    model_root=target/'models'
    existing_models={p.name for p in model_root.iterdir()} if model_root.is_dir() else set()
    for path in source.rglob('*'):
        relative=path.relative_to(source)
        if len(relative.parts)>1 and relative.parts[0]=='models' and relative.parts[1] in existing_models:
            continue
        if path.is_symlink():
            raise ValueError('La migración local no admite enlaces; conserve el origen y revise su contenido.')
        if path.is_file():
            destination = target/relative
            if not destination.exists():
                atomic_copy(path, destination)


def migrate_approval_rules(source, target):
    """Read old literal preferences without executing an old Python module."""
    source, target = Path(source), Path(target)
    if target.exists() or not source.is_file():
        return
    permitted = {'MIN_APPROVAL_DURATION_SECONDS', 'MAX_APPROVAL_DURATION_SECONDS', 'MAX_DURATION_ACTION'}
    values = {}
    for node in ast.parse(source.read_text(encoding='utf-8-sig')).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id in permitted:
                values[node.targets[0].id] = ast.literal_eval(node.value)
    if values:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix='.mrs-rules-', dir=target.parent)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as out:
                json.dump(values, out, ensure_ascii=False, indent=2)
            atomic_copy(Path(name), target)
        finally:
            Path(name).unlink(missing_ok=True)


def writable_roots(project_root):
    project_root = Path(project_root)
    override = os.environ.get('MRS_DATA_DIR')
    installed = bool(getattr(sys, 'frozen', False))
    root = (Path(override).expanduser() if override else profile_root()/'data' if installed else project_root/'data').resolve()
    if installed:
        from app.services.local_io import atomic_write_text
        receipt=root/'.legacy_migrations_v1.json'
        migrated=json.loads(receipt.read_text(encoding='utf-8-sig')) if receipt.exists() else []
        if not isinstance(migrated,list) or any(not isinstance(p,str)for p in migrated):
            raise ValueError('Registro de migración inválido; se conserva el origen y el destino.')
        legacy = os.environ.get('MRS_LEGACY_DIR')
        if legacy:
            selected=Path(legacy).expanduser()
            nested=selected/'proyecto/MRS_Speech_Analytics_v3.6.19_Revision'
            sources=[nested if nested.is_dir() else selected]
            if not any(any((old/name).is_dir()for name in ('data','logs','reports'))
                       or (old/'app/config/approval_rules.py').is_file() for old in sources):
                raise ValueError('No se encontró la instalación anterior indicada; no se inicia una migración vacía.')
        else:
            sources=[Path(sys.executable).parent,project_root]
        for old in sources:
            identity=str(old.resolve()).casefold() if os.name=='nt' else str(old.resolve())
            if identity in migrated or not (any((old/name).is_dir()for name in ('data','logs','reports'))
                                           or (old/'app/config/approval_rules.py').is_file()):
                continue
            migrate_legacy(old/'data', root)
            migrate_approval_rules(old/'app/config/approval_rules.py', root/'approval_rules.json')
            migrate_legacy(old/'logs', root.parent/'logs')
            migrate_legacy(old/'reports', root.parent/'reports')
            migrated.append(identity)
            atomic_write_text(receipt,json.dumps(migrated,ensure_ascii=False,indent=2))
    parent = root.parent if installed or override else project_root
    return root, parent/'logs', parent/'reports'
