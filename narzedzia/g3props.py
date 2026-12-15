# Wypisuje proste wlasciwosci (liczby, bool, enumy, stringi) z szablonu Gothic 3 (.tple). Tylko odczyt.
#   py g3props.py <fragment nazwy pliku szablonu> [...]
import re, struct, sys, os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import g3pak

D = os.path.join(os.environ.get("GOTHIC3_DIR", r"C:\Program Files (x86)\Steam\steamapps\common\Gothic 3"), "Data")


def strings(d):
    off = struct.unpack_from("<I", d, 10)[0]
    o = off + 5
    n = struct.unpack_from("<I", d, o)[0]; o += 4
    S = []
    for _ in range(n):
        l = struct.unpack_from("<H", d, o)[0]; o += 2
        S.append(d[o:o + l].decode("latin-1")); o += l
    return S, off


TYPES = ("float", "long", "int", "bool", "short", "unsigned long", "bCString", "char")


def props(d):
    S, end = strings(d)
    out = []
    i = 14
    while i < end - 10:
        a, b, ver, size = struct.unpack_from("<HHHI", d, i)
        if a < len(S) and b < len(S) and ver == 30 and size < 4096 and                 (S[b] in TYPES or S[b].startswith("bTPropertyContainer<enum")):
            t, val, v = S[b], d[i + 10:i + 10 + size], None
            if t == "float" and size == 4:
                v = round(struct.unpack("<f", val)[0], 4)
            elif t in ("long", "int", "unsigned long") and size == 4:
                v = struct.unpack("<i", val)[0]
            elif t == "short" and size == 2:
                v = struct.unpack("<h", val)[0]
            elif t == "bool" and size == 1:
                v = bool(val[0])
            elif t.startswith("bTPropertyContainer<enum") and size >= 4:
                v = struct.unpack_from("<I", val, size - 4)[0]
            elif t == "bCString" and size == 2:
                v = S[struct.unpack("<H", val)[0]]
            out.append((S[a], t, v))
            i += 10 + size
        else:
            i += 1
    return out


if __name__ == "__main__":
    paks = [g3pak.Pak(os.path.join(D, n)) for n in ("Templates.pak", "Templates.p00")]
    for frag in sys.argv[1:]:
        for pk in paks:
            for k in pk.files:
                if frag.lower() in k:
                    print("=== %s (%s)" % (k, os.path.basename(pk.f.name)))
                    for name, t, v in props(pk.read(k)):
                        if v is not None and v != "" and v is not False:
                            print("   %-34s %-28s %s" % (name, t[:28], v))
