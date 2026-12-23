"""Christmas animations for the tree, drawn in plain Python.

The tree is 15 matrices of 12x8 pixels in five rows (1+2+3+4+5), which together
form a 60x40 canvas. There are two kinds of animation:

- TILES: 12x8, played on a single matrix (each position can have its own)
- SCENES: 60x40, drawn across the whole tree

On a real tree the matrices can hang anywhere, so a picture should fit in one matrix
and whatever travels should follow the position numbers: see on_matrix() and along().

Every animation is a function draw(canvas, t, seed) that paints frame number t,
at FPS frames per second. To add one, write the function and decorate it.
"""

FPS = 10
TILE_W, TILE_H = 12, 8
ROWS = 5
TREE_W, TREE_H = TILE_W * ROWS, TILE_H * ROWS

# Top-left corner of each position on the tree canvas. Position 1 is at the bottom, on
# the side given to number_one_on(); they count along each row and then up, so position
# 15 is the top
SLOTS = []
mirrored = False  # number 1 is on the right: everything that travels goes to the left


def number_one_on(side):
    global mirrored
    mirrored = side == "right"
    xs = [(r, c) for r in reversed(range(ROWS)) for c in range(r + 1)]
    SLOTS[:] = [((ROWS - 1 - r) * TILE_W // 2 + (r - c if mirrored else c) * TILE_W, r * TILE_H) for r, c in xs]


number_one_on("left")

TILES = {}
SCENES = {}


def tile(key, name):
    return lambda f: TILES.setdefault(key, (name, f))[1]


def scene(key, name):
    return lambda f: SCENES.setdefault(key, (name, f))[1]


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray(w * h)

    def set(self, x, y, on=1):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.px[y * self.w + x] = 1 if on else 0

    def get(self, x, y):
        return self.px[y * self.w + x] if 0 <= x < self.w and 0 <= y < self.h else 0

    def rect(self, x, y, w, h, on=1):
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self.set(xx, yy, on)

    def blit(self, art, x, y):
        """Draw ASCII art: '#' lights a pixel, 'o' clears it, '.' is see-through."""
        for dy, row in enumerate(art):
            for dx, ch in enumerate(row):
                if ch == "#":
                    self.set(x + dx, y + dy)
                elif ch == "o":
                    self.set(x + dx, y + dy, 0)

    def text(self, msg, x, y):
        for ch in msg.upper():
            for col in FONT.get(ch, FONT["?"]):
                for row in range(7):
                    if col >> row & 1:
                        self.set(x, y + row)
                x += 1
            x += 1
        return x

    def mirror(self):
        out = Canvas(self.w, self.h)
        for y in range(self.h):
            out.px[y * self.w : (y + 1) * self.w] = self.px[y * self.w : (y + 1) * self.w][::-1]
        return out

    def columns(self, x0=0, y0=0, flip=False):
        """The 12 bytes a matrix expects: one per column, bit 0 = top row."""
        out = []
        for x in range(TILE_W):
            b = 0
            for y in range(TILE_H):
                if self.get(x0 + x, y0 + y):
                    b |= 1 << y
            out.append(b)
        if flip:  # matrix mounted upside down: rotate by 180 degrees
            out = [int(f"{b:08b}"[::-1], 2) for b in reversed(out)]
        return bytes(out)


def rnd(*key):
    """Repeatable pseudo-random number 0..65535 for the given integers."""
    h = 2166136261
    for k in key:
        h = ((h ^ (k & 0xFFFFFFFF)) * 16777619) & 0xFFFFFFFF
        h ^= h >> 13
    return (h * 2654435761 & 0xFFFFFFFF) >> 16


def art(text):
    return text.split()


# 5x7 font, one byte per column with bit 0 at the top
_GLYPHS = (
    " 0000000000 !00005F0000 '0005030000 ,0050300000 -0808080808 .0060600000 03E5149453E 100427F4000 24261514946 "
    "32141454B31 41814127F10 52745454539 63C4A494930 70171090503 83649494936 9064949291E :0036360000 ?0201510906 "
    "A7E1111117E B7F49494936 C3E41414122 D7F4141221C E7F49494941 F7F09090901 G3E41415132 H7F0808087F I00417F4100 "
    "J2040413F01 K7F08142241 L7F40404040 M7F0204027F N7F0408107F O3E4141413E P7F09090906 Q3E4151215E R7F09192946 "
    "S4649494931 T01017F0101 U3F4040403F V1F2040201F W7F2018207F X6314081463 Y0304780403 Z6151494543"
)
FONT = {" ": [0, 0, 0]}
for _g in _GLYPHS.split():
    if len(_g) == 11:
        FONT[_g[0]] = [int(_g[i : i + 2], 16) for i in range(1, 11, 2)]


def text_width(msg):
    return sum(len(FONT.get(c, FONT["?"])) + 1 for c in msg.upper())


greeting = {"text": "MERRY CHRISTMAS!"}
FONT["!"] = [0x00, 0x5F, 0x00]
FONT["'"] = [0x05, 0x03]


# ---------------------------------------------------------------- 12x8 tiles

BALL = art("""
.....##.....
....####....
...#oooo#...
..#oooooo#..
..#oooooo#..
..#oooooo#..
...#oooo#...
....####....""")


@tile("ball", "Tree ball")
def ball(c, t, seed):
    dx = (0, 1, 1, 0, -1, -1)[t // 3 % 6]
    c.blit(BALL, dx, 0)
    # A band of light rolls around the ball
    band = t // 2 % 8
    for y in range(2, 7):
        half = 2 if y in (2, 6) else 3
        for x in range(6 - half, 6 + half):
            if (x + y) % 8 in (band, (band + 1) % 8):
                c.set(x + dx, y)


SMALL_BALL = art("""
.#..
####
#oo#
####""")


@tile("baubles", "Blinking baubles")
def baubles(c, t, seed):
    for i, (x, y) in enumerate(((0, 0), (4, 4), (8, 0))):
        c.blit(SMALL_BALL, x, y)
        if t // 4 % 3 == i:
            c.rect(x + 1, y + 2, 2, 1)
        for yy in range(y):
            c.set(x + 1, yy)  # the string it hangs from


DEER = (
    art("""
......#.#
.......#.
......###
#######..
.######..
.#.#.#.#.
#..#.#..#"""),
    art("""
......#.#
.......#.
......###
#######..
.######..
..##.##..
...###..."""),
)
SLEIGH = art("""
...##......
..####.....
...##......
#.####...#.
#.#####.##.
.#########.
.########..
###########""")


def draw_santa(c, x, y, t, deers=2):
    """Sleigh pulled to the right; returns the width drawn."""
    c.blit(SLEIGH, x, y)
    for i in range(deers):
        dx = x + 12 + i * 10
        c.set(dx - 1, y + 4)  # reins
        c.blit(DEER[(t // 2 + i) % 2], dx, y + (t // 3 + i) % 2)
    return 12 + deers * 10


@tile("santa", "Santa flying")
def santa(c, t, seed):
    span = 12 + 32 + 4
    draw_santa(c, t % span - 34, 0, t)


FLAKES = (
    art("""
.....##.....
..#..##..#..
...#.##.#...
.####..####.
.####..####.
...#.##.#...
..#..##..#..
.....##....."""),
    art("""
...#....#...
..#.#..#.#..
.#..####..#.
....#..#....
....#..#....
.#..####..#.
..#.#..#.#..
...#....#..."""),
)


@tile("snowflake", "Snowflake")
def snowflake(c, t, seed):
    c.blit(FLAKES[t // 6 % 2], 0, 0)


@tile("snowfall", "Snowfall")
def snowfall(c, t, seed):
    for i in range(9):
        speed = 2 + rnd(seed, i, 1) % 3
        y = (t // speed + rnd(seed, i, 2) % 8) % 9
        sway = (0, 1, 0, -1)[(t // 4 + i) % 4]
        c.set((rnd(seed, i, 3) % 12 + sway) % 12, y)


@tile("house", "Snowy house")
def house(c, t, seed):
    c.blit(art("""
............
.....##.....
...##..###..
.##....##.#.
##.......##.
.#........#.
.#........#.
############"""), 0, 0)
    c.rect(3, 5, 2, 2, t // 8 % 4 != 0)  # window light
    c.rect(7, 5, 2, 2)  # door
    # Smoke drifts up from the chimney, snow falls on both sides
    c.set(9 + t // 4 % 2, 1 - t // 4 % 2)
    for i in range(3):
        c.set((0, 2, 11)[i], (t // 3 + i * 3) % 7 - 1)


PINE = art("""
.....##.....
....####....
.....##.....
....####....
...######...
....####....
..########..
.....##.....""")


@tile("tree", "Twinkling tree")
def tree(c, t, seed):
    c.blit(PINE, 0, 0)
    for i, (x, y) in enumerate(((5, 1), (6, 3), (4, 4), (7, 4), (5, 5), (3, 6), (6, 6), (8, 6))):
        if (t // 3 + i * 3) % 4 < 2:
            c.set(x, y, 0)


STARS = (
    art("""
............
............
.....##.....
....####....
....####....
.....##.....
............
............"""),
    art("""
............
.....##.....
.....##.....
...######...
...######...
.....##.....
.....##.....
............"""),
    art("""
.....##.....
.....##.....
....####....
.##########.
.##########.
....####....
.....##.....
.....##....."""),
    art("""
..#..##..#..
...#.##.#...
....####....
############
############
....####....
...#.##.#...
..#..##..#.."""),
)


@tile("star", "Shining star")
def star(c, t, seed):
    c.blit(STARS[(0, 1, 2, 3, 3, 2, 1)[t // 2 % 7]], 0, 0)


BELL = art("""
.....##.....
....####....
...######...
...######...
...######...
..########..""")


@tile("bell", "Ringing bell")
def bell(c, t, seed):
    s = (0, 1, 1, 0, -1, -1)[t // 2 % 6]
    for y, row in enumerate(BELL):  # the lower part swings further
        c.blit([row], s if y > 2 else 0, y)
    c.rect(5 - 2 * s, 7, 2, 1)


@tile("cane", "Candy cane")
def cane(c, t, seed):
    for x, y in [(x, y) for y in range(8) for x in range(12)]:
        hook = (y == 0 and 3 <= x <= 7) or (y in (1, 2) and x in (2, 3, 7, 8)) or (y == 1 and 2 <= x <= 8)
        stem = y > 2 and x in (7, 8)
        if (hook or stem) and (x + y + t // 2) % 4:
            c.set(x, y)


@tile("gift", "Opening gift")
def gift(c, t, seed):
    step = t % 40
    lift = 0 if step < 14 else min(3, (step - 14) // 2) if step < 32 else max(0, 3 - (step - 32))
    shake = (step % 2) if 8 <= step < 14 else 0
    c.rect(2 + shake, 4, 8, 4)
    c.rect(5 + shake, 5, 2, 2, 0)  # ribbon
    c.rect(1 + shake, 3 - lift, 10, 1)  # lid
    if lift == 0:
        c.blit(art("""
.##..##.
.#.##.#.
...##..."""), 2 + shake, 0)
    elif lift == 3:  # sparkles pop out
        for i in range(5):
            c.set(1 + (rnd(step // 2, i, seed) % 10), 1 + rnd(i, step // 2, seed) % 2)


@tile("snowman", "Waving snowman")
def snowman(c, t, seed):
    c.blit(art("""
....####....
..########..
....#oo#....
....####....
...######...
..###oo###..
..########..
...######..."""), 0, 0)
    wave = t // 4 % 2
    c.set(1, 4)
    c.set(0, 3)
    c.set(10, 4)
    c.set(11, 3 if wave else 5)
    if t % 30 < 3:
        c.rect(5, 2, 2, 1)  # blink


@tile("candles", "Candles")
def candles(c, t, seed):
    for i, x in enumerate((1, 5, 9)):
        top = 3 if i == 1 else 4
        c.rect(x, top + 1, 2, 7 - top)
        f = rnd(t // 2, i, seed) % 3
        c.set(x + (f == 1), top - 1)
        c.set(x, top - 2 if f else top - 1)
        c.set(x + 1, top - 1 if f != 2 else top - 2)
        if i == 1 and f == 0:
            c.set(x, 0)


@tile("stocking", "Stocking")
def stocking(c, t, seed):
    s = (0, 0, 1, 1)[t // 4 % 4]
    c.blit(art("""
######
######
oooooo
.####.
.####.
.#####..
.#######
..######"""), 2 + s, 0)
    c.set(5 + s, 4, t // 3 % 2)
    c.set(7 + s, 6, t // 3 % 2)
    c.set(10, 1 + t // 5 % 3)


@tile("reindeer", "Reindeer")
def reindeer(c, t, seed):
    c.blit(art("""
#.#......#.#
###......###
..#.####.#..
...######...
...#o##o#...
...######...
....#oo#....
....####...."""), 0, 0)
    if t // 3 % 2:
        c.rect(5, 6, 2, 1)  # the glowing nose
    if t % 26 < 2:
        c.set(4, 4)
        c.set(7, 4)


GINGER = (
    art("""
....####....
....#oo#....
....####....
.##########.
....####....
....####....
...##..##...
...#....#..."""),
    art("""
..#.####....
..#.#oo#....
...#####....
....#######.
....####..#.
....####....
...##.##....
..##..##...."""),
    art("""
....####.#..
....#oo#.#..
....#####...
.#######....
.#..####....
....####....
....##.##...
....##..##.."""),
)


@tile("gingerbread", "Gingerbread dance")
def gingerbread(c, t, seed):
    c.blit(GINGER[(0, 1, 0, 2)[t // 3 % 4]], 0, 0)


@tile("lights", "String of lights")
def lights(c, t, seed):
    for x in range(12):
        dip = (0, 1, 1, 0)[x % 4]
        c.set(x, dip)
        c.set(x, 4 + dip)
    for i in range(6):
        x, y = (i % 3) * 4 + 1, 2 if i < 3 else 6
        if (i + t // 3) % 3:
            c.rect(x, y, 2, 2)


@tile("santa_face", "Santa's face")
def santa_face(c, t, seed):
    c.blit(art("""
....#####...
...#######..
..########.#
..#oooooo#..
..#o#oo#o#..
..########..
..###oo###..
....####...."""), 0, 0)
    if t % 24 < 3:
        c.rect(4, 4, 1, 1, 0)  # wink
    if t // 4 % 4 == 0:
        c.rect(5, 6, 2, 1)


@tile("hohoho", "Ho ho ho!")
def hohoho(c, t, seed):
    if t // 6 % 4 == 3:
        c.rect(5, 0, 2, 5, t // 2 % 2)
        c.rect(5, 6, 2, 2, t // 2 % 2)
        return
    c.text("HO", 0, (0, 1)[t // 3 % 2])


@tile("fireplace", "Fireplace")
def fireplace(c, t, seed):
    c.rect(0, 0, 12, 1)
    c.rect(1, 1, 1, 7)
    c.rect(10, 1, 1, 7)
    for x in range(3, 9):
        centre = 3 - abs(2 * x - 11) // 2
        height = max(1, centre + rnd(t // 2, x, seed) % 3)
        c.rect(x, 7 - height, 1, height)
    c.rect(3, 7, 6, 1)


DONKEY = art("""
........#.#.
........#.#.
........###.
........#o##
.#########..
#.#######...""")
DONKEY_LEGS = (
    art("""
..#.#.#.#...
..#.#.#.#..."""),
    art("""
..#.#.#.#...
.#...##..#.."""),
    art("""
...#...#....
...#...#...."""),
    art("""
..#.#.#.#...
...#.#.#.#.."""),
)


@tile("donkey", "Donkey to Belén")
def donkey(c, t, seed):
    draw_donkey(c, 0, t)
    # The star it follows
    c.set(3, 1)
    if t // 5 % 2:
        c.blit(art(".#. #.# .#."), 2, 0)


@tile("message", "Scrolling message")
def message(c, t, seed):
    msg = greeting["text"]
    c.text(msg, 12 - t % (text_width(msg) + 12), 0)


# ------------------------------------------------------- whole-tree scenes


def on_matrix(c, pos, picture):
    """Puts a 12x8 canvas on position index pos (0 = number 1)."""
    x0, y0 = SLOTS[pos]
    for y in range(TILE_H):
        for x in range(TILE_W):
            c.set(x0 + x, y0 + y, picture.get(x, y))


def along(c, strip, order, mirror=False):
    """Shows a long 8-pixel strip on the matrices, one after another in this order.
    With mirror, what goes to the right in the strip goes to the left on the tree."""
    for i, pos in enumerate(order):
        x0, y0 = SLOTS[pos]
        for y in range(TILE_H):
            for x in range(TILE_W):
                if strip.get(i * TILE_W + x, y):
                    c.set(x0 + (TILE_W - 1 - x if mirror else x), y0 + y)


def picture(draw, t, seed=0):
    c = Canvas(TILE_W, TILE_H)
    draw(c, t, seed)
    return c


def night(c, t, seed):
    """A few stars blinking, each in its own time."""
    for i in range(3):
        if (t // 4 + rnd(seed, i, 5)) % 5 > 1:
            c.set(1 + i * 4 + rnd(seed, i, 6) % 3, rnd(seed, i, 7) % TILE_H)


def outline(c, t):
    """Lights along the two edges of the tree."""
    for y in range(TREE_H):
        half = (y // TILE_H + 1) * TILE_W // 2
        if (y - t // 2) % 4 < 2:
            c.set(TREE_W // 2 - half, y)
            c.set(TREE_W // 2 + half - 1, y)


def parade(travellers, t, stay, speed, matrices):
    """A strip with the travellers going right, one matrix each. They stay for a moment
    in every matrix, so they are seen whole."""
    strip = Canvas(TILE_W * matrices, TILE_H)
    leg = TILE_W // speed + stay
    moved = t // leg * TILE_W + min(TILE_W, t % leg * speed)
    for i, draw in enumerate(travellers):
        draw(strip, moved - TILE_W * (i + 1), t)
    return strip


def in_matrix(strip, i):
    return any(strip.get(i * TILE_W + x, y) for x in range(TILE_W) for y in range(TILE_H))


def draw_deer(c, x, t):
    c.blit(DEER[t // 2 % 2], x + 2, t // 3 % 2)
    c.rect(x, 4, 2, 1)  # reins


def draw_sleigh(c, x, t):
    c.blit(SLEIGH, x, 0)


@scene("santa_ride", "Santa's sleigh ride")
def santa_ride(c, t, seed):
    """Santa flies from number 1 to number 15 in 18 seconds, while it snows on the rest."""
    count = len(SLOTS)
    travellers = [draw_deer, draw_deer, draw_sleigh]
    strip = parade(travellers, t % (10 * (count + len(travellers))), 4, 2, count)
    for pos in range(count):
        if not in_matrix(strip, pos):
            on_matrix(c, pos, picture(snowfall, t, pos))
    along(c, strip, range(count), mirrored)


@scene("snowstorm", "Snow over the tree")
def snowstorm(c, t, seed, count=70):
    for i in range(count):
        speed = 1 + rnd(seed, i, 1) % 3
        y = (t // speed + rnd(seed, i, 2) % 42) % 42
        sway = (0, 1, 1, 0, -1, -1)[(t // 4 + i) % 6]
        c.set((rnd(seed, i, 3) % TREE_W + sway) % TREE_W, y)
    if count >= 70:  # snow piles up along the bottom
        depth = min(3, t % 300 // 60)
        for x in range(TREE_W):
            d = depth + (rnd(x, 7) % 2 if depth else 0)
            c.rect(x, TREE_H - d, 1, d)


@scene("garland", "Garlands")
def garland(c, t, seed):
    for x in range(TREE_W):
        for g in range(5):
            y = g * 8 + 1 + round(4 * (x % 24) / 23 if x // 24 % 2 == 0 else 4 - 4 * (x % 24) / 23)
            c.set(x, y)
            if (x + g * 2) % 5 == 0 and (x // 5 + g + t // 3) % 3:
                c.rect(x - 1, y + 1, 2, 2)


@scene("twinkle", "Twinkling lights")
def twinkle(c, t, seed):
    for y in range(0, TREE_H, 2):
        for x in range(y // 2 % 2, TREE_W, 2):
            phase = rnd(x, y, seed) % 40
            if (t + phase) % 40 < 7:
                c.set(x, y)
    outline(c, t)


@scene("starlight", "Star of wonder")
def starlight(c, t, seed):
    """The star on number 15 shines, and its light goes down from number to number."""
    last = len(SLOTS) - 1
    for pos in range(last):
        step = (t // 2 - (last - pos) * 2) % 36
        if step < 7:
            c.blit(STARS[(0, 1, 2, 3, 2, 1, 0)[step]], *SLOTS[pos])
        else:
            on_matrix(c, pos, picture(night, t, pos))
    c.blit(STARS[(1, 2, 3, 3, 2)[t // 2 % 5] if t // 2 % 36 < 10 else (1, 2)[t // 5 % 2]], *SLOTS[last])


@scene("village", "Snowy village")
def village(c, t, seed):
    """Houses, trees and a snowman on random matrices, snow on the rest. They move
    to other matrices every 20 seconds."""
    kinds = [house] * 6 + [tree] * 3 + [snowman] + [snowfall] * 5
    order = sorted(range(len(SLOTS)), key=lambda pos: rnd(t // 200, pos, 31))
    for kind, pos in zip(kinds, order):
        p = picture(kind, t + pos * 7, pos)
        if kind in (tree, snowman):
            for i, x in enumerate((0, 1, 10, 11)):
                y = (t // 3 + rnd(pos, i)) % 11
                if not p.get(x, y):
                    p.set(x, y)
        on_matrix(c, pos, p)


PORTAL = art("""
.....##.....
...######...
.####..####.
############
.#........#.
.#........#.
.#.######.#.
.#..####..#.""")
KING_CAMEL = art("""
............
............
...##....###
..####...#..
.#########..
#.#######...""")
CROWNS = (art("#.# ###"), art(".#. ###"), art("### #.#"))


def draw_king(c, x, t, which):
    c.blit(KING_CAMEL, x, 0)
    c.blit(CROWNS[which], x + 2, 0)
    c.rect(x + 9, 1, 2, 1)
    c.blit(DONKEY_LEGS[(t // 3 + which) % 4], x, 6)


def draw_donkey(c, x, t):
    c.blit(DONKEY, x, 0)
    c.blit(DONKEY_LEGS[t // 3 % 4], x, 6)


def journey(c, t, travellers):
    """The travellers go from number 1 to number 14, and the stable is on number 15."""
    last = len(SLOTS) - 1
    stay = 8
    road = (TILE_W + stay) * (last + len(travellers))
    t %= road + 50
    arrived = t >= road

    strip = parade(travellers, t, stay, 1, last)
    for pos in range(last):
        if arrived:  # stars everywhere to celebrate
            c.blit(STARS[(0, 1, 2, 3, 2, 1)[(t // 2 + pos) % 6]], *SLOTS[pos])
        elif not in_matrix(strip, pos):
            on_matrix(c, pos, picture(night, t, pos))
    if not arrived:
        along(c, strip, range(last), mirrored)

    x, y = SLOTS[last]
    c.blit(PORTAL, x, y)
    c.rect(x + 5, y + 5, 2, 1)  # the baby in the manger
    if t // (2 if arrived else 5) % 2:  # and the light around
        c.set(x + 3, y + 5)
        c.set(x + 8, y + 5)


@scene("donkey_journey", "Donkey's journey to Belén")
def donkey_journey(c, t, seed):
    journey(c, t, [draw_donkey])


@scene("kings", "The Three Wise Kings")
def kings(c, t, seed):
    journey(c, t, [lambda s, x, t, i=i: draw_king(s, x, t, i) for i in range(3)])


@scene("banner", "Message banner")
def banner(c, t, seed):
    """The message goes from number 1 to number 15, and then back."""
    msg = greeting["text"]
    length = TILE_W * len(SLOTS)
    trip = length + text_width(msg)
    strip = Canvas(length, TILE_H)
    strip.text(msg, length - t % trip, 0)
    # Text is read as it moves left, so the matrix where it starts is the last of the strip
    order = range(len(SLOTS))
    along(c, strip, order if t // trip % 2 else reversed(order))


def render_tile(key, t, seed=0):
    c = Canvas(TILE_W, TILE_H)
    TILES[key][1](c, t, seed)
    return c.mirror() if mirrored and key in ("santa", "donkey") else c


def render_scene(key, t, seed=0):
    c = Canvas(TREE_W, TREE_H)
    SCENES[key][1](c, t, seed)
    return c


def number(n, extra=""):
    """A matrix's position number, or its address in hex when it has none."""
    c = Canvas(TILE_W, TILE_H)
    s = extra or str(n)
    c.text(s, (TILE_W - (len(s) * 6 - 1)) // 2, 0)
    return c
