# Wypisuje bajty funkcji o danym RVA z pliku PE: python bajty.py plik.dll rva [ile]
import struct, sys
d = open(sys.argv[1], "rb").read(); rva = int(sys.argv[2], 16); n = int(sys.argv[3]) if len(sys.argv) > 3 else 48
pe = struct.unpack_from("<I", d, 0x3C)[0]; nsec = struct.unpack_from("<H", d, pe+6)[0]; optsz = struct.unpack_from("<H", d, pe+20)[0]
base = struct.unpack_from("<I", d, pe+24+28)[0]
for i in range(nsec):
    o = pe+24+optsz+i*40; va, vsz, rsz, raw = struct.unpack_from("<IIII", d, o+12-4+4)[0:4] if False else (struct.unpack_from("<I", d, o+12)[0], struct.unpack_from("<I", d, o+8)[0], struct.unpack_from("<I", d, o+16)[0], struct.unpack_from("<I", d, o+20)[0])
    if va <= rva < va+max(vsz, rsz):
        off = rva-va+raw; print("imagebase", hex(base)); print(d[off:off+n].hex(" ")); break
