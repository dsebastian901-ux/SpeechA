"""Explicit local text encodings and Windows extended input paths."""
import os
import ntpath
import tempfile
from pathlib import Path
import hashlib
from functools import lru_cache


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


@lru_cache(maxsize=1)
def _windows_file_version_api():
    import ctypes
    from ctypes import wintypes
    class BasicInfo(ctypes.Structure):
        _fields_ = [('creation',ctypes.c_longlong),('access',ctypes.c_longlong),
                    ('write',ctypes.c_longlong),('change',ctypes.c_longlong),
                    ('attributes',wintypes.DWORD)]
    kernel = ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateFileW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,
        ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
    kernel.CreateFileW.restype=wintypes.HANDLE
    kernel.GetFileInformationByHandleEx.argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD]
    kernel.GetFileInformationByHandleEx.restype=wintypes.BOOL
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    kernel.CloseHandle.restype=wintypes.BOOL
    return kernel,BasicInfo


def file_change_token(path, stat):
    """Change version, not Windows creation time; unavailable means no reuse.

    Python 3.10 st_ctime on Windows is creation time. Native ChangeTime also
    proved unchanged after a restored mtime on the Windows regression runner.
    Include a streamed content digest there: timestamps alone cannot authorize
    reuse of verified model bytes. Failure disables the optimization. Linux
    uses its inode change time; this function never replaces manifest checks.
    """
    if os.name != 'nt':
        return stat.st_ctime_ns
    import ctypes
    try:
        kernel,BasicInfo=_windows_file_version_api()
        handle=kernel.CreateFileW(native_path(path),0x80,7,None,3,0,None)
        if handle in (None,ctypes.c_void_p(-1).value):return None
        try:
            info=BasicInfo()
            if not kernel.GetFileInformationByHandleEx(handle,0,ctypes.byref(info),ctypes.sizeof(info)):
                return None
            return (info.change, file_sha256(path)) if info.change>0 else None
        finally:
            kernel.CloseHandle(handle)
    except (OSError,AttributeError):
        return None
