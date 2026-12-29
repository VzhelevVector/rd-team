"""Process access on Windows through kernel32."""
import ctypes
from contextlib import contextmanager
from ctypes import wintypes

QUERY_LIMITED_INFORMATION = 0x1000
TERMINATE = 0x0001
STILL_ACTIVE = 259
SNAPSHOT_PROCESSES = 0x00000002
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002
INVALID_HANDLE = ctypes.c_void_p(-1).value


class ProcessEntry32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]


def _load_kernel32():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    k.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry32W)]
    k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry32W)]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.SetThreadExecutionState.argtypes = [wintypes.DWORD]
    return k


kernel32 = _load_kernel32()


def _created(handle):
    """Creation time in FILETIME ticks (100 ns), or None for a process that has ended."""
    code = wintypes.DWORD()
    if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value != STILL_ACTIVE:
        return None
    times = [wintypes.FILETIME() for _ in range(4)]
    if not kernel32.GetProcessTimes(handle, *(ctypes.byref(t) for t in times)):
        return None
    return times[0].dwHighDateTime << 32 | times[0].dwLowDateTime


def created(pid):
    handle = kernel32.OpenProcess(QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        return _created(handle)
    finally:
        kernel32.CloseHandle(handle)


def table():
    snapshot = kernel32.CreateToolhelp32Snapshot(SNAPSHOT_PROCESSES, 0)
    if not snapshot or snapshot == INVALID_HANDLE:
        raise ctypes.WinError(ctypes.get_last_error())
    rows = []
    try:
        entry = ProcessEntry32W()
        entry.dwSize = ctypes.sizeof(entry)
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            rows.append((entry.th32ProcessID, entry.th32ParentProcessID, entry.szExeFile))
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return [(pid, parent, name, created(pid)) for pid, parent, name in rows]


def terminate(pid, expected_created, force=False):
    """Check and kill through one handle, so the PID cannot be reused in between.
    Exit code 0 lets Windows Terminal close the tab."""
    handle = kernel32.OpenProcess(TERMINATE | QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return False
    try:
        return _created(handle) == expected_created and bool(kernel32.TerminateProcess(handle, 0))
    finally:
        kernel32.CloseHandle(handle)


@contextmanager
def keep_awake(display):
    kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED | (ES_DISPLAY_REQUIRED if display else 0))
    try:
        yield
    finally:
        kernel32.SetThreadExecutionState(ES_CONTINUOUS)
