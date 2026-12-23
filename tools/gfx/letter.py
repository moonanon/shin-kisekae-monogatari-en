"""Lettering for pictures and sprite sets, painted with palette indices so the result keeps the picture's own colours.
The same file in Shin Kisekae and Licca.

  pts, w = chunky('Stamina')                      our bold pixel alphabet (src/font/chunky.txt), 'small' or 'big'
  pts, faint = pen("Licca's", 2.0, 2.2, 5, 2)     round-pen display letters for the title logos
  paint(img, grow(pts, 1), ring); paint(img, notches(pts), soft); paint(img, pts, ink)

mask() and stamp() letter in Mali Bold (src/font/Mali-Bold.ttf, OFL; only in Licca's repo): Licca's title menu and
home menu buttons."""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT = Path(__file__).resolve().parents[2] / 'src/font/Mali-Bold.ttf'


def mask(text, size, spacing=0, stretch=1.0, level=128):
    """Pixels of `text` (drawn at 4x, box-scaled down, kept where coverage >= level/255); top-left at 0, 0."""
    f = ImageFont.truetype(str(FONT), 4 * size)
    im = Image.new('L', (int(f.getlength(text)) + 64 + 4 * abs(spacing) * len(text), 8 * size), 0)
    d = ImageDraw.Draw(im)
    x, dotted = 16, []
    for ch in text:
        d.text((x, 0), ch, font=f, fill=255)
        if ch == 'i':
            dotted.append((x, x + f.getlength(ch)))
        x += f.getlength(ch) + 4 * spacing
    box = im.getbbox()
    im = im.crop(box)
    im = im.resize((max(1, round(im.width / 4)), max(1, round(im.height * stretch / 4))), Image.BOX)
    pts = {(x, y) for y in range(im.height) for x in range(im.width) if im.getpixel((x, y)) >= level}
    # at these sizes the dot of an i runs into its stem: keep the row above the x height empty, the dot above it
    gap = round((f.getbbox('x')[1] - box[1]) * stretch / 4) - 1
    for x0, x1 in dotted:
        cols = range(round((x0 - box[0]) / 4) + 1, round((x1 - box[0]) / 4))     # inside the i: not its neighbours' edges
        stem = {x for x, y in pts if x in cols and y == gap + 2}
        pts -= {(x, gap) for x in cols}
        if not any((x, gap - 1) in pts for x in cols):
            pts |= {(x, gap - 1) for x in stem}
    return pts


def size(pts):
    return max(x for x, _ in pts) + 1, max(y for _, y in pts) + 1


def grow(pts, r=1, round_=True):
    """Dilate by r pixels (round corners: the diagonal step is skipped on every other ring)."""
    out = set(pts)
    for k in range(r):
        step = ((-1, 0), (1, 0), (0, -1), (0, 1)) if round_ and k % 2 == 0 else \
            [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
        out |= {(x + dx, y + dy) for x, y in out for dx, dy in step}
    return out


def shift(pts, dx, dy):
    return {(x + dx, y + dy) for x, y in pts}


def stamp(img, pts, x0, y0, fill, rings=(), bands=None, clip=None):
    """Paint pts at (x0, y0): rings = [(index, r), ...] outermost last-listed first is not needed: each ring is drawn
    from the widest in, then the fill. `bands` = [(row, index)] repaints fill rows from `row` (relative to the text top)
    down with index (a darker lower half, say). `clip(x, y)` -> False skips a pixel."""
    px = img.load()
    pts = shift(pts, x0, y0)
    top = min(y for _, y in pts)

    def put(p, c):
        x, y = p
        if 0 <= x < img.width and 0 <= y < img.height and (clip is None or clip(x, y)):
            px[x, y] = c

    for c, r in sorted(rings, key=lambda t: -t[1]):
        for p in grow(pts, r):
            put(p, c)
    for p in pts:
        c = fill
        for row, idx in bands or ():
            if p[1] - top >= row:
                c = idx
        put(p, c)
    return img


# --- the chunky pixel alphabet (src/font/chunky.txt) ----------------------------------------------------------------

def _chunky():
    out, rows = {}, None
    for line in (FONT.parent / 'chunky.txt').read_text().splitlines():
        if line.startswith('='):
            _, face, c, top = line.split()
            rows = []
            out[face, c] = (int(top), rows)
        elif line and not line.startswith(';'):
            rows.append(line)
    return out


CHUNKY = _chunky()
SPACE = {'small': 3, 'big': 4}


def chunky(text, face='small', gap=1):
    """(pixels of `text`, its width): row 0 is the cap line, x 0 the left edge."""
    pts, pen = set(), 0
    for c in text:
        if c == ' ':
            pen += SPACE[face]
            continue
        top, rows = CHUNKY[face, c]
        pts |= {(pen + x, top + y) for y, row in enumerate(rows) for x, v in enumerate(row) if v == '#'}
        pen += len(rows[0]) + gap
    return pts, pen - gap


def notches(pts):
    """Empty pixels in the inner corner of two strokes: painted in a tone between ink and outline they round the
    letters off, as the originals' soft edges do."""
    near = {(x + dx, y + dy) for x, y in pts for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))} - pts
    return {(x, y) for x, y in near if (((x - 1, y) in pts) != ((x + 1, y) in pts)) and
            (((x, y - 1) in pts) != ((x, y + 1) in pts))}


def paint(img, pts, colour, clip=None):
    px = img.load()
    for x, y in pts:
        if 0 <= x < img.width and 0 <= y < img.height and (clip is None or clip(x, y)):
            px[x, y] = colour


# --- round-pen display letters for the title logos ------------------------------------------------------------------

def arc(cx, cy, rx, ry, a0, a1, n=24):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * k / n)), cy + ry * math.sin(math.radians(a0 + (a1 - a0) * k / n)))
            for k in range(n + 1)]


def spline(pts, n=8):
    """Catmull-Rom through the points."""
    out, p = [], [pts[0]] + pts + [pts[-1]]
    for i in range(1, len(p) - 2):
        for k in range(n):
            t = k / n
            out.append(tuple(0.5 * (2 * p[i][j] + (-p[i - 1][j] + p[i + 1][j]) * t
                                    + (2 * p[i - 1][j] - 5 * p[i][j] + 4 * p[i + 1][j] - p[i + 2][j]) * t * t
                                    + (-p[i - 1][j] + 3 * p[i][j] - 3 * p[i + 1][j] + p[i + 2][j]) * t ** 3) for j in range(2)))
    return out + [pts[-1]]


# units: cap line 0, x height 3.4, baseline 10, descender 13; the pen's centre runs along the strokes. (width, strokes)
PEN = {
    'N': (6.6, [[(0, 10), (0, 0), (6.6, 10), (6.6, 0)]]),
    'D': (6.4, [[(0, 0), (0, 10), (2, 10)] + arc(2, 5, 4.4, 5, 90, -90) + [(0, 0)]]),
    'U': (6.2, [[(0, 0), (0, 6.7)] + arc(3.1, 6.7, 3.1, 3.3, 180, 0) + [(6.2, 0)]]),
    'S': (5.8, [spline([(5.5, 1.7), (4.3, 0.2), (2.6, 0), (0.7, 0.8), (0.3, 2.6), (1.5, 4.2), (4.3, 5.4), (5.7, 7.1), (5.2, 9.1),
                        (3, 10), (1.2, 9.7), (0, 8.3)])]),
    'L': (5.2, [[(0, 0), (0, 10), (5.2, 10)]]),
    'a': (5.8, [arc(2.3, 6.7, 2.3, 3.3, 0, 360, 32), [(4.9, 3.1), (4.9, 9.2), (6.0, 10)]]),
    'c': (4.4, [arc(2.6, 6.7, 2.6, 3.3, -48, -312, 32)]),
    'e': (5.0, [[(0.1, 6.6), (5, 6.6)] + arc(2.5, 6.7, 2.5, 3.3, 0, -318, 32)]),
    'i': (0, [[(0, 3.6), (0, 10)], [(0, 0.2), (0, 0.4)]]),
    'o': (5.0, [arc(2.5, 6.7, 2.5, 3.3, 0, 360, 32)]),
    'p': (5.0, [[(0, 3.4), (0, 13)], arc(2.5, 6.7, 2.5, 3.3, 0, 360, 32)]),
    'r': (3.2, [[(0, 3.4), (0, 10)], spline([(0, 6.2), (0.9, 4.2), (2.1, 3.4), (3.2, 3.6)])]),
    's': (4.0, [spline([(3.9, 4.3), (2.8, 3.4), (1.1, 3.5), (0.2, 4.7), (0.9, 6.0), (3.0, 6.9), (4.0, 8.2), (3.3, 9.7), (1.5, 10),
                        (0, 9.2)])]),
    't': (3.4, [spline([(1.1, 0.8), (1.1, 8.2), (1.8, 9.8), (3.4, 9.8)]), [(-0.4, 3.6), (3.2, 3.6)]]),
    'w': (7.4, [[(0, 3.4), (1.8, 10), (3.7, 4.6), (5.6, 10), (7.4, 3.4)]]),
    'y': (5.0, [[(0, 3.4), (2.6, 9.4)], [(5, 3.4), (2.2, 11.4), (0.6, 13)]]),
    '-': (2.8, [[(0, 6.4), (2.8, 6.4)]]),
    "'": (0.6, [[(0.6, 0), (0, 2.4)]]),
}


def pen(text, ux, uy, width, gap, space=0, slant=0.0, bounce=(0,)):
    """(pixels, the ones the pen covers only partly at its edge) of `text`: ux/uy pixels a unit, a round pen `width` px wide,
    `gap` px of air between the strokes of two letters, `slant` px to the right for each px up, `bounce` px down in turn.
    The cap line is at row 0 (centre of the pen), the first stem's centre at x 0; both sets may go negative."""
    ss, pad = 8, 24
    total = sum(PEN[c][0] * ux + width + gap if c != ' ' else space for c in text)
    big = Image.new('L', (int(total + 2 * pad) * ss, int(13 * uy + 2 * pad) * ss), 0)
    d, at, r = ImageDraw.Draw(big), 0.0, width * ss / 2
    for k, c in enumerate(text):
        if c == ' ':
            at += space
            continue
        w, strokes = PEN[c]
        for s in strokes:
            pts = [((at + x * ux + (10 - y) * uy * slant + pad) * ss, (y * uy + bounce[k % len(bounce)] + pad) * ss) for x, y in s]
            d.line(pts, fill=255, width=int(2 * r), joint='curve')
            for x, y in pts:
                d.ellipse((x - r, y - r, x + r, y + r), fill=255)
        at += w * ux + width + gap
    small = big.resize((big.width // ss, big.height // ss), Image.BOX)
    cover = {(x - pad, y - pad): small.getpixel((x, y)) for y in range(small.height) for x in range(small.width)}
    return {p for p, v in cover.items() if v >= 128}, {p for p, v in cover.items() if 56 <= v < 128}
