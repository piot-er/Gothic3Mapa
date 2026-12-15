# Nakladka: okno mapy zawsze na wierzchu + globalny skrot klawiszowy (pokaz/ukryj).
# Tylko biblioteka standardowa (ctypes / WinAPI).
import atexit, ctypes, ctypes.wintypes as wt, json, os, threading, time

user32 = ctypes.WinDLL("user32", use_last_error=True)
WINDOW_TITLE = "Gothic 3 – Mapa"

HWND_TOPMOST, HWND_NOTOPMOST = -1, -2
SWP_NOMOVE, SWP_NOSIZE, SWP_NOACTIVATE, SWP_SHOWWINDOW = 0x2, 0x1, 0x10, 0x40
SW_HIDE, SW_SHOW, SW_RESTORE = 0, 5, 9
WM_HOTKEY = 0x0312
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x4000

user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
user32.GetForegroundWindow.restype = wt.HWND
EnumProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

DEFAULTS = {"skrot": "F10", "na_wierzchu": True, "gra_bez_ramki": True, "ukryj_kursor_w_grze": True}


def load_settings(base):
    fp = os.path.join(base, "ustawienia.json")
    cfg = dict(DEFAULTS)
    try:
        with open(fp, encoding="utf-8") as f:
            loaded = json.load(f)
        cfg.update(loaded)
        if set(DEFAULTS) - set(loaded):
            with open(fp, "w", encoding="utf-8") as f:   # dopisz nowe opcje do pliku
                json.dump(cfg, f, ensure_ascii=False, indent=2)
    except FileNotFoundError:
        with open(fp, "w", encoding="utf-8") as f:
            json.dump(DEFAULTS, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    return cfg


def parse_hotkey(text):
    """'F10', 'Ctrl+M', 'Alt+Shift+F2' -> (modyfikatory, kod klawisza)"""
    mods, vk = 0, None
    for part in text.replace(" ", "").split("+"):
        p = part.upper()
        if p in ("CTRL", "CONTROL"): mods |= MOD_CONTROL
        elif p == "ALT": mods |= MOD_ALT
        elif p == "SHIFT": mods |= MOD_SHIFT
        elif p.startswith("F") and p[1:].isdigit() and 1 <= int(p[1:]) <= 24: vk = 0x6F + int(p[1:])
        elif len(p) == 1 and p.isalnum(): vk = ord(p)
        elif p.startswith("NUM") and p[3:].isdigit(): vk = 0x60 + int(p[3:])
        elif p in ("TAB",): vk = 0x09
        elif p in ("PAUSE",): vk = 0x13
        elif p in ("SCROLLLOCK",): vk = 0x91
    return mods, vk


def get_title(hwnd):
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def find_window():
    found = []

    def cb(hwnd, _):
        if get_title(hwnd).startswith(WINDOW_TITLE):
            cls = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(hwnd, cls, 64)
            if cls.value.startswith("Chrome_WidgetWin"):
                found.append(hwnd)
                return False
        return True

    user32.EnumWindows(EnumProc(cb), 0)
    return found[0] if found else None


def process_name(hwnd):
    """Nazwa pliku .exe procesu, do ktorego nalezy okno (np. 'adanos.exe')."""
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = wt.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            return os.path.basename(buf.value).lower()
        return ""
    finally:
        kernel32.CloseHandle(h)


def find_game_kind():
    """(okno gry, rodzaj): 'classic' = oryginalny Gothic3.exe, 'adanos' = Adanos Engine."""
    found = []

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):  # GW_OWNER: pomin okna dialogowe
            return True
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls, 64)
        if cls.value.startswith("Gothic3"):
            found.append((hwnd, "classic"))
            return False
        if (cls.value.startswith("Adanos") or cls.value.startswith("SDL")) and process_name(hwnd) == "adanos.exe":
            found.append((hwnd, "adanos"))
            return False
        return True

    user32.EnumWindows(EnumProc(cb), 0)
    return found[0] if found else (None, None)


def find_game():
    """Okno gry (Gothic3.exe albo Adanos), zeby oddac mu fokus po ukryciu mapy."""
    return find_game_kind()[0]


GWL_STYLE = -16
WS_CAPTION, WS_THICKFRAME, WS_SYSMENU = 0x00C00000, 0x00040000, 0x00080000
WS_MINIMIZEBOX, WS_MAXIMIZEBOX = 0x00020000, 0x00010000
SWP_FRAMECHANGED, SWP_NOZORDER = 0x20, 0x4
MONITOR_DEFAULTTONEAREST = 2
user32.GetWindowLongW.restype = ctypes.c_long
user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
user32.SetWindowLongW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_long]
user32.MonitorFromWindow.restype = wt.HMONITOR
user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


def make_borderless(hwnd):
    """Okno gry z ramka -> okno bez ramki na caly monitor (wyglada jak pelny ekran)."""
    style = user32.GetWindowLongW(hwnd, GWL_STYLE)
    if not style & WS_CAPTION:
        return False
    style &= ~(WS_CAPTION | WS_THICKFRAME | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX)
    user32.SetWindowLongW(hwnd, GWL_STYLE, style)
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST), ctypes.byref(mi))
    r = mi.rcMonitor
    user32.SetWindowPos(hwnd, None, r.left, r.top, r.right - r.left, r.bottom - r.top,
                        SWP_FRAMECHANGED | SWP_NOZORDER | SWP_NOACTIVATE)
    return True


kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
kernel32.CloseHandle.argtypes = [wt.HANDLE]
user32.GetWindow.restype = wt.HWND
user32.GetWindow.argtypes = [wt.HWND, wt.UINT]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.c_void_p]
user32.CreateCursor.restype = wt.HANDLE
user32.CreateCursor.argtypes = [wt.HINSTANCE, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
user32.SetSystemCursor.argtypes = [wt.HANDLE, wt.DWORD]
user32.SystemParametersInfoW.argtypes = [wt.UINT, wt.UINT, ctypes.c_void_p, wt.UINT]
user32.GetAsyncKeyState.restype = ctypes.c_short


def force_foreground(hwnd):
    """SetForegroundWindow z obejsciem blokady, gdy na pierwszym planie jest gra."""
    fg = user32.GetForegroundWindow()
    me = kernel32.GetCurrentThreadId()
    other = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    attached = bool(other and other != me and user32.AttachThreadInput(me, other, True))
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(me, other, False)


# Kursory systemowe podmieniane na przezroczyste, gdy gra ma fokus.
CURSOR_IDS = (32512, 32513, 32514, 32515, 32516, 32642, 32643, 32644, 32645, 32646, 32648, 32649, 32650)
SPI_SETCURSORS = 0x57
_AND = (ctypes.c_ubyte * 128)(*([0xFF] * 128))
_XOR = (ctypes.c_ubyte * 128)()


def set_cursor_hidden(hidden):
    if hidden:
        for cid in CURSOR_IDS:
            c = user32.CreateCursor(None, 0, 0, 32, 32, _AND, _XOR)
            if c:
                user32.SetSystemCursor(c, cid)   # system przejmuje uchwyt
    else:
        user32.SystemParametersInfoW(SPI_SETCURSORS, 0, None, 0)   # przywraca kursory z ustawien Windows


LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nakladka.log")


def log(msg):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%H:%M:%S ") + msg + "\n")
    except Exception:
        pass


class Overlay:
    def __init__(self, base):
        self.cfg = load_settings(base)
        self.hwnd = None
        self.prev = None          # okno (gra), ktore mialo fokus przed pokazaniem mapy
        self.seen = False         # czy okno mapy juz sie pojawilo
        self.last_seen = time.time()
        self.game = None
        self.game_kind = None
        self.cursor_hidden = False

    def window(self):
        h = self.hwnd
        if h and user32.IsWindow(h) and get_title(h).startswith(WINDOW_TITLE):
            return h
        self.hwnd = find_window()
        return self.hwnd

    def set_topmost(self, h):
        if self.cfg.get("na_wierzchu", True):
            user32.SetWindowPos(h, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)

    def toggle(self):
        h = self.window()
        if not h:
            return
        visible = user32.IsWindowVisible(h) and not user32.IsIconic(h)
        if visible and user32.GetForegroundWindow() == h:
            user32.ShowWindow(h, SW_HIDE)
            back = self.prev if self.prev and user32.IsWindow(self.prev) else find_game()
            if back:
                user32.SetForegroundWindow(back)
        else:
            fg = user32.GetForegroundWindow()
            if fg and fg != h:
                self.prev = fg
            user32.ShowWindow(h, SW_RESTORE if user32.IsIconic(h) else SW_SHOW)
            self.set_topmost(h)
            force_foreground(h)

    def key_loop(self):
        # Gra czyta klawiature przez DirectInput, wiec systemowy skrot (RegisterHotKey)
        # do nas nie dociera. Zamiast tego co 20 ms sprawdzamy stan klawisza.
        mods, vk = parse_hotkey(str(self.cfg.get("skrot", "F10")))
        if vk is None:
            log("bledny skrot: %r" % self.cfg.get("skrot"))
            return
        need = [(MOD_CONTROL, 0x11), (MOD_ALT, 0x12), (MOD_SHIFT, 0x10)]
        was_down = False
        tick = 0
        while True:
            down = bool(user32.GetAsyncKeyState(vk) & 0x8000)
            if down and not was_down:
                if all(bool(user32.GetAsyncKeyState(k) & 0x8000) == bool(mods & m) for m, k in need):
                    log("skrot wcisniety, aktywne okno: %r" % get_title(user32.GetForegroundWindow()))
                    try:
                        self.toggle()
                    except Exception as e:
                        log("blad toggle: %s" % e)
            was_down = down
            tick += 1
            if tick % 5 == 0:
                try:
                    self.update_cursor()
                except Exception as e:
                    log("blad kursora: %s" % e)
            time.sleep(0.02)

    def update_cursor(self):
        # Ukryj windowsowy kursor, gdy gramy (gra na pierwszym planie), pokaz w pozostalych przypadkach.
        if not self.cfg.get("ukryj_kursor_w_grze", True):
            return
        if not (self.game and user32.IsWindow(self.game)):
            self.game, self.game_kind = find_game_kind()
        g = self.game
        # Adanos sam chowa kursor; podmieniamy kursory tylko dla oryginalnego Gothic3.exe w oknie
        want = bool(g) and self.game_kind == "classic" and user32.GetForegroundWindow() == g
        if want != self.cursor_hidden:
            set_cursor_hidden(want)
            self.cursor_hidden = want

    def watch_loop(self):
        # pilnuje "na wierzchu" i zapamietuje, czy okno mapy jeszcze istnieje
        while True:
            h = self.window()
            if h:
                self.seen = True
                self.last_seen = time.time()
                if user32.IsWindowVisible(h):
                    self.set_topmost(h)
            if self.cfg.get("gra_bez_ramki", True):
                g, kind = find_game_kind()
                if g and kind == "classic":   # Adanos ma wlasne tryby wyswietlania
                    try:
                        make_borderless(g)
                    except Exception:
                        pass
            time.sleep(1)

    def window_gone_for(self):
        return time.time() - self.last_seen if self.seen else 0

    def stop(self):
        if self.cursor_hidden:
            set_cursor_hidden(False)
            self.cursor_hidden = False

    def start(self):
        set_cursor_hidden(False)   # na wypadek, gdyby poprzednie uruchomienie zostawilo ukryty kursor
        atexit.register(self.stop)
        threading.Thread(target=self.key_loop, daemon=True).start()
        threading.Thread(target=self.watch_loop, daemon=True).start()
