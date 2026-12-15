# Stosy watkow adanos.exe: podstawa stosu kazdego watku (z TEB). Tylko odczyt.
import ctypes, ctypes.wintypes as wt, struct, sys, os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import adanos_szukaj as A

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
ntdll = ctypes.WinDLL("ntdll")
k32.OpenThread.restype = wt.HANDLE
k32.OpenThread.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
k32.CloseHandle.argtypes = [wt.HANDLE]


class TE32(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ThreadID", wt.DWORD),
                ("th32OwnerProcessID", wt.DWORD), ("tpBasePri", ctypes.c_long), ("tpDeltaPri", ctypes.c_long), ("dwFlags", wt.DWORD)]


class TBI(ctypes.Structure):
    _fields_ = [("ExitStatus", ctypes.c_long), ("TebBaseAddress", ctypes.c_void_p), ("UniqueProcess", ctypes.c_void_p),
                ("UniqueThread", ctypes.c_void_p), ("AffinityMask", ctypes.c_size_t), ("Priority", ctypes.c_long), ("BasePriority", ctypes.c_long)]


ntdll.NtQueryInformationThread.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.ULONG, ctypes.c_void_p]


def stacks(p):
    """[(tid, stack_base, stack_limit)] dla watkow procesu p (A.Proc)."""
    out = []
    snap = k32.CreateToolhelp32Snapshot(0x4, 0)
    te = TE32(); te.dwSize = ctypes.sizeof(te)
    ok = k32.Thread32First(snap, ctypes.byref(te))
    try:
        while ok:
            if te.th32OwnerProcessID == p.pid:
                h = k32.OpenThread(0x0040 | 0x0800, False, te.th32ThreadID)  # QUERY_INFORMATION | QUERY_LIMITED
                if h:
                    tbi = TBI()
                    if ntdll.NtQueryInformationThread(h, 0, ctypes.byref(tbi), ctypes.sizeof(tbi), None) == 0 and tbi.TebBaseAddress:
                        d = p.read(tbi.TebBaseAddress, 24)
                        if d:
                            _, base, limit = struct.unpack("<QQQ", d)
                            out.append((te.th32ThreadID, base, limit))
                    k32.CloseHandle(h)
            ok = k32.Thread32Next(snap, ctypes.byref(te))
    finally:
        k32.CloseHandle(snap)
    return out


if __name__ == "__main__":
    p = A.Proc()
    ss = stacks(p)
    print("watkow:", len(ss))
    targets = [int(x, 16) for x in sys.argv[1:]]
    for tid, base, limit in ss:
        for t in targets:
            if limit <= t < base:
                print("  0x%X: watek %d, podstawa 0x%X, przesuniecie od podstawy 0x%X" % (t, tid, base, base - t))
