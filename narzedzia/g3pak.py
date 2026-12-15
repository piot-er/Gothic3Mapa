# Czytnik archiwow Gothic 3 (.pak/.p00/.p01, format G3V0). Tylko odczyt.
import struct, zlib


class Pak:
    def __init__(self, path):
        self.f = open(path, "rb")
        h = struct.unpack("<IIIIIIQQQ", self.f.read(48))
        self.compression = h[4]
        self.f.seek(h[7])
        self.files = {}
        self.sources = {}
        self._dir("")

    def _u32(self):
        return struct.unpack("<I", self.f.read(4))[0]

    def _name(self):
        n = self._u32()
        if not n:
            return ""
        s = self.f.read(n).decode("latin-1")
        self.f.read(1)
        return s

    def _dir(self, _):
        self.f.read(24 + 8)
        self._u32()  # atrybuty
        self._name()
        for _ in range(self._u32()):
            self._dir(None)
        for _ in range(self._u32()):
            self.f.read(24 + 8)
            self._u32()
            off, csize, usize = struct.unpack("<QQQ", self.f.read(24))
            self._u32()  # szyfrowanie
            comp = self._u32()
            name = self._name()
            src = self._name()  # sciezka zrodlowa
            self.files[name.lower()] = (name, off, csize, usize, comp)
            self.sources[name.lower()] = src

    def read(self, key):
        name, off, csize, usize, comp = self.files[key.lower()]
        pos = self.f.tell()
        self.f.seek(off)
        d = self.f.read(csize)
        self.f.seek(pos)
        if comp and csize != usize:
            d = zlib.decompress(d)
        return d


def layered(paths):
    """Pliki z kilku warstw (pak, p00, p01...): pozniejsza nadpisuje wczesniejsza."""
    out = {}
    for p in paths:
        try:
            pk = Pak(p)
        except FileNotFoundError:
            continue
        for k in pk.files:
            out[k] = pk
    return out
