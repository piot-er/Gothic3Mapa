# Szukanie pozycji bohatera w pamieci Adanos Engine (adanos.exe, 64-bit). TYLKO odczyt.
#   py adanos_szukaj.py find X Y Z      - pierwsze wyszukiwanie (wartosci z konsoli/HUD Adanosa)
#   py adanos_szukaj.py check X Y Z     - odsiewa kandydatow po zmianie pozycji
#   py adanos_szukaj.py show            - wypisuje aktualne wartosci kandydatow
#   py adanos_szukaj.py ptr             - szuka statycznych wskaznikow (z adanos.exe) do kandydatow
import ctypes, ctypes.wintypes as wt, json, os, re, struct, sys, time

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.OpenProcess.restype = wt.HANDLE
k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
k32.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
k32.CloseHandle.argtypes = [wt.HANDLE]


class MBI(ctypes.Structure):
    _fields_ = [("BaseAddress", ctypes.c_void_p), ("AllocationBase", ctypes.c_void_p), ("AllocationProtect", wt.DWORD),
                ("PartitionId", wt.WORD), ("RegionSize", ctypes.c_size_t), ("State", wt.DWORD),
                ("Protect", wt.DWORD), ("Type", wt.DWORD)]


k32.VirtualQueryEx.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.POINTER(MBI), ctypes.c_size_t]
k32.VirtualQueryEx.restype = ctypes.c_size_t


class PE32(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wt.DWORD), ("cntThreads", wt.DWORD), ("th32ParentProcessID", wt.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", wt.DWORD), ("szExeFile", ctypes.c_wchar * 260)]


class ME32(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("th32ModuleID", wt.DWORD), ("th32ProcessID", wt.DWORD), ("GlblcntUsage", wt.DWORD),
                ("ProccntUsage", wt.DWORD), ("modBaseAddr", ctypes.c_void_p), ("modBaseSize", wt.DWORD), ("hModule", wt.HMODULE),
                ("szModule", ctypes.c_wchar * 256), ("szExePath", ctypes.c_wchar * 260)]


EXE = "adanos.exe"
STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "adanos_kandydaci.json")


def find_pid():
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)
    e = PE32(); e.dwSize = ctypes.sizeof(e)
    ok = k32.Process32FirstW(snap, ctypes.byref(e))
    try:
        while ok:
            if e.szExeFile.lower() == EXE:
                return e.th32ProcessID
            ok = k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        k32.CloseHandle(snap)


def module(pid):
    snap = k32.CreateToolhelp32Snapshot(0x8 | 0x10, pid)
    m = ME32(); m.dwSize = ctypes.sizeof(m)
    ok = k32.Module32FirstW(snap, ctypes.byref(m))
    try:
        while ok:
            if m.szModule.lower() == EXE:
                return m.modBaseAddr, m.modBaseSize
            ok = k32.Module32NextW(snap, ctypes.byref(m))
    finally:
        k32.CloseHandle(snap)


class Proc:
    def __init__(self):
        self.pid = find_pid()
        if not self.pid:
            raise SystemExit("Adanos nie dziala")
        self.h = k32.OpenProcess(0x0010 | 0x0400, False, self.pid)
        self.base, self.size = module(self.pid)

    def read(self, addr, n):
        buf = ctypes.create_string_buffer(n)
        got = ctypes.c_size_t()
        if not k32.ReadProcessMemory(self.h, ctypes.c_void_p(addr), buf, n, ctypes.byref(got)):
            return None
        return buf.raw[:got.value]

    def regions(self, writable=True):
        a, mbi = 0, MBI()
        while k32.VirtualQueryEx(self.h, ctypes.c_void_p(a), ctypes.byref(mbi), ctypes.sizeof(mbi)):
            base, size = mbi.BaseAddress or 0, mbi.RegionSize
            if mbi.State == 0x1000 and not (mbi.Protect & 0x100) and not (mbi.Protect & 0x01):
                ok = mbi.Protect & (0x04 | 0x08 | 0x40 | 0x80) if writable else mbi.Protect & 0xEE
                if ok:
                    yield base, size
            a = base + size
            if a >= 0x7FFFFFFFFFFF:
                break


def chunks(p, writable=True, step=64 << 20):
    for base, size in p.regions(writable):
        off = 0
        while off < size:
            n = min(step, size - off)
            d = p.read(base + off, n)
            if d:
                yield base + off, d
            off += n


def near(a, b, tol):
    return abs(a - b) <= tol


def cmd_find(X, Y, Z, tol):
    p = Proc()
    out = []
    t0 = time.time()
    total = 0
    for scale in (1.0, 100.0):           # metry albo centymetry
        x, y, z = X * scale, Y * scale, Z * scale
        tl = tol * scale
        top = struct.pack("<f", x)[2:]   # dwa najstarsze bajty floata (stabilne przy malej tolerancji)
        pat = re.compile(re.escape(top))
        for addr, d in chunks(p):
            if scale == 1.0:
                total += len(d)
            for m in pat.finditer(d):
                i = m.start() - 2
                if i < 0 or (addr + i) % 4:
                    continue
                vx = struct.unpack_from("<f", d, i)[0]
                if not near(vx, x, tl):
                    continue
                # uklad (x, y, z) jako float32
                if i + 12 <= len(d):
                    vy, vz = struct.unpack_from("<ff", d, i + 4)
                    if near(vz, z, tl) and near(vy, y, max(tl, 3 * scale)):
                        out.append({"a": addr + i, "t": "f3", "s": scale})
        for addr, d in chunks(p):            # double (x, y, z)
            topd = struct.pack("<d", x)[5:]
            for m in re.finditer(re.escape(topd), d):
                i = m.start() - 5
                if i < 0 or (addr + i) % 8 or i + 24 > len(d):
                    continue
                vx, vy, vz = struct.unpack_from("<ddd", d, i)
                if near(vx, x, tl) and near(vz, z, tl) and near(vy, y, max(tl, 3 * scale)):
                    out.append({"a": addr + i, "t": "d3", "s": scale})
    json.dump({"pid": p.pid, "base": p.base, "c": out}, open(STATE, "w"))
    print("przeskanowano %.1f GB w %.0f s, kandydatow: %d" % (total / 2**30, time.time() - t0, len(out)))
    show(p, out[:40])


def cmd_world(lx, ly, lz, cx, cz, r):
    """Szuka trojek (x,y,z) w oknie |x-cx|<r, |z-cz|<r (metry lub cm, float lub double, oba znaki z).
    Zapisuje kandydatow razem z przesunieciem wzgledem lokalnej kamery (lx,ly,lz)."""
    p = Proc()
    out = []
    t0 = time.time()
    specs = []
    for s in (1.0, 100.0):
        for sx in (1, -1):
            lo, hi = sorted((sx * (cx - r) * s, sx * (cx + r) * s))
            specs.append(("f", s, lo, hi))
            specs.append(("d", s, lo, hi))
    pats = []
    for kind, s, lo, hi in specs:
        if kind == "f":
            a, b = struct.pack(">f", lo), struct.pack(">f", hi)
        else:
            a, b = struct.pack(">d", lo), struct.pack(">d", hi)
        if a[0] != b[0]:
            continue
        lo2, hi2 = sorted((a[1], b[1]))
        rx = re.escape(bytes([a[0]]))
        size = 4 if kind == "f" else 8
        pats.append((kind, s, lo, hi, size, re.compile(b"[\x00-\xff]{%d}[%s-%s]%s" % (size - 2, re.escape(bytes([lo2])), re.escape(bytes([hi2])), rx), re.S)))
    for addr, d in chunks(p):
        for kind, s, lo, hi, size, pat in pats:
            fmt = "<fff" if size == 4 else "<ddd"
            for m in pat.finditer(d):
                i = m.start()
                if (addr + i) % size or i + 3 * size > len(d):
                    continue
                x, y, z = struct.unpack_from(fmt, d, i)
                if not (lo <= x <= hi):
                    continue
                if abs(abs(z) - abs(cz) * s) <= r * s and abs(y) < 500 * s:
                    out.append({"a": addr + i, "t": "f3" if size == 4 else "d3", "s": s,
                                "off": [x / s - lx, y / s - ly, z / s - lz]})
    json.dump({"pid": p.pid, "base": p.base, "c": out, "world": True}, open(STATE, "w"))
    print("%.0f s, kandydatow: %d" % (time.time() - t0, len(out)))
    for c in out[:30]:
        v = val(p, c)
        print("  0x%X %s s=%g -> %s  off=%s" % (c["a"], c["t"], c["s"], v and tuple(round(t / c["s"], 2) for t in v),
                                              [round(o, 2) for o in c["off"]]))


def cmd_wcheck(lx, ly, lz, tol):
    """Zostawia kandydatow, dla ktorych (wartosc - lokalna kamera) sie nie zmienilo."""
    st = json.load(open(STATE))
    p = Proc()
    keep = []
    for c in st["c"]:
        v = val(p, c)
        if not v:
            continue
        s = c["s"]
        off = [v[0] / s - lx, v[1] / s - ly, v[2] / s - lz]
        if all(abs(a - b) <= tol for a, b in zip(off, c["off"])):
            keep.append(c)
    st["c"] = keep
    json.dump(st, open(STATE, "w"))
    print("zostalo: %d" % len(keep))
    for c in keep[:40]:
        v = val(p, c)
        print("  0x%X %s s=%g -> %s  off=%s" % (c["a"], c["t"], c["s"], v and tuple(round(t / c["s"], 2) for t in v),
                                              [round(o, 2) for o in c["off"]]))


def val(p, c):
    if c["t"] == "f3":
        d = p.read(c["a"], 12)
        return struct.unpack("<fff", d) if d and len(d) == 12 else None
    d = p.read(c["a"], 24)
    return struct.unpack("<ddd", d) if d and len(d) == 24 else None


def show(p, cs):
    for c in cs:
        v = val(p, c)
        s = c["s"]
        print("  0x%X %s skala=%g  ->  %s" % (c["a"], c["t"], s, None if v is None else tuple(round(t / s, 2) for t in v)))


def cmd_check(X, Y, Z, tol):
    st = json.load(open(STATE))
    p = Proc()
    keep = []
    for c in st["c"]:
        v = val(p, c)
        if not v:
            continue
        s = c["s"]
        if near(v[0], X * s, tol * s) and near(v[2], Z * s, tol * s) and near(v[1], Y * s, max(tol, 3) * s):
            keep.append(c)
    st["c"] = keep
    json.dump(st, open(STATE, "w"))
    print("zostalo kandydatow: %d" % len(keep))
    show(p, keep[:40])


def cmd_show():
    st = json.load(open(STATE))
    show(Proc(), st["c"][:60])


def cmd_ptr(depth_bytes=0x4000):
    """Wskazniki z adanos.exe (statyczne) do obiektow zawierajacych kandydatow; poziom 1 i 2."""
    import bisect
    st = json.load(open(STATE))
    p = Proc()
    targets = sorted(c["a"] for c in st["c"])

    def hit(v):
        # najmniejszy cel >= v, w odleglosci < depth_bytes
        k = bisect.bisect_left(targets, v)
        return targets[k] if k < len(targets) and targets[k] - v < depth_bytes else None

    img = p.read(p.base, p.size) or b""
    n = len(img) // 8
    qs = struct.unpack_from("<%dQ" % n, img)
    lvl1 = [(i * 8, v, hit(v)) for i, v in enumerate(qs) if 0x10000 < v < 0x7FFFFFFFFFFF and hit(v)]
    print("poziom 1: %d" % len(lvl1))
    for i, v, t in lvl1[:30]:
        print("  [adanos.exe+0x%X] + 0x%X = 0x%X" % (i, t - v, t))
    ptrs = {}
    for i, v in enumerate(qs):
        if 0x10000 < v < 0x7FFFFFFFFFFF and not (p.base <= v < p.base + p.size):
            ptrs.setdefault(v, i * 8)
    print("wskaznikow z modulu na sterte: %d" % len(ptrs))
    found = 0
    for v, off in ptrs.items():
        d = p.read(v, 0x1000)
        if not d or len(d) < 8:
            continue
        m = len(d) // 8
        for j, q in enumerate(struct.unpack_from("<%dQ" % m, d)):
            t = hit(q) if 0x10000 < q < 0x7FFFFFFFFFFF else None
            if t:
                print("  [[adanos.exe+0x%X] + 0x%X] + 0x%X = 0x%X" % (off, j * 8, t - q, t))
                found += 1
                if found > 60:
                    return
    print("poziom 2: znaleziono %d" % found)


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(__doc__ or open(__file__, encoding="utf-8").read().split("import")[0])
    elif a[0] == "find":
        cmd_find(float(a[1]), float(a[2]), float(a[3]), float(a[4]) if len(a) > 4 else 1.0)
    elif a[0] == "check":
        cmd_check(float(a[1]), float(a[2]), float(a[3]), float(a[4]) if len(a) > 4 else 1.0)
    elif a[0] == "world":   # world lx ly lz cx cz r
        cmd_world(*map(float, a[1:7]))
    elif a[0] == "wcheck":  # wcheck lx ly lz [tol]
        cmd_wcheck(float(a[1]), float(a[2]), float(a[3]), float(a[4]) if len(a) > 4 else 3.0)
    elif a[0] == "show":
        cmd_show()
    elif a[0] == "ptr":
        cmd_ptr()
