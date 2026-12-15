# Gothic 3 interactive map + live overlay (works with Adanos)

A small desktop map for Gothic 3: tick off herbs, chests, tablets and other collectibles,
add your own markers, and see the hero's live position and heading on the map while you play.
It runs next to the game as an always-on-top window that you toggle with **F10**.

It supports both **Adanos 1.2.0** (`adanos.exe`) and the original `Gothic3.exe` (CP 1.75).
It never writes to the game's memory or files. It only reads the camera position.

This was put together by a player for personal use and is shared here in case it is useful
for Adanos. You are free to use, change or integrate any of this code in any way you like. The
map data has its own licence (see [Credits](#credits)).

The user interface is in Polish, because the player who made it is Polish. The marker names come
from RumoOr's Polish data set. See *Data* below to build it from another language.

## Requirements

- Windows 10/11
- Python 3.8+ on `PATH` (only the standard library; `pythonw.exe` is used to hide the console)
- Microsoft Edge (used in `--app` mode as the map window)

## Running

Double-click **`Gothic3Mapa.vbs`**. It starts `server.py`, a local HTTP server on
`127.0.0.1:47333` that serves the map and talks to the game, and then opens the map window.
The server stops when you close the window.

- **F10** shows or hides the map over the game. The key is set as `"skrot"` in `ustawienia.json`
  and accepts values such as `"Ctrl+M"`.
- **🎯** in the map window turns on following the hero.
- **Left click** on a marker shows its details and a screenshot.
- **Right click** on a marker marks it as found.
- **Right click** on the map adds your own marker.

Progress is saved in `dane.json`, with a daily backup in `kopie/`. Both appear after the first change.

## How the live position works with Adanos

`pozycja.py` (class `AdanosReader`) opens `adanos.exe` with read and query rights only
(`PROCESS_VM_READ | PROCESS_QUERY_INFORMATION`, plus `THREAD_QUERY_INFORMATION` to find thread stacks).

Adanos keeps positions in metres relative to a floating origin. On the main thread's stack, Adanos
1.2.0 keeps two adjacent records:

| Stack base minus | Layout | Meaning |
|---|---|---|
| `0x9720` | `float3 origin_cm`, `float3 camera_m` | world origin (in original-game centimetres), then the camera position in metres |
| `0x1D640` | `float3 camera_m`, `float3 forward` | the same camera position, then the unit forward vector |

The position in original Gothic 3 world coordinates (cm) is `origin_cm + camera_m * 100`. The axes
are the same as the original: x points east, z points north and y points up. With these, the
markers from the original world data line up exactly.

The stack base comes from each thread's TEB. If these offsets stop matching (for example after an
Adanos update), the reader searches all thread stacks for the
`[origin][camera] … [camera][unit vector]` pattern, which takes about 3 s, and then carries on.

`narzedzia/adanos_szukaj.py` and `narzedzia/adanos_watki.py` are the tools used to find these
records. You search for the `CAMERA` values from the `hud full` overlay, then check which thread
stacks the hits are on.

### If you ever want to make this trivial

All of the above is guesswork that an update can break. A tiny official hook would make tools like
this robust. Two examples:

- `--position-file <path>`, which writes `{"x":…, "y":…, "z":…, "yaw":…}` a few times a second;
- a named shared-memory block with the hero's world position and yaw.

## Files

```
Gothic3Mapa.vbs     launcher (server + Edge app window)
server.py           local HTTP server: static files, /api/data (progress), /api/pozycja (live position)
overlay.py          finds the map and game windows, F10 polling (GetAsyncKeyState, since DirectInput
                    swallows RegisterHotKey), keeps the map topmost; for Gothic3.exe it also removes
                    the window frame and hides the Windows cursor
pozycja.py          read-only position readers: AdanosReader (adanos.exe) and PlayerReader (Gothic3.exe)
ustawienia.json     settings: skrot = hotkey, na_wierzchu = topmost, gra_bez_ramki / ukryj_kursor_w_grze
                    (both only for Gothic3.exe)
web/index.html      the whole map UI (vanilla JS, no dependencies)
web/dane/           marker data (g3data.json) and the RumoOr licence
web/mapy/           world and Al Shedim map images (colour and sepia)
web/ikony/, web/screens/   marker icons and location screenshots
narzedzia/          tools:
  konwertuj.js      converts RumoOr's data_*.js into web/dane/g3data.json
  alshedim.py       adds the 32 Al Shedim collectibles (urns, tankards, tablets, figurines, scrolls) read
                    directly from the game's .pak files; they are missing from RumoOr's data
  g3pak.py          reader for Gothic 3 .pak/.p00 archives (G3V0)
  g3props.py        dumps simple properties from .tple templates
  adanos_*.py       memory search tools described above
```

The tools that read game files look for the game in `GOTHIC3_DIR`, or take the folder as an argument.

## Credits

- Map images, marker data, icons and screenshots come from
  [RumoOr/Gothic-3-Interactive-Map](https://github.com/RumoOr/Gothic-3-Interactive-Map) under the
  BSD 2-Clause licence (`web/dane/LICENSE-RumoOr.txt`).
- The Al Shedim collectibles were extracted from the player's own copy of Gothic 3.
- Gothic and Gothic 3 are trademarks of their respective owners.
- This package contains no Adanos files and does not modify Adanos.

---

**PL:** Mapa Gothic 3 z nakładką na grę (F10) i strzałką z pozycją bohatera na żywo. Działa z
Adanos 1.2.0 i z oryginalnym Gothic3.exe. Pozycję tylko odczytuje z pamięci gry i nic w grze nie
zmienia. Uruchamia się przez `Gothic3Mapa.vbs` i wymaga Pythona 3 oraz Edge.
