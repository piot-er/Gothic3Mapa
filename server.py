# Gothic 3 - Interaktywna mapa: lokalny serwer (tylko 127.0.0.1)
import http.server, json, os, sys, threading, time, shutil, socketserver

PORT = 47333
BASE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(BASE, "web")
DATA = os.path.join(BASE, "dane.json")
BACKUPS = os.path.join(BASE, "kopie")
MAP_EXT = (".jpg", ".jpeg", ".png", ".webp")

last_ping = [time.time()]


def find_map():
    for name in sorted(os.listdir(BASE)):
        if name.lower().startswith("mapa") and name.lower().endswith(MAP_EXT):
            return name
    return None


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=WEB, **kw)

    def log_message(self, *a):
        pass

    def end_headers(self):
        # pliki aplikacji zawsze sprawdzane na nowo (inaczej okno potrafi trzymac stare dane mapy)
        if not self.path.startswith("/api/") and not self.path.startswith(("/screens/", "/mapy/")):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/api/ping":
            last_ping[0] = time.time()
            return self.send_json({"ok": True})
        if p == "/api/data":
            if os.path.exists(DATA):
                with open(DATA, encoding="utf-8") as f:
                    return self.send_json(json.load(f))
            return self.send_json(None)
        if p == "/api/pozycja":
            try:
                import pozycja
                return self.send_json(pozycja.get_position())
            except Exception as e:
                return self.send_json({"ok": False, "powod": "blad: %s" % e})
        if p == "/api/mapinfo":
            return self.send_json({"map": find_map()})
        if p == "/mapimage":
            name = find_map()
            if not name:
                self.send_error(404)
                return
            fp = os.path.join(BASE, name)
            ext = name.lower().rsplit(".", 1)[-1]
            ctype = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}[ext]
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(os.path.getsize(fp)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            with open(fp, "rb") as f:
                shutil.copyfileobj(f, self.wfile)
            return
        return super().do_GET()

    def do_POST(self):
        p = self.path.split("?")[0]
        n = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(n)
        if p == "/api/data":
            obj = json.loads(raw.decode("utf-8"))
            tmp = DATA + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False, indent=1)
            os.replace(tmp, DATA)
            # jedna kopia zapasowa dziennie
            os.makedirs(BACKUPS, exist_ok=True)
            bk = os.path.join(BACKUPS, "dane-" + time.strftime("%Y-%m-%d") + ".json")
            shutil.copyfile(DATA, bk)
            return self.send_json({"ok": True})
        if p == "/api/map":
            ext = "." + (self.headers.get("X-Ext", "png").lower().strip(".") or "png")
            if ext not in MAP_EXT:
                return self.send_json({"ok": False, "error": "zly format"}, 400)
            for name in os.listdir(BASE):
                if name.lower().startswith("mapa") and name.lower().endswith(MAP_EXT):
                    os.remove(os.path.join(BASE, name))
            with open(os.path.join(BASE, "mapa" + ext), "wb") as f:
                f.write(raw)
            return self.send_json({"ok": True})
        self.send_error(404)


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


def watchdog(srv, overlay=None):
    # zamknij serwer, gdy okno mapy jest zamkniete.
    # Ukryte okno (skrot klawiszowy) moze rzadko pingowac, wiec gdy jest nakladka,
    # sprawdzamy po prostu, czy okno mapy wciaz istnieje.
    while True:
        time.sleep(5)
        if overlay is not None and overlay.seen:
            if overlay.window_gone_for() > 10:
                break
        elif time.time() - last_ping[0] > 20:
            break
    srv.shutdown()


if __name__ == "__main__":
    try:
        srv = Server(("127.0.0.1", PORT), H)
    except OSError:
        sys.exit(0)  # juz dziala
    last_ping[0] = time.time() + 40  # czas na uruchomienie okna
    overlay = None
    if os.name == "nt":
        try:
            import overlay as _ov
            overlay = _ov.Overlay(BASE)
            overlay.start()
        except Exception:
            overlay = None
    threading.Thread(target=watchdog, args=(srv, overlay), daemon=True).start()
    try:
        srv.serve_forever()
    finally:
        if overlay is not None:
            overlay.stop()   # zawsze przywroc kursor myszy
