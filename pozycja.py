# Odczyt pozycji bohatera z pamieci Gothic 3 (TYLKO odczyt, nic nie zapisuje do gry).
#
# Lancuch wzięty z kodu gry (Gothic 3 Community Patch 1.75):
#   Game.dll  gCInfo_PS::GetPlayer()       -> mov eax,[Game+0x3F0218]; mov eax,[eax+0x1C]
#   Engine.dll eCEntity::GetWorldPosition() -> lea eax,[ecx+0x70]   (bCVector x,y,z)
# Macierz swiata encji (4x4 float) zaczyna sie pod +0x40; wiersz 2 (+0x60) to kierunek "do przodu".
import ctypes, ctypes.wintypes as wt, struct, time, threading, math

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
PROCESS_VM_READ, PROCESS_QUERY_LIMITED = 0x0010, 0x1000
TH32CS_SNAPPROCESS, TH32CS_SNAPMODULE, TH32CS_SNAPMODULE32 = 0x2, 0x8, 0x10

GAME_PLAYER_GLOBAL = 0x3F0218
OFF_PLAYER = 0x1C
OFF_MATRIX = 0x40
OFF_POS = 0x70


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wt.DWORD), ("cntThreads", wt.DWORD),
                ("th32ParentProcessID", wt.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", wt.DWORD),
                ("szExeFile", ctypes.c_wchar * 260)]


class MODULEENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("th32ModuleID", wt.DWORD), ("th32ProcessID", wt.DWORD),
                ("GlblcntUsage", wt.DWORD), ("ProccntUsage", wt.DWORD), ("modBaseAddr", ctypes.c_void_p),
                ("modBaseSize", wt.DWORD), ("hModule", wt.HMODULE), ("szModule", ctypes.c_wchar * 256),
                ("szExePath", ctypes.c_wchar * 260)]


k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
k32.OpenProcess.restype = wt.HANDLE
k32.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.CloseHandle.argtypes = [wt.HANDLE]
INVALID = ctypes.c_void_p(-1).value


def find_pid(exe="gothic3.exe"):
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap in (None, INVALID):
        return None
    try:
        e = PROCESSENTRY32W(); e.dwSize = ctypes.sizeof(e)
        ok = k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            if e.szExeFile.lower() == exe:
                return e.th32ProcessID
            ok = k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        k32.CloseHandle(snap)
    return None


def module_base(pid, name="game.dll"):
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid)
    if snap in (None, INVALID):
        return None
    try:
        m = MODULEENTRY32W(); m.dwSize = ctypes.sizeof(m)
        ok = k32.Module32FirstW(snap, ctypes.byref(m))
        while ok:
            if m.szModule.lower() == name:
                return m.modBaseAddr
            ok = k32.Module32NextW(snap, ctypes.byref(m))
    finally:
        k32.CloseHandle(snap)
    return None


class PlayerReader:
    def __init__(self):
        self.h = None
        self.pid = None
        self.game = None
        self.last = {"ok": False, "powod": "start"}
        self.next_attach = 0

    def close(self):
        if self.h:
            k32.CloseHandle(self.h)
        self.h = self.pid = self.game = None

    def read(self, addr, size):
        buf = ctypes.create_string_buffer(size)
        n = ctypes.c_size_t()
        if not k32.ReadProcessMemory(self.h, ctypes.c_void_p(addr), buf, size, ctypes.byref(n)) or n.value != size:
            raise OSError("read")
        return buf.raw

    def u32(self, addr):
        return struct.unpack("<I", self.read(addr, 4))[0]

    def attach(self):
        if time.time() < self.next_attach:
            return False
        self.next_attach = time.time() + 3
        pid = find_pid()
        if not pid:
            self.last = {"ok": False, "powod": "gra nie dziala"}
            return False
        base = module_base(pid)
        h = k32.OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_LIMITED, False, pid)
        if not base or not h:
            self.last = {"ok": False, "powod": "brak dostepu do procesu gry"}
            if h:
                k32.CloseHandle(h)
            return False
        self.h, self.pid, self.game = h, pid, base
        return True

    def poll(self):
        if not self.h and not self.attach():
            return self.last
        try:
            info = self.u32(self.game + GAME_PLAYER_GLOBAL)
            if not info:
                raise LookupError("menu")
            ent = self.u32(info + OFF_PLAYER)
            if not ent:
                raise LookupError("menu")
            m = struct.unpack("<16f", self.read(ent + OFF_MATRIX, 64))
            x, y, z = m[12], m[13], m[14]
            fx, fz = m[8], m[10]  # wiersz "do przodu"
            if not all(map(math.isfinite, (x, y, z))) or max(abs(x), abs(y), abs(z)) > 1e7:
                raise LookupError("dziwne dane")
            self.last = {"ok": True, "x": x, "y": y, "z": z, "fx": fx, "fz": fz, "t": time.time()}
        except LookupError as e:
            self.last = {"ok": False, "powod": "gra w menu / wczytywanie" if str(e) == "menu" else str(e)}
        except OSError:
            self.close()
            self.last = {"ok": False, "powod": "gra zamknieta"}
        return self.last


# ---------------------------------------------------------------------------
# Adanos Engine (adanos.exe, 64-bit). Silnik liczy pozycje w metrach wzgledem
# ruchomego "srodka swiata" (floating origin). W glownym watku gry lezy obok siebie:
#   [srodek swiata w cm: 3 x float][pozycja kamery w m: 3 x float]
# a w innym miejscu tego samego stosu: [pozycja kamery][kierunek kamery: 3 x float].
# Pozycja w ukladzie oryginalnej gry (cm) = srodek + kamera * 100.
# Miejsca na stosie (odleglosc od podstawy stosu watku) znalezione dla Adanos 1.2.0;
# po aktualizacji Adanosa czytnik sam przeszukuje stosy watkow.
ADANOS_ORIGIN_CAM = [0x9720]      # [srodek cm][kamera m]
ADANOS_CAM_FWD = [0x1D640]        # [kamera m][kierunek]

TH32CS_SNAPTHREAD = 0x4
k32.OpenThread.restype = wt.HANDLE
k32.OpenThread.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
ntdll = ctypes.WinDLL("ntdll")
ntdll.NtQueryInformationThread.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.ULONG, ctypes.c_void_p]


class THREADENTRY32(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ThreadID", wt.DWORD),
                ("th32OwnerProcessID", wt.DWORD), ("tpBasePri", ctypes.c_long), ("tpDeltaPri", ctypes.c_long), ("dwFlags", wt.DWORD)]


class THREAD_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [("ExitStatus", ctypes.c_long), ("TebBaseAddress", ctypes.c_void_p), ("UniqueProcess", ctypes.c_void_p),
                ("UniqueThread", ctypes.c_void_p), ("AffinityMask", ctypes.c_size_t), ("Priority", ctypes.c_long),
                ("BasePriority", ctypes.c_long)]


def _plausible_cam(v):
    return all(map(math.isfinite, v)) and max(abs(t) for t in v) < 5000


def _plausible_origin(o):
    # srodek swiata: pelne metry (wielokrotnosci 100 cm), w granicach swiata
    return (all(map(math.isfinite, o)) and abs(o[0]) < 500000 and abs(o[2]) < 500000 and abs(o[1]) < 100000
            and all(abs(t - round(t / 100) * 100) < 0.01 for t in o) and (o[0] or o[2]))


class AdanosReader:
    def __init__(self):
        self.h = self.pid = None
        self.base = None          # podstawa stosu glownego watku
        self.oc = self.cf = None  # znalezione odleglosci od podstawy
        self.next_attach = 0
        self.last = {"ok": False, "powod": "start"}
        self.prev = None          # poprzednia pozycja (kierunek z ruchu, gdy brak wektora)

    def close(self):
        if self.h:
            k32.CloseHandle(self.h)
        self.h = self.pid = self.base = None

    def read(self, addr, size):
        buf = ctypes.create_string_buffer(size)
        n = ctypes.c_size_t()
        if not k32.ReadProcessMemory(self.h, ctypes.c_void_p(addr), buf, size, ctypes.byref(n)) or n.value != size:
            raise OSError("read")
        return buf.raw

    def stacks(self):
        out = []
        snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0)
        te = THREADENTRY32(); te.dwSize = ctypes.sizeof(te)
        ok = k32.Thread32First(snap, ctypes.byref(te))
        try:
            while ok:
                if te.th32OwnerProcessID == self.pid:
                    th = k32.OpenThread(0x0040 | 0x0800, False, te.th32ThreadID)
                    if th:
                        tbi = THREAD_BASIC_INFORMATION()
                        if ntdll.NtQueryInformationThread(th, 0, ctypes.byref(tbi), ctypes.sizeof(tbi), None) == 0 \
                                and tbi.TebBaseAddress:
                            try:
                                _, sb, sl = struct.unpack("<QQQ", self.read(tbi.TebBaseAddress, 24))
                                out.append((sb, sl))
                            except OSError:
                                pass
                        k32.CloseHandle(th)
                ok = k32.Thread32Next(snap, ctypes.byref(te))
        finally:
            k32.CloseHandle(snap)
        return out

    def try_offsets(self, sb, oc, cf):
        o_c = struct.unpack("<6f", self.read(sb - oc, 24))
        if not (_plausible_origin(o_c[:3]) and _plausible_cam(o_c[3:])):
            return None
        fwd = None
        if cf:
            c_f = struct.unpack("<6f", self.read(sb - cf, 24))
            same = all(abs(a - b) < 0.05 for a, b in zip(c_f[:3], o_c[3:]))
            ln = math.sqrt(sum(t * t for t in c_f[3:]))
            if same and abs(ln - 1) < 0.02:
                fwd = c_f[3:]
        return o_c, fwd

    def search(self):
        """Szuka na stosach watkow ukladu [srodek cm][kamera m] (+ opcjonalnie [kamera][kierunek])."""
        for sb, sl in self.stacks():
            for oc in ADANOS_ORIGIN_CAM:
                for cf in ADANOS_CAM_FWD:
                    try:
                        r = self.try_offsets(sb, oc, cf)
                    except OSError:
                        r = None
                    if r and r[1]:
                        return sb, oc, cf
        # nieznana wersja Adanosa: przeszukaj cale stosy
        for sb, sl in self.stacks():
            size = min(sb - sl, 0x40000)
            try:
                d = self.read(sb - size, size)
            except OSError:
                continue
            fl = len(d) // 4
            vals = struct.unpack("<%df" % fl, d[:fl * 4])
            pos_oc = []
            for i in range(0, fl - 6):
                if _plausible_origin(vals[i:i + 3]) and _plausible_cam(vals[i + 3:i + 6]) and any(vals[i + 3:i + 6]):
                    pos_oc.append(i)
            for i in pos_oc:
                org = d[i * 4:(i + 3) * 4]
                cam = d[(i + 3) * 4:(i + 6) * 4]
                # prawdziwe dane wystepuja na stosie glownego watku w kilku kopiach
                if d.count(org) < 3 or d.count(cam) < 3 or max(abs(t) for t in vals[i:i + 3]) < 1000:
                    continue
                j = d.find(cam)
                while j >= 0:
                    if j != (i + 3) * 4 and j % 4 == 0 and j + 24 <= len(d):
                        f = struct.unpack_from("<3f", d, j + 12)
                        if all(map(math.isfinite, f)) and abs(math.sqrt(sum(t * t for t in f)) - 1) < 0.02:
                            return sb, size - i * 4, size - j
                    j = d.find(cam, j + 1)
        return None

    def attach(self):
        if time.time() < self.next_attach:
            return False
        self.next_attach = time.time() + 3
        pid = find_pid("adanos.exe")
        if not pid:
            self.last = {"ok": False, "powod": "gra nie dziala"}
            return False
        h = k32.OpenProcess(PROCESS_VM_READ | 0x0400, False, pid)
        if not h:
            self.last = {"ok": False, "powod": "brak dostepu do procesu gry"}
            return False
        self.h, self.pid = h, pid
        found = self.search()
        if not found:
            self.close()
            self.last = {"ok": False, "powod": "gra w menu / wczytywanie (Adanos)"}
            return False
        self.base, self.oc, self.cf = found
        return True

    def poll(self):
        if not self.base and not self.attach():
            return self.last
        try:
            r = self.try_offsets(self.base, self.oc, self.cf)
            if not r:
                raise LookupError("menu")
            o_c, fwd = r
            x = o_c[0] + o_c[3] * 100
            y = o_c[1] + o_c[4] * 100
            z = o_c[2] + o_c[5] * 100
            if fwd:
                fx, fz = fwd[0], fwd[2]
            elif self.prev and math.hypot(x - self.prev[0], z - self.prev[1]) > 30:
                fx, fz = x - self.prev[0], z - self.prev[1]
            else:
                fx, fz = (self.last.get("fx", 0.0), self.last.get("fz", 1.0)) if self.last.get("ok") else (0.0, 1.0)
            self.prev = (x, z)
            self.last = {"ok": True, "x": x, "y": y, "z": z, "fx": fx, "fz": fz, "t": time.time(), "silnik": "adanos"}
        except LookupError:
            self.last = {"ok": False, "powod": "gra w menu / wczytywanie (Adanos)"}
            self.base = None
            self.next_attach = time.time() + 1
        except OSError:
            self.close()
            self.last = {"ok": False, "powod": "gra zamknieta"}
        return self.last


_reader = None
_adanos = None
_lock = threading.Lock()


def get_position():
    global _reader, _adanos
    with _lock:
        if _adanos is None:
            _adanos = AdanosReader()
        if _adanos.h or find_pid("adanos.exe"):
            return _adanos.poll()
        if _reader is None:
            _reader = PlayerReader()
        return _reader.poll()


if __name__ == "__main__":
    # test: python pozycja.py  -> wypisuje pozycje co 0.5 s
    while True:
        print(get_position())
        time.sleep(0.5)
