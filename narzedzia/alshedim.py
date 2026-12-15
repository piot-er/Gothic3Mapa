# Dodaje do web/dane/g3data.json znajdzki z Al Shedim (urny, dzbany, tablice, figurki, zwoje),
# wyciagniete prosto z plikow gry (tylko odczyt). Mozna uruchamiac wielokrotnie.
#   py narzedzia\alshedim.py ["<folder Gothic 3>"]   (albo zmienna srodowiskowa GOTHIC3_DIR)
import json, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import g3pak

GAME = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("GOTHIC3_DIR", r"C:\Program Files (x86)\Steam\steamapps\common\Gothic 3")
DATA = os.path.join(GAME, "Data")
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "dane", "g3data.json")
ENTFILE = "g3_world_01/sysdyn_{9a103cc2-4190-4db3-9618-0419e5445aad}/sysdyn_{9a103cc2-4190-4db3-9618-0419e5445aad}.lrentdat"
POS_OFF = 111  # od GUID-u szablonu do pozycji (x, y, z) w zapisie encji
LAT, LNG = (-178000, -138000), (-62000, -22000)  # granice mapy Al Shedim

KINDS = [  # (szablon, id kategorii, nazwa kategorii, nazwa pojedyncza, emoji, ile wg questa)
    ("deadkeeper", "as_urna", "Urny strażników umarłych", "Urna strażników umarłych", "⚱️", 10),
    ("healer", "as_dzban", "Dzbany uzdrowicieli", "Dzban uzdrowicieli", "🏺", 5),
    ("priest", "as_tablica", "Tablice kapłanów", "Kamienna tablica kapłanów", "🪨", 7),
    ("warrior", "as_figurka", "Figurki wojowników", "Figurka wojowników", "🗿", 7),
    ("wise", "as_zwoj", "Zwoje badaczy", "Zwój badaczy", "📜", 3),
]
GROUP = "Al Shedim – znajdźki"


def template_guid(tpl, kind):
    d = tpl.read("items/items/items_story/artefacts_story_it_alshedim_%s_01.tple" % kind)
    i = d.find(b"\x3e\x00\x00\x00", 0x150)
    return d[i + 4:i + 20]


def main():
    tpl = g3pak.Pak(os.path.join(DATA, "Templates.pak"))
    ent = g3pak.Pak(os.path.join(DATA, "Projects_compiled.pak")).read(ENTFILE)
    base = json.load(open(OUT, encoding="utf-8"))
    base["categories"] = [c for c in base["categories"] if not c["id"].startswith("as_")]
    base["markers"] = [m for m in base["markers"] if not m["cat"].startswith("as_")]
    for kind, cid, cname, single, emoji, expected in KINDS:
        g = template_guid(tpl, kind)
        pts, i = [], ent.find(g)
        while i >= 0:
            x, y, z = struct.unpack_from("<fff", ent, i + POS_OFF)
            if not (LNG[0] - 5000 <= x <= LNG[1] + 5000 and LAT[0] - 5000 <= z <= LAT[1] + 5000):
                raise SystemExit("%s: pozycja poza Al Shedim (%r) - zmienil sie format?" % (kind, (x, y, z)))
            pts.append((x, y, z))
            i = ent.find(g, i + 16)
        if len(pts) != expected:
            print("UWAGA: %s - znaleziono %d, quest mowi o %d" % (kind, len(pts), expected))
        pts.sort(key=lambda p: (-p[2], p[0]))  # od polnocy
        base["categories"].append({"id": cid, "name": cname, "group": GROUP, "color": "#c9a227",
                                   "icon": None, "emoji": emoji, "on": True, "onMap": "alshedim"})
        for n, (x, y, z) in enumerate(pts, 1):
            base["markers"].append({
                "id": "alshedim:%s_%d_%d" % (cid, round(x), round(z)), "map": "alshedim",
                "x": round(min(1, max(0, (x - LNG[0]) / (LNG[1] - LNG[0]))), 6),
                "y": round(min(1, max(0, (LAT[1] - z) / (LAT[1] - LAT[0]))), 6),
                "cat": cid, "name": "%s #%d" % (single, n),
                "note": "Wysokość w grze: %d (pomaga, gdy budynek ma kilka poziomów)." % round(y)})
        print("%-11s %d szt." % (kind, len(pts)))
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(base, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, OUT)


if __name__ == "__main__":
    main()
