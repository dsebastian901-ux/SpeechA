"""Private complete stage backups. No network and no model training.

Rutas siempre POSIX dentro del ZIP y del manifiesto (Path.as_posix), para que
un respaldo creado en Windows verifique igual en Linux y viceversa. Los
manifiestos antiguos con separadores invertidos se normalizan al leer, sin
invalidar respaldos ya creados; SHA-256, tamaños, inventario y protección
contra rutas inseguras se conservan íntegros.
"""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import zipfile

MANIFEST = 'MANIFEST_BACKUP.json'


def fingerprint(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _stream_sha256(stream):
    digest = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
        digest.update(chunk)
    return digest.hexdigest()


def posix_rel(path, root):
    """Ruta relativa con separadores POSIX en Windows y Linux."""
    return Path(path).relative_to(root).as_posix()


def normalize_member(name):
    """Normaliza un nombre de miembro/manifiesto a POSIX y rechaza inseguros.

    Acepta separadores invertidos de manifiestos antiguos de Windows.
    Rechaza rutas absolutas, de unidad, '..' y vacías.
    """
    if not isinstance(name, str) or not name.strip():
        raise ValueError('Ruta del respaldo no permitida: %r' % (name,))
    normalized = name.replace('\\', '/')
    pure = PurePosixPath(normalized)
    if (normalized.startswith('/') or pure.is_absolute() or '..' in pure.parts
            or (len(normalized) > 1 and normalized[1] == ':')):
        raise ValueError('Ruta del respaldo no permitida: ' + name)
    parts = [part for part in pure.parts if part not in ('', '.')]
    if not parts:
        raise ValueError('Ruta del respaldo no permitida: ' + name)
    return '/'.join(parts)


def _apart(path, label):
    """Aparta un archivo inválido/parcial con trazabilidad; nunca lo borra."""
    path = Path(path)
    if not path.exists():
        return None
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    target = path.with_name(path.name + f'.{label}-{stamp}')
    counter = 1
    while target.exists():
        counter += 1
        target = path.with_name(path.name + f'.{label}-{stamp}-{counter}')
    os.replace(path, target)
    return target


def sync_code(root):
    repo = Path(__file__).resolve().parents[4]
    try:
        names = subprocess.check_output(
            ['git', 'ls-files', '--cached', '--others', '--exclude-standard'],
            cwd=repo, text=True, stderr=subprocess.DEVNULL).splitlines()
        commit = subprocess.check_output(
            ['git', 'rev-parse', 'HEAD'], cwd=repo, text=True).strip()
        (root / 'SOURCE_COMMIT.txt').write_text(commit + '\n', encoding='utf8')
    except (subprocess.CalledProcessError, FileNotFoundError):
        # Exported private backups deliberately have no .git directory. Their
        # exact source files remain covered by the backup manifest's hashes.
        if not (root / 'SOURCE_COMMIT.txt').is_file():
            raise ValueError('Falta procedencia del código restaurado')
        names = [posix_rel(p, repo) for p in repo.rglob('*') if p.is_file()]
    for name in names:
        # git emite rutas POSIX; el respaldo restaurado puede traer '\'.
        posix = name.replace('\\', '/').strip()
        if not posix:
            continue
        p = Path(*PurePosixPath(posix).parts)
        if (PurePosixPath(posix).parts[0] == 'proyecto'
                or posix.startswith(
                    'validacion/r75-inteligencia-conversacional-20261213')
                or posix in ['AGENTS.md', 'README.md', '.gitignore']) \
                and p.suffix in {'.py', '.json', '.jsonl', '.txt', '.md', '.csv'}:
            target = root / 'code' / p
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            if (repo / p).resolve() != target.resolve():
                shutil.copyfile(repo / p, target)
    if subprocess.run([sys.executable, '-c', 'import pip'],
                      capture_output=True).returncode == 0:
        env = subprocess.check_output(
            [sys.executable, '-m', 'pip', 'freeze'], text=True)
    else:
        cache = root / '.uv-cache'
        env = subprocess.check_output(
            ['uv', 'pip', 'freeze', '--python', sys.executable], text=True,
            env=dict(os.environ, UV_CACHE_DIR=str(cache)))
    (root / 'requirements-restauracion.lock').write_text(env, encoding='utf8')
    (root / 'RESTAURAR.txt').write_text(
        'CONFIDENCIAL. No subir a GitHub.\n'
        'Windows x64 o Linux x64, Python 3.10-3.13.\n'
        'Crear un venv e instalar requirements-restauracion.lock '
        '(wheelhouse cuando esté disponible).\n'
        'Código en code/. Modelos en models/. Corpus y procedencia en corpus/.\n'
        'Pesos reconstruidos: no son una copia acreditada de los originales.\n'
        'Las muestras históricas no acreditan independencia de inspecciones '
        'anteriores.\n'
        'Verificar MANIFEST_BACKUP.json y restauracion_final.json antes de '
        'continuar.\n', encoding='utf8')


def _report(out, stage, files, reused=False):
    report = dict(stage=stage, file=out.name, bytes=out.stat().st_size,
                  sha256=fingerprint(out), files=files,
                  zip_and_hashes_verified=True, reused=reused)
    out.with_suffix('.verification.json').write_text(
        json.dumps(report, indent=2), encoding='utf8')
    return report


def backup(root, out, stage):
    root, out = Path(root).resolve(), Path(out).resolve()
    if root in out.parents:
        raise ValueError('Respaldo nuevo fuera del directorio de trabajo obligatorio')
    out.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = out.with_suffix('.part')
    # Reanudación: un respaldo final o un .part ya completos y verificados se
    # reutilizan/promueven; uno inválido se aparta con trazabilidad, sin
    # borrar jamás un respaldo válido.
    for candidate, promote in ((out, False), (tmp, True)):
        if candidate.is_file():
            try:
                spec = verify(candidate)
            except Exception:
                _apart(candidate, 'invalido')
                continue
            if spec.get('stage') != stage:
                _apart(candidate, 'otra-etapa')
                continue
            if promote:
                os.replace(candidate, out)
                try:
                    os.chmod(out, 0o600)
                except OSError:
                    pass
            return _report(out, stage, len(spec['files']), reused=True)
    sync_code(root)
    files = []
    for p in sorted(root.rglob('*')):
        rel = p.relative_to(root)
        if rel.as_posix() == MANIFEST:
            continue  # A restored manifest describes the previous archive.
        if any(x in {'cache', '__pycache__', 'restauraciones', 'venv', '.uv-cache'}
               or x.startswith('.venv') for x in rel.parts):
            continue
        if p.is_symlink():
            raise ValueError('No respaldar enlaces indirectos')
        if not p.is_file() or p.suffix == '.part':
            continue
        if p.name == 'training.jsonl' and 'annotations' in rel.parts \
                and not (p.parent / 'summary.json').exists():
            continue  # Do not snapshot an incomplete annotation stage.
        files.append(p)
    manifest = dict(
        schema='mrs-r75-private-backup-1', stage=stage,
        original_weights_reproduced=False,
        source_commit=(root / 'SOURCE_COMMIT.txt').read_text().strip(),
        files={posix_rel(p, root): dict(bytes=p.stat().st_size,
                                        sha256=fingerprint(p)) for p in files})
    with zipfile.ZipFile(tmp, 'x', compression=zipfile.ZIP_DEFLATED,
                         compresslevel=3) as z:
        for p in files:
            z.write(p, posix_rel(p, root))
        z.writestr(MANIFEST, json.dumps(manifest, indent=2))
    verify(tmp)
    os.replace(tmp, out)
    try:
        os.chmod(out, 0o600)
    except OSError:
        pass
    return _report(out, stage, len(files))


def verify(archive, destination=None):
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:
            raise ValueError('ZIP dañado')
        members = {}
        for info in z.infolist():
            if info.filename.endswith(('/', '\\')):
                continue  # entradas de directorio, sin payload
            normalized = normalize_member(info.filename)
            if normalized in members:
                raise ValueError('Inventario del respaldo incorrecto: '
                                 'miembro duplicado tras normalizar: ' + normalized)
            members[normalized] = info
        if MANIFEST not in members:
            raise ValueError('Inventario del respaldo incorrecto: falta ' + MANIFEST)
        spec = json.loads(z.read(members[MANIFEST].filename))
        declared = {}
        for name, meta in spec['files'].items():
            normalized = normalize_member(name)
            if normalized in declared or normalized == MANIFEST:
                raise ValueError('Inventario del respaldo incorrecto: '
                                 'clave duplicada tras normalizar: ' + normalized)
            declared[normalized] = meta
        expected = set(declared) | {MANIFEST}
        if set(members) != expected:
            raise ValueError('Inventario del respaldo incorrecto')
        for name, meta in declared.items():
            info = members[name]
            with z.open(info.filename) as f:
                actual = _stream_sha256(f)
            if actual != meta['sha256'] or info.file_size != meta['bytes']:
                raise ValueError('Archivo alterado: ' + name)
        # Manifiesto normalizado para quien restaura/reporta.
        spec = dict(spec, files=declared)
        if destination:
            destination = Path(destination)
            destination.mkdir(mode=0o700, parents=True, exist_ok=False)
            base = destination.resolve()
            for name in sorted(members):
                target = (base / Path(*PurePosixPath(name).parts)).resolve()
                if base not in target.parents:
                    raise ValueError('Ruta del respaldo no permitida: ' + name)
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(members[name].filename) as source, \
                        target.open('xb') as sink:
                    shutil.copyfileobj(source, sink)
            for name, meta in declared.items():
                restored = destination / Path(*PurePosixPath(name).parts)
                if fingerprint(restored) != meta['sha256']:
                    raise ValueError('Restauración incorrecta')
            if not (destination / 'SOURCE_COMMIT.txt').exists():
                (destination / 'SOURCE_COMMIT.txt').write_text(
                    spec.get('source_commit', 'UNKNOWN') + '\n', encoding='utf8')
    return spec


def recover_parts(folder):
    """Gestiona .part de respaldos fallidos sin eliminar respaldos válidos.

    Un .part que verifica completo se promueve a .zip; uno incompleto o
    alterado se aparta con sufijo trazable. Devuelve el detalle por archivo.
    """
    folder = Path(folder)
    actions = []
    if not folder.is_dir():
        return actions
    for part in sorted(folder.glob('*.part')):
        target = (part.with_name(part.name[:-len('.part')])
                  if part.name.endswith('.zip.part')
                  else part.with_suffix('.zip'))
        try:
            spec = verify(part)
        except Exception as error:
            moved = _apart(part, 'invalido')
            actions.append(dict(file=part.name, action='apartado-invalido',
                                moved_to=moved.name if moved else None,
                                error=type(error).__name__))
            continue
        if target.exists():
            try:
                verify(target)
                moved = _apart(part, 'duplicado-verificado')
                actions.append(dict(file=part.name,
                                    action='apartado-duplicado-verificado',
                                    moved_to=moved.name if moved else None,
                                    stage=spec.get('stage')))
                continue
            except Exception:
                _apart(target, 'invalido')
        os.replace(part, target)
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass
        actions.append(dict(file=part.name, action='promovido-verificado',
                            moved_to=target.name, stage=spec.get('stage')))
    return actions


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest='command', required=True)
    b = sub.add_parser('backup')
    b.add_argument('root', type=Path)
    b.add_argument('out', type=Path)
    b.add_argument('stage')
    v = sub.add_parser('verify')
    v.add_argument('archive', type=Path)
    v.add_argument('--destination', type=Path)
    r = sub.add_parser('recover-parts')
    r.add_argument('folder', type=Path)
    args = vars(p.parse_args())
    command = args.pop('command')
    if command == 'backup':
        result = backup(**args)
    elif command == 'recover-parts':
        result = dict(part_files=recover_parts(**args))
    else:
        spec = verify(**args)
        result = dict(files=len(spec['files']), verified=True,
                      stage=spec.get('stage'))
    print(json.dumps(result, indent=2))
