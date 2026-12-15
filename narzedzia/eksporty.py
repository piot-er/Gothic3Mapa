# Wypisuje eksportowane symbole z DLL (PE32) pasujace do wzorca. Uzycie: python eksporty.py plik.dll wzorzec
import struct, sys, re


def exports(path):
    d = open(path, "rb").read()
    pe = struct.unpack_from("<I", d, 0x3C)[0]
    nsec = struct.unpack_from("<H", d, pe + 6)[0]
    optsz = struct.unpack_from("<H", d, pe + 20)[0]
    opt = pe + 24
    exp_rva = struct.unpack_from("<I", d, opt + 96)[0]
    secs = []
    for i in range(nsec):
        o = opt + optsz + i * 40
        va, vsz, raw = struct.unpack_from("<I", d, o + 12)[0], struct.unpack_from("<I", d, o + 8)[0], struct.unpack_from("<I", d, o + 20)[0]
        secs.append((va, max(vsz, struct.unpack_from("<I", d, o + 16)[0]), raw))

    def off(rva):
        for va, sz, raw in secs:
            if va <= rva < va + sz:
                return rva - va + raw
        raise ValueError(rva)

    e = off(exp_rva)
    nfun, nnames, afun, anames, aord = struct.unpack_from("<IIIII", d, e + 20)
    out = []
    for i in range(nnames):
        nrva = struct.unpack_from("<I", d, off(anames) + 4 * i)[0]
        no = off(nrva)
        name = d[no:d.index(b"\0", no)].decode("latin1")
        ordi = struct.unpack_from("<H", d, off(aord) + 2 * i)[0]
        frva = struct.unpack_from("<I", d, off(afun) + 4 * ordi)[0]
        out.append((name, frva))
    return out


if __name__ == "__main__":
    pat = re.compile(sys.argv[2], re.I)
    for n, r in exports(sys.argv[1]):
        if pat.search(n):
            print(hex(r), n)
