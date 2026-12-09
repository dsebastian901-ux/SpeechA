"""Explicit local text encodings and Windows extended input paths."""
import os
import ntpath
import tempfile
from pathlib import Path
import hashlib


def extended_windows_path(value):
    value = ntpath.abspath(os.fspath(value))
    if value.startswith('\\\\?\\'):
        return value
    return '\\\\?\\UNC\\' + value[2:] if value.startswith('\\\\') else '\\\\?\\' + value


def native_path(path):
    return extended_windows_path(path) if os.name == 'nt' else os.path.abspath(os.fspath(path))


def read_bytes(path):
    with open(native_path(path), 'rb') as stream:
        return stream.read()


def decode_text(raw):
    try:
        return raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        return raw.decode('cp1252')


def read_text(path):
    return decode_text(read_bytes(path))


def atomic_write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.mrs-write-', dir=native_path(path.parent))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, native_path(path))
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def file_sha256(path):
    checksum = hashlib.sha256()
    with open(native_path(path), 'rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            checksum.update(block)
    return checksum.hexdigest()
