"""Explicit local text encodings and Windows extended input paths."""
import os
import ntpath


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
