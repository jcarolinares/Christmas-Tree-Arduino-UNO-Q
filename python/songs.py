"""Traditional carols for the Modulino Buzzer (all in the public domain).

A melody is a list of notes: name, octave and ":beats" (1 beat if omitted).
"#" is sharp, "b" is flat, "R" is a rest and "|" separates bars (check() uses it).
"""

import re

# key: (name, beats per minute, beats per bar, melody)
SONGS = {
    "jingle_bells": ("Jingle Bells", 200, 4, """
        E5 E5 E5:2 | E5 E5 E5:2 | E5 G5 C5:1.5 D5:.5 | E5:4 |
        F5 F5 F5:1.5 F5:.5 | F5 E5 E5 E5:.5 E5:.5 | E5 D5 D5 E5 | D5:2 G5:2 |
        E5 E5 E5:2 | E5 E5 E5:2 | E5 G5 C5:1.5 D5:.5 | E5:4 |
        F5 F5 F5:1.5 F5:.5 | F5 E5 E5 E5:.5 E5:.5 | G5 G5 F5 D5 | C5:4"""),
    "silent_night": ("Silent Night", 100, 3, """
        G5:1.5 A5:.5 G5 | E5:3 | G5:1.5 A5:.5 G5 | E5:3 | D6:2 D6 | B5:3 | C6:2 C6 | G5:3 |
        A5:2 A5 | C6:1.5 B5:.5 A5 | G5:1.5 A5:.5 G5 | E5:3 |
        A5:2 A5 | C6:1.5 B5:.5 A5 | G5:1.5 A5:.5 G5 | E5:3 |
        D6:2 D6 | F6:1.5 D6:.5 B5 | C6:3 | E6:3 | C6:1.5 G5:.5 E5 | G5:1.5 F5:.5 D5 | C5:3"""),
    "we_wish_you": ("We Wish You a Merry Christmas", 170, 3, """
        D5 | G5 G5:.5 A5:.5 G5:.5 F#5:.5 | E5 E5 E5 | A5 A5:.5 B5:.5 A5:.5 G5:.5 | F#5 D5 D5 |
        B5 B5:.5 C6:.5 B5:.5 A5:.5 | G5 E5 D5:.5 D5:.5 | E5 A5 F#5 | G5:2 D5 |
        G5 G5 G5 | F#5:2 F#5 | G5 F#5 E5 | D5:2 A5 | B5 A5 G5 | D6 D5 D5:.5 D5:.5 | E5 A5 F#5 | G5:3"""),
    "deck_the_halls": ("Deck the Halls", 170, 4, """
        G5:1.5 F5:.5 E5 D5 | C5 D5 E5 C5 | D5:.5 E5:.5 F5:.5 D5:.5 E5:1.5 D5:.5 | C5 B4 C5:2 |
        G5:1.5 F5:.5 E5 D5 | C5 D5 E5 C5 | D5:.5 E5:.5 F5:.5 D5:.5 E5:1.5 D5:.5 | C5 B4 C5:2 |
        D5:1.5 E5:.5 F5 D5 | E5:1.5 F5:.5 G5 D5 | E5:.5 F#5:.5 G5 A5:.5 B5:.5 C6 | B5 A5 G5:2 |
        G5:1.5 F5:.5 E5 D5 | C5 D5 E5 C5 | A5:.5 A5:.5 A5:.5 A5:.5 G5:1.5 F5:.5 | E5 D5 C5:2"""),
    "o_christmas_tree": ("O Christmas Tree", 110, 3, """
        C5:.5 | F5:.75 F5:.25 F5:1.5 G5:.5 | A5:.75 A5:.25 A5:1.5 A5:.5 | G5:.5 A5:.5 Bb5 E5 | G5 F5:1.5 C5:.5 |
        F5:.75 F5:.25 F5:1.5 G5:.5 | A5:.75 A5:.25 A5:1.5 A5:.5 | G5:.5 A5:.5 Bb5 E5 | G5 F5:1.5 C6:.5 |
        C6:.5 A5:.5 D6:1.5 C6:.5 | C6:.75 Bb5:.25 Bb5:1.5 Bb5:.5 | Bb5:.5 G5:.5 C6:1.5 Bb5:.5 | Bb5:.75 A5:.25 A5:1.5 C5:.5 |
        F5:.75 F5:.25 F5:1.5 G5:.5 | A5:.75 A5:.25 A5:1.5 A5:.5 | G5:.5 A5:.5 Bb5 E5 | G5 F5:2"""),
    "joy_to_the_world": ("Joy to the World", 160, 4, """
        C6:2 B5:1.5 A5:.5 | G5:3 F5 | E5:2 D5:2 | C5:3 G5 | A5:3 A5 | B5:3 B5 | C6:3 C6 |
        C6 B5 A5 G5 | G5:1.5 F5:.5 E5 C6 | C6 B5 A5 G5 | G5:1.5 F5:.5 E5 E5 |
        E5 E5 E5 E5:.5 F5:.5 | G5:3 F5:.5 E5:.5 | D5 D5 D5 D5:.5 E5:.5 | F5:3 E5:.5 D5:.5 |
        C5 C6:2 A5 | G5:1.5 F5:.5 E5 F5 | E5:2 D5:2 | C5:4"""),
    "adeste_fideles": ("O Come, All Ye Faithful", 125, 4, """
        G5 | G5:2 D5 G5 | A5:2 D5:2 | B5 A5 B5 C6 | B5:2 A5 G5 | G5:2 F#5 E5 | F#5 G5 A5 B5 | F#5:2 E5:1.5 D5:.5 | D5:4 |
        D6:2 C6 B5 | C6:2 B5:2 | A5 B5 G5 A5 | F#5:1.5 E5:.5 D5 G5 | G5 F#5 G5 A5 | G5:2 D5 B5 |
        B5 A5 B5 C6 | B5:2 A5 B5 | C6 B5 A5 G5 | F#5:2 G5 C6 | B5:2 A5:1.5 G5:.5 | G5:4"""),
    "shchedryk": ("Carol of the Bells", 170, 3, """
        Bb5 A5:.5 Bb5:.5 G5 | Bb5 A5:.5 Bb5:.5 G5 | Bb5 A5:.5 Bb5:.5 G5 | Bb5 A5:.5 Bb5:.5 G5 |
        D6 C6:.5 D6:.5 Bb5 | D6 C6:.5 D6:.5 Bb5 | D6 C6:.5 D6:.5 Bb5 | D6 C6:.5 D6:.5 Bb5 |
        Bb5 A5:.5 Bb5:.5 G5 | Bb5 A5:.5 Bb5:.5 G5 | Bb5 A5:.5 Bb5:.5 G5 | Bb5 A5:.5 Bb5:.5 G5:3"""),
}

imported = {}  # songs the user added, key: {"name": ..., "rtttl": ...}


def names():
    return {**{k: v[0] for k, v in SONGS.items()}, **{k: v["name"] for k, v in imported.items()}}


def check():
    """Bars that don't add up: a wrong length there is heard as a stumble."""
    bad = []
    for key, (_, _, beats, melody) in SONGS.items():
        bars = [sum(float(n.partition(":")[2] or 1) for n in bar.split()) for bar in melody.split("|")]
        bad += [(key, i + 1, b) for i, b in enumerate(bars) if b != beats and 0 < i < len(bars) - 1]
    return bad


def parse_rtttl(text):
    """Reads a ringtone, "name:d=4,o=5,b=100:8c,e.,2g#6,p", as (name, notes)."""
    parts = text.strip().split(":")
    if len(parts) != 3:
        raise ValueError("A ringtone has three parts separated by colons: name:d=4,o=5,b=100:notes")
    default = {"d": 4, "o": 6, "b": 63}
    for item in filter(None, parts[1].replace(" ", "").lower().split(",")):
        k, _, v = item.partition("=")
        if k in default:
            if not v.isdigit() or not int(v):
                raise ValueError(f"'{item}' is not a valid setting")
            default[k] = int(v)
    out = []
    for item in filter(None, re.sub(r"\s", "", parts[2].lower()).split(",")):
        m = re.fullmatch(r"(\d*)([a-hp])([#_]?)(\.?)(\d?)(\.?)", item)
        if not m or m[1] == "0":
            raise ValueError(f"'{item}' is not a valid note")
        ms = 240000 / default["b"] / int(m[1] or default["d"]) * (1.5 if m[4] or m[6] else 1)
        ms = max(1, min(60000, round(ms)))
        out.append((0 if m[2] == "p" else pitch(m[2].upper().replace("H", "B"), bool(m[3]), int(m[5] or default["o"])), ms))
    if not any(f for f, _ in out):
        raise ValueError("There are no notes in it")
    if len(out) > 400:
        raise ValueError("It has more than 400 notes")
    return parts[0].strip()[:40] or "My song", out


_SEMITONE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def pitch(letter, shift, octave):
    return round(440 * 2 ** ((_SEMITONE[letter] + shift - 9) / 12 + octave - 4))


def notes(key):
    """The song as [(frequency in Hz, duration in ms), ...]; frequency 0 is a rest."""
    if key in imported:
        return parse_rtttl(imported[key]["rtttl"])[1]
    _, bpm, _, melody = SONGS[key]
    out = []
    for token in melody.replace("|", " ").split():
        name, _, beats = token.partition(":")
        ms = round(60000 / bpm * float(beats or 1))
        if name == "R":
            out.append((0, ms))
            continue
        out.append((pitch(name[0], name.count("#") - name[1:].count("b"), int(name[-1])), ms))
    return out


def chunks(key, limit=190):
    """The song as "freq,ms,..." strings short enough for one Bridge message."""
    part = ""
    for freq, ms in notes(key):
        item = f"{freq},{ms}"
        if part and len(part) + 1 + len(item) > limit:
            yield part
            part = ""
        part = f"{part},{item}" if part else item
    if part:
        yield part
