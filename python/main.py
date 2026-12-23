import asyncio
import json
import queue
import random
import threading
import time
from functools import lru_cache
from pathlib import Path

from arduino.app_utils import App, Bridge, Logger
from arduino.app_bricks.web_ui import WebUI
from arduino.app_bricks.keyword_spotting import KeywordSpotting
from fastapi.responses import StreamingResponse

import animations as anim
import songs

logger = Logger("christmas-tree")
ui = WebUI()

POSITIONS = len(anim.SLOTS)  # 15 matrices: 1 is at the bottom, 15 the top
DEFAULT_ADDRESS = 0x39  # every new Modulino LED Matrix leaves the factory with this one
MATRIX, BUZZER, BUTTONS = 0x72, 0x3C, 0x7C  # pinstrap byte of each Modulino type
KINDS = (MATRIX, BUZZER, BUTTONS)
KEYWORD = "hey_arduino"
VOICE_ACTIONS = ("surprise", "next", "song", "lights")
SURPRISE_SEC = 18  # one ride of Santa from number 1 to number 15


def home_address(pos: int) -> int:
    # Position 1 -> 0x51 ... position 15 -> 0x5F, so the last hex digit is the position
    return 0x51 + pos


# ------------------------------------------------------------------ settings

SETTINGS_FILE = Path(__file__).resolve().parent.parent / "data" / "settings.json"
settings = {
    "on": True,
    "show": "mix",  # "mix" (each position its own), "tile:<key>" or "scene:<key>"
    "mix": list(anim.TILES)[:POSITIONS],
    "auto": False,  # change show every auto_sec seconds
    "auto_sec": 20,
    "speed": 100,  # percent
    "greeting": anim.greeting["text"],
    "addresses": [home_address(i) for i in range(POSITIONS)],
    "flipped": [False] * POSITIONS,
    "numbered": [False] * POSITIONS,  # numbers already given in the set-up
    "first_side": "left",  # side of the tree where number 1 is
    "song": next(iter(songs.SONGS)),
    "listening": True,
    "confidence": 80,
    "voice_action": "surprise",
    "voice_song": "",  # song for "Hey Arduino"; empty = a random one
    "voice_santa": True,  # Santa's ride first, or straight to one animation each
}
lock = threading.RLock()  # guards settings and live


def load_settings():
    try:
        saved = json.loads(SETTINGS_FILE.read_text())
    except FileNotFoundError:
        return
    except Exception as e:
        logger.warning(f"Could not read {SETTINGS_FILE}: {e}")
        return
    settings.update({k: v for k, v in saved.items() if k in settings and type(v) is type(settings[k])})
    for key in ("mix", "addresses", "flipped", "numbered"):
        if len(settings[key]) != POSITIONS:
            settings[key] = saved_defaults[key]
    settings["mix"] = [k if k in anim.TILES else "tree" for k in settings["mix"]]
    if not valid_show(settings["show"]):
        settings["show"] = "mix"
    if settings["song"] not in songs.names():
        settings["song"] = saved_defaults["song"]
    if settings["voice_song"] not in songs.names():
        settings["voice_song"] = ""


def save_settings() -> bool:
    try:
        SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = SETTINGS_FILE.with_suffix(".tmp")
        with lock:
            tmp.write_text(json.dumps(settings, indent=2))
            tmp.replace(SETTINGS_FILE)
        return True
    except Exception as e:
        logger.warning(f"Could not write {SETTINGS_FILE}: {e}")
        return False


def valid_show(show: str) -> bool:
    kind, _, key = show.partition(":")
    return show == "mix" or (kind == "tile" and key in anim.TILES) or (kind == "scene" and key in anim.SCENES)


SONGS_FILE = SETTINGS_FILE.with_name("my_songs.json")
try:
    songs.imported.update(json.loads(SONGS_FILE.read_text()))
except FileNotFoundError:
    pass
except Exception as e:
    logger.warning(f"Could not read {SONGS_FILE}: {e}")

saved_defaults = json.loads(json.dumps(settings))
load_settings()
anim.greeting["text"] = settings["greeting"]
anim.number_one_on(settings["first_side"])

SHOWS = ["mix"] + [f"scene:{k}" for k in anim.SCENES] + [f"tile:{k}" for k in anim.TILES]

# ---------------------------------------------------------------- live state

live = {
    "devices": {},  # address -> pinstrap, from the last scan
    "bridge": False,
    "song_end": 0.0,
    "playing": None,  # song key while the buzzer plays
    "override": None,  # (show, until): a temporary show, e.g. after "Hey Arduino"
    "numbers": False,  # show each matrix's position number instead of the animation
    "identify": {},  # address -> time until which it blinks its number
    "numbering": False,  # set-up: matrices are connected one at a time to get a number
    "given": None,  # number given to the matrix that is connected now
    "scan_at": 0.0,  # when to look for new Modulinos again
    "heard": 0,  # how many times the keyword was heard
    "frame": "0" * (POSITIONS * 24),  # what the tree shows, for the web page
    "next_auto": time.monotonic() + settings["auto_sec"],
}


def call(method: str, *args):
    try:
        result = Bridge.call(method, *args, timeout=5)
        live["bridge"] = True
        return result
    except Exception as e:
        live["bridge"] = False
        logger.warning(f"{method} failed: {e}")
        return None


def matrices() -> list:
    return sorted(a for a, kind in live["devices"].items() if kind == MATRIX)


bus_lock = threading.RLock()  # a scan must not overlap an address change
missed = set()  # addresses that did not answer the last scan


def scan() -> bool:
    with bus_lock:
        return read_bus()


def read_bus() -> bool:
    raw = call("scan")
    if raw is None:
        return False
    found = {int(a): int(p) for a, p in (item.split(":") for item in raw.split(",") if item)}
    # A busy module can miss one scan: believe it is gone only the second time
    for a, kind in live["devices"].items():
        if found.get(a, 0) not in KINDS and a not in missed:
            found[a] = kind
            missed.add(a)
            live["scan_at"] = min(live["scan_at"], time.monotonic() + 0.4)
        else:
            missed.discard(a)
    if found != live["devices"]:
        names = {MATRIX: "matrix", BUZZER: "buzzer", BUTTONS: "buttons"}
        logger.info("On the bus: " + (", ".join(f"0x{a:02X} {names.get(p, f'unknown ({p:#x})')}" for a, p in found.items()) or "nothing"))
    with lock:
        live["devices"] = found
    return True


# ------------------------------------------------------------------ drawing


def current_show() -> str:
    override = live["override"]
    if override and time.monotonic() < override[1]:
        return override[0]
    live["override"] = None
    return settings["show"]


def draw(t: int) -> list:
    """One canvas cut-out (12 column bytes) per position."""
    if live["numbers"] or live["numbering"]:
        out = [anim.number(pos + 1) for pos in range(POSITIONS)]
    elif not settings["on"] and not live["override"]:
        out = [anim.Canvas(anim.TILE_W, anim.TILE_H)] * POSITIONS
    else:
        show = current_show()
        kind, _, key = show.partition(":")
        if kind == "scene":
            c = anim.render_scene(key, t)
            return [c.columns(x, y, settings["flipped"][i]) for i, (x, y) in enumerate(anim.SLOTS)]
        keys = settings["mix"] if show == "mix" else [key] * POSITIONS
        # Positions playing the same animation run in step by row, with their own randomness
        out = [anim.render_tile(k, t, pos) for pos, k in enumerate(keys)]
    return [c.columns(flip=settings["flipped"][i]) for i, c in enumerate(out)]


def upright(cols: bytes, flipped: bool) -> bytes:
    return bytes(int(f"{b:08b}"[::-1], 2) for b in reversed(cols)) if flipped else cols


def engine():
    """Draws the tree at FPS and sends the matrices whose picture changed."""
    sent, resend_at, t, show = {}, 0.0, 0.0, None
    period = 1 / anim.FPS
    tick = time.monotonic()
    while True:
        try:
            now = time.monotonic()
            if live["playing"] and now > live["song_end"]:
                live["playing"] = None  # the sketch restarted or its message was lost
            # Searching the bus takes a while and would hold up the melody
            if now >= live["scan_at"] and (not live["playing"] or live["numbering"]):  # notice matrices plugged in or removed
                live["scan_at"] = now + (0.6 if live["numbering"] else 10 if live["bridge"] else 1.5)
                scan()
                if live["numbering"] and len(matrices()) != 1:
                    live["given"] = None  # unplugged: the next one is a different matrix
            if settings["auto"] and settings["on"] and now >= live["next_auto"]:
                step_show(1)
            if now >= resend_at:  # refresh everything now and then, e.g. after a loose cable
                sent.clear()
                resend_at = now + 3

            with lock:
                if show != current_show():  # every animation starts from its beginning
                    show, t = current_show(), 0.0
                frames = draw(int(t))
                addresses = list(settings["addresses"])
                flips = list(settings["flipped"])
                present = set(matrices())
            live["frame"] = "".join(upright(f, flips[i]).hex() for i, f in enumerate(frames))
            out = {addresses[i]: f for i, f in enumerate(frames) if addresses[i] in present}
            for addr in present - set(out):  # not on the tree yet: show its address
                out[addr] = anim.number(0, f"{addr:02X}").columns()
            if live["numbering"]:  # its new number, or a blinking question mark
                given = live["given"]
                c = anim.number(given) if given else anim.number(0, "?" if int(now * 2) % 3 else " ")
                out = {addr: c.columns() for addr in present}
            for addr, until in list(live["identify"].items()):
                if now > until:
                    live["identify"].pop(addr, None)
                elif addr in out and int(now * 4) % 2:
                    out[addr] = b"\xff" * 12
                elif addr in out:
                    pos = addresses.index(addr) if addr in addresses else None
                    c = anim.number(pos + 1) if pos is not None else anim.number(0, f"{addr:02X}")
                    out[addr] = c.columns(flip=pos is not None and flips[pos])

            changed = [(a, f) for a, f in out.items() if sent.get(a) != f]
            for i in range(0, len(changed), 8):  # 8 matrices fit in one Bridge message
                part = changed[i : i + 8]
                missing = call("frame", "".join(f"{a:02x}{f.hex()}" for a, f in part))
                if missing is None:
                    break
                for n, (a, f) in enumerate(part):
                    if missing >> n & 1:
                        sent.pop(a, None)
                    else:
                        sent[a] = f
            t += settings["speed"] / 100
        except Exception as e:
            logger.exception(f"Drawing failed: {e}")
            time.sleep(1)
        tick = max(tick + period, time.monotonic())
        time.sleep(max(0.0, tick - time.monotonic()))


# ------------------------------------------------------------------- actions


def update_button_leds():
    if BUTTONS in live["devices"].values():
        call("button_leds", settings["auto"], live["playing"] is not None, settings["on"])


def set_show(show: str):
    if not valid_show(show):
        return {"ok": False, "error": "Unknown animation"}
    with lock:
        settings.update(show=show, on=True)
        live["numbers"] = False
        live["override"] = None
        live["next_auto"] = time.monotonic() + settings["auto_sec"]
    save_settings()
    return state()


def step_show(step: int):
    show = settings["show"]
    return set_show(SHOWS[(SHOWS.index(show) + step) % len(SHOWS)])


def set_lights(on: bool):
    settings["on"] = on
    live["numbers"] = False
    live["override"] = None
    save_settings()
    update_button_leds()
    return state()


def set_auto(on: bool, sec: int | None = None):
    settings["auto"] = on
    if sec is not None:
        settings["auto_sec"] = max(5, min(600, sec))
    live["next_auto"] = time.monotonic() + settings["auto_sec"]
    save_settings()
    update_button_leds()
    return state()


def play_song(song: str):
    if song not in songs.names():
        return {"ok": False, "error": "Unknown song"}
    settings["song"] = song
    save_settings()
    if BUZZER not in live["devices"].values():
        return {**state(), "ok": False, "error": "No Modulino Buzzer found"}
    for i, part in enumerate(songs.chunks(song)):
        if call("song_load", i == 0, part) is None:
            return {**state(), "ok": False, "error": "The board did not answer"}
    live["song_end"] = time.monotonic() + sum(ms for _, ms in songs.notes(song)) / 1000 + 3
    live["playing"] = song if call("song_play") else None
    update_button_leds()
    return {**state(), "ok": live["playing"] is not None}


def stop_song():
    call("song_stop")
    live["playing"] = None
    update_button_leds()
    return state()


def save_imported() -> bool:
    try:
        SONGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        SONGS_FILE.write_text(json.dumps(songs.imported, indent=2))
        return True
    except Exception as e:
        logger.warning(f"Could not write {SONGS_FILE}: {e}")
        return False


def import_song(rtttl: str, name: str = ""):
    try:
        own_name, _ = songs.parse_rtttl(rtttl)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    name = name.strip()[:40] or own_name
    songs.imported["my:" + name.lower()] = {"name": name, "rtttl": rtttl.strip()}
    return {"ok": save_imported(), "name": name}


def remove_song(song: str):
    if song not in songs.imported:
        return {"ok": False, "error": "Unknown song"}
    if live["playing"] == song:
        stop_song()
    del songs.imported[song]
    if settings["voice_song"] == song:
        settings["voice_song"] = ""
        save_settings()
    if settings["song"] == song:
        settings["song"] = saved_defaults["song"]
        save_settings()
    return {"ok": save_imported()}


def step_song():
    keys = list(songs.names())
    return play_song(keys[(keys.index(settings["song"]) + 1) % len(keys)])


def surprise(song: str = "", santa: bool = True):
    """Santa rides across the whole tree while a song plays (a random one if none is
    given). Afterwards the lights stay on, with a different animation on each matrix."""
    set_show("mix")
    if santa:
        live["override"] = ("scene:santa_ride", time.monotonic() + SURPRISE_SEC)
    play_song(song or random.choice([k for k in songs.names() if k != settings["song"]]))
    return state()


# Events from the sketch and the microphone are handled in their own thread: a
# Bridge handler may not call the Bridge, and the microphone must not wait.
events = queue.Queue()


def handle_events():
    while True:
        event, *args = events.get()
        try:
            if event == "song_done":
                logger.info(f"Song finished: {args[0]} notes lost, latest note {args[1]} ms late")
                live["playing"] = None
                update_button_leds()
            elif event == "button":
                button, held = args
                logger.info(f"Button {'ABC'[button]} {'held' if held else 'pressed'}")
                if button == 0:  # A: next animation, hold for the automatic show
                    set_auto(not settings["auto"]) if held else step_show(1)
                elif button == 1:  # B: play or stop, hold for the next song
                    step_song() if held else stop_song() if live["playing"] else play_song(settings["song"])
                elif button == 2:  # C: lights on or off, hold for Santa
                    surprise() if held else set_lights(not settings["on"])
            elif live["numbering"] and event == "voice":
                continue  # no surprises during the set-up
            elif event in ("voice", "voice_test"):
                if event == "voice":
                    if not settings["listening"]:
                        continue
                    live["heard"] += 1
                action = settings["voice_action"]
                logger.info(f"{'Heard Hey Arduino' if event == 'voice' else 'Voice test'}: {action}")
                if action == "surprise":
                    surprise(settings["voice_song"], settings["voice_santa"])
                elif action == "next":
                    step_show(1)
                elif action == "song":
                    set_show("mix")
                    stop_song() if live["playing"] else step_song()
                elif action == "lights":
                    set_lights(not settings["on"])
        except Exception as e:
            logger.exception(f"Event {event} failed: {e}")


# ------------------------------------------------------- addresses and set-up


def move_address(cur: int, new: int) -> str | None:
    """Gives the matrix at cur a new address; returns an error message or None."""
    with bus_lock:
        code = call("set_address", cur, new)
        if code == 0:
            with lock:
                devices = {a: kind for a, kind in live["devices"].items() if a != cur}
                live["devices"] = {**devices, new: MATRIX}
    if code:
        return {
            1: f"No matrix answered at 0x{cur:02X}",
            2: f"0x{new:02X} is already used by another Modulino",
            3: f"The matrix did not come back at 0x{new:02X}. Unplug it, plug it in again and rescan",
            4: "Choose an address between 0x08 and 0x77",
        }.get(code, f"Error {code}")
    if code is None:
        return "The board did not answer"
    logger.info(f"Matrix moved from 0x{cur:02X} to 0x{new:02X}")
    return None


def set_numbering(on: int):
    with lock:
        live["numbering"], live["given"] = bool(on), None
        live["numbers"] = not on  # afterwards, show the numbers to check the tree
        live["scan_at"] = 0.0
    return state()


def give_number(number: int):
    """The only matrix connected becomes this number, whatever its address was."""
    if not 1 <= number <= POSITIONS:
        return {"ok": False, "error": "Unknown number"}
    scan()
    present = matrices()
    if len(present) != 1:
        error = "Leave only one matrix connected" if present else "No matrix is connected"
        return {**state(), "ok": False, "error": error}
    target = home_address(number - 1)
    error = move_address(present[0], target)
    if error:
        return {**state(), "ok": False, "error": error}
    with lock:
        a = settings["addresses"]
        if target in a:  # another number was using this address: swap them
            a[a.index(target)] = a[number - 1]
        a[number - 1] = target
        if live["given"] and live["given"] != number:  # changed their mind
            settings["numbered"][live["given"] - 1] = False
        settings["numbered"][number - 1] = True
        settings["flipped"][number - 1] = False
    scan()
    live["given"] = number
    save_settings()
    return state()


def restart_numbering():
    settings["numbered"] = [False] * POSITIONS
    save_settings()
    return set_numbering(1)


def rescan():
    ok = scan()
    update_button_leds()
    return {**state(), "ok": ok, **({} if ok else {"error": "The board did not answer"})}


def set_address(cur: int, new: int):
    error = move_address(cur, new)
    if error:
        return {**state(), "ok": False, "error": error}
    with lock:
        # An address that belongs to a position puts the matrix there; any other
        # address leaves the matrix where it is
        if new not in settings["addresses"]:
            settings["addresses"] = [new if a == cur else a for a in settings["addresses"]]
    save_settings()
    scan()
    live["identify"][new] = time.monotonic() + 3
    return state()


def identify(addr: int):
    live["identify"][addr] = time.monotonic() + 4
    return {"ok": addr in matrices()}


def set_numbers(on: int):
    live["numbers"] = bool(on)
    return state()


def set_first_side(side: str):
    if side not in ("left", "right"):
        return {"ok": False, "error": "Choose left or right"}
    with lock:
        settings["first_side"] = side
        anim.number_one_on(side)
    save_settings()
    return state()


def set_flip(position: int, on: int):
    if not 1 <= position <= POSITIONS:
        return {"ok": False, "error": "Unknown position"}
    settings["flipped"][position - 1] = bool(on)
    save_settings()
    return state()


# ------------------------------------------------------------------ web page


def state():
    with lock:
        present = matrices()
        kinds = live["devices"].values()
        return {
            "ok": True,
            "bridge": live["bridge"],
            "buzzer": BUZZER in kinds,
            "buttons": BUTTONS in kinds,
            "matrices": present,
            "addresses": list(settings["addresses"]),
            "flipped": list(settings["flipped"]),
            "numbering": live["numbering"],
            "given": live["given"],
            "numbered": list(settings["numbered"]),
            "numbers": live["numbers"],
            "show": current_show(),
            "mix": list(settings["mix"]),
            "playing": live["playing"],
            "heard": live["heard"],
            **{k: settings[k] for k in ("first_side", "on", "auto", "auto_sec", "speed", "greeting", "song", "listening", "confidence", "voice_action", "voice_song", "voice_santa")},
        }


@lru_cache(maxsize=2)
def build_catalog(greeting: str, first_side: str) -> dict:
    """Names and a few seconds of frames of every animation, for the previews."""
    frames = 60
    return {
        "fps": anim.FPS,
        "tiles": {
            k: {"name": name, "frames": [anim.render_tile(k, t).columns().hex() for t in range(frames)]}
            for k, (name, _) in anim.TILES.items()
        },
        "scenes": {k: {"name": name} for k, (name, _) in anim.SCENES.items()},
    }


def catalog():
    return {**build_catalog(settings["greeting"], settings["first_side"]), "songs": songs.names(), "imported": list(songs.imported)}


async def live_stream():
    """Server-sent events with what the tree is showing right now."""

    async def frames():
        last, quiet = None, 0
        while True:
            if live["frame"] != last or quiet > 50:
                last, quiet = live["frame"], 0
                yield f"data: {last}\n\n"
            quiet += 1
            await asyncio.sleep(1 / anim.FPS)

    return StreamingResponse(frames(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


def set_mix(position: int, name: str):
    if not 1 <= position <= POSITIONS or name not in anim.TILES:
        return {"ok": False, "error": "Unknown position or animation"}
    with lock:
        settings["mix"][position - 1] = name
    return set_show("mix")


def shuffle_mix():
    with lock:
        settings["mix"] = random.sample(list(anim.TILES), POSITIONS)
    return set_show("mix")


def set_speed(value: int):
    settings["speed"] = max(25, min(200, value))
    save_settings()
    return state()


def set_greeting(text: str):
    text = "".join(c for c in text.upper() if c in anim.FONT)[:60].strip()
    if not text:
        return {**state(), "ok": False, "error": "Write a message using letters, numbers and ! ? . , : ' -"}
    settings["greeting"] = anim.greeting["text"] = text
    save_settings()
    return state()


def apply_confidence():
    spotter.confidence = settings["confidence"] / 100


def set_voice(listening: int, confidence: int, action: str, song: str = "", santa: int = 1):
    if action not in VOICE_ACTIONS:
        return {"ok": False, "error": "Unknown action"}
    if song and song not in songs.names():
        return {"ok": False, "error": "Unknown song"}
    settings.update(voice_song=song, voice_santa=bool(santa), listening=bool(listening), confidence=max(50, min(99, confidence)), voice_action=action)
    apply_confidence()
    save_settings()
    return state()


ui.expose_api("GET", "/state", state)
ui.expose_api("GET", "/catalog", catalog)
ui.expose_api("GET", "/live", live_stream)
ui.expose_api("GET", "/show", set_show)
ui.expose_api("GET", "/mix", set_mix)
ui.expose_api("GET", "/shuffle", shuffle_mix)
ui.expose_api("GET", "/lights", lambda on: set_lights(on == "1"))
ui.expose_api("GET", "/auto", lambda on, sec: set_auto(on == "1", int(sec)))
ui.expose_api("GET", "/speed", set_speed)
ui.expose_api("GET", "/greeting", set_greeting)
ui.expose_api("GET", "/song/play", play_song)
ui.expose_api("GET", "/song/stop", stop_song)
ui.expose_api("GET", "/song/import", import_song)
ui.expose_api("GET", "/song/remove", remove_song)
ui.expose_api("GET", "/voice", set_voice)
ui.expose_api("GET", "/voice/test", lambda: (events.put(("voice_test",)), {"ok": True})[1])
ui.expose_api("GET", "/surprise", lambda: surprise())
ui.expose_api("GET", "/scan", rescan)
ui.expose_api("GET", "/numbering", set_numbering)
ui.expose_api("GET", "/numbering/restart", restart_numbering)
ui.expose_api("GET", "/number", give_number)
ui.expose_api("GET", "/set_address", set_address)
ui.expose_api("GET", "/identify", identify)
ui.expose_api("GET", "/numbers", set_numbers)
ui.expose_api("GET", "/flip", set_flip)
ui.expose_api("GET", "/first_side", set_first_side)

Bridge.provide("button", lambda button, held: events.put(("button", int(button), bool(held))))
Bridge.provide("song_done", lambda lost, late: events.put(("song_done", int(lost), int(late))))

spotter = KeywordSpotting(confidence=settings["confidence"] / 100)
spotter.on_detect(KEYWORD, lambda: events.put(("voice",)))

threading.Thread(target=handle_events, daemon=True).start()
threading.Thread(target=engine, daemon=True).start()

App.run()
