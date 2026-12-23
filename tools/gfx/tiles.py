#!/usr/bin/python3
"""Town-map shop bubbles: English drawn over the Japanese in the town tile sheets, at build time (nothing of the game's art
is committed: spec.TOWN_LABELS lists each bubble's cells as sheet tile numbers, and the English).

The town sheets are 9 BPE streams ([u32 packed][u32 size][data], 8192 bytes = 256 4bpp tiles) found through a u32 table
at spec.TILE_TABLE (address = table + entry). A bubble is composed from its cells side by side, the white text
(index 1) is painted over with the bubble's fill, the English is written in src/font/tiny5.json (white, centred), and the
tiles are scattered back. A tile used by two bubbles must come out the same in both (checked).

  tiles.py preview      reference/gfx/en/town-labels.png (every bubble, before | after, x4)
  from tiles import apply; apply(rom, free) -> next free address   (redraw.apply)"""
import collections, json, struct, sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / 'text')]
import game  # noqa: E402
import spec  # noqa: E402
from bpe import expand  # noqa: E402
from bpe_pack import pack, unpack  # noqa: E402

FONT = json.loads((game.REPO / 'src/font/tiny5.json').read_text())
SHEET, INK = 5, 1


def address(rom, k):
    return spec.TILE_TABLE + (struct.unpack_from('<I', rom, spec.TILE_TABLE + 4 * k)[0] & ~1)


def sheet(rom, k=SHEET):
    a = address(rom, k)
    length, size = struct.unpack_from('<II', rom, a)
    return bytearray(expand(rom, a + 8, length)[0][:size])


def get(d, t, x, y):
    return d[32 * t + 4 * y + x // 2] >> (4 * (x & 1)) & 15


def put(d, t, x, y, v):
    i = 32 * t + 4 * y + x // 2
    d[i] = d[i] & (0xf0 if x & 1 == 0 else 0x0f) | v << (4 * (x & 1))


def grid(cells):
    """Composite tile grid (2 rows) from cells set side by side."""
    rows = [[], []]
    for c in cells:
        for r in range(2):
            rows[r] += c[r]
    return rows


def compose(d, rows):
    w = 8 * len(rows[0])
    px = [[get(d, rows[y // 8][x // 8], x % 8, y % 8) for x in range(w)] for y in range(16)]
    return px


def glyphs(s, narrow=False):
    return [None if c == ' ' else (FONT['narrow'].get(c) if narrow else None) or FONT['glyphs'][c] for c in s]


def text_width(gs):
    return sum(FONT['space'] if g is None else len(g[0]) + 1 for g in gs) - 1


def draw(px, text, spans, ink=INK, fill=None, top_row=True, rect=None):
    """Paint the text (`ink`) out with `fill` (inside `rect` (x0, y0, x1, y1) if given), then write each '|' part of
    `text` centred in its span of tile columns. `top_row`: keep the text in the top tile row (OBJ bubbles)."""
    h, w = len(px), len(px[0])
    if fill is None:
        fills = collections.Counter(v for row in px for v in row if v not in (0, ink))
        fill = next(v for v, _ in fills.most_common() if v in (2, 4, 6))
    rx0, ry0, rx1, ry1 = rect or (0, 0, w, h)
    for y in range(ry0, ry1):
        for x in range(rx0, rx1):
            if px[y][x] == ink:
                px[y][x] = fill
    # the interior's rows: the run of fill through row 4 in the most common column (not a tail)
    def run(x):
        if px[4][x] != fill:
            return None
        a = b = 4
        while a > 0 and px[a - 1][x] == fill:
            a -= 1
        while b < h - 1 and px[b + 1][x] == fill:
            b += 1
        return a, b
    if rect:
        a, b = ry0, ry1 - 1
    else:
        runs = [r for r in map(run, range(w)) if r]
        a, b = collections.Counter(runs).most_common(1)[0][0]
    y0 = a + (b - a + 1 - 5) // 2
    if top_row:     # text stays in the top tile row (rows <= 7): the bottom row's tiles change from area to area
        y0 = min(y0, 3)
    parts = text.split('|')
    for n, (line, (c0, c1)) in enumerate(zip(parts, spans)):
        xs = [x for x in range(max(8 * c0, rx0), min(8 * c1, rx1)) if px[y0 + 2][x] == fill]
        x0, x1 = xs[0], xs[-1] + 1
        # prefer 2 px of fill each side, then the narrow letters, then 1 px, then touching on one side
        gs = next((g for m in (4, 2, 1) for g in (glyphs(line), glyphs(line, narrow=True)) if text_width(g) <= x1 - x0 - m), None)
        assert gs, f'{line!r} does not fit in {x1 - x0 - 2} px'
        pen = x0 + (x1 - x0 - text_width(gs) + 1) // 2
        if len(parts) > 1 and n == 0:          # parts close up: the first to the right of its span, the last to the left
            pen = x1 - 2 - text_width(gs)
        elif len(parts) > 1 and n == len(parts) - 1:
            pen = x0 + 1
        for g in gs:
            if g is None:
                pen += FONT['space']
                continue
            for yy, row in enumerate(g):
                for xx, ch in enumerate(row):
                    if ch == '#':
                        assert px[y0 + yy][pen + xx] == fill, f'{text!r} runs over the edge'
                        px[y0 + yy][pen + xx] = ink
            pen += len(g[0]) + 1
    return px


def twins(d):
    """Groups of tiles that are identical in the original and hold text: another area's piece list may use either one,
    so they must stay identical after the redraw."""
    g = collections.defaultdict(list)
    for t in range(len(d) // 32):
        g[bytes(d[32 * t:32 * t + 32])].append(t)
    return [v for k, v in g.items() if len(v) > 1 and any(get(k, 0, x, y) == INK for x in range(8) for y in range(8))]


def redrawn(d):
    out, seen = bytearray(d), {}
    shared = {t for group in twins(d) for t in group}
    for label in spec.TOWN_LABELS:
        text, cells = label[:2]
        rows = grid(cells)
        if len(label) > 2:
            spans = label[2]
        else:   # by default, the run of columns without a shared tile
            ok = [t not in shared for t in rows[0]]
            c0 = ok.index(True)
            c1 = c0 + (ok[c0:] + [False]).index(False)
            assert c1 == len(ok) or not any(ok[c1:]), f'{text!r}: shared tile inside the label, give its spans'
            spans = [(c0, c1)]
        px = draw(compose(d, rows), text, spans)
        for r in range(2):
            for c, t in enumerate(rows[r]):
                tile = bytes(sum(([px[8 * r + y][8 * c + x] for x in range(8)] for y in range(8)), []))
                assert seen.setdefault(t, tile) == tile, f'tile {t:#x} differs between bubbles ({text})'
                for y in range(8):
                    for x in range(8):
                        put(out, t, x, y, px[8 * r + y][8 * c + x])
    for group in twins(d):
        done = {bytes(out[32 * t:32 * t + 32]) for t in group if t in seen}
        assert len(done) <= 1, f'twin tiles {[hex(t) for t in group]} come out different'
        for t in group:
            if done and t not in seen:
                out[32 * t:32 * t + 32] = next(iter(done))
    return out


def stretched(px, ink, fill):
    """A 32 px name plate with 1 px ends, for a name the usual interior cannot hold: both caps move out to the tiles'
    edges (rows 0-11; the tail below stays). The left cap moves 1 px, the right cap 3, the middle is a blank column."""
    out = [list(row) for row in px]
    for y in range(12):
        row = [fill if v == ink else v for v in px[y]]
        out[y] = row[1:4] + row[3:26] + [row[9]] * 3 + row[26:29]
        assert len(out[y]) == 32
    return out


def signs(sheets):
    """BG signs and name plates (spec.TOWN_SIGNS): sheets {k: bytearray} edited in place."""
    for sg in spec.TOWN_SIGNS:
        rows = sg['grid']
        at = lambda t: (sg['sheet'] + (t >> 8), t & 255)
        orig = {k: bytes(d) for k, d in sheets.items()}
        px = [[get(orig[at(rows[y // 8][x // 8])[0]], at(rows[y // 8][x // 8])[1], x % 8, y % 8) for x in range(8 * len(rows[0]))] for y in range(8 * len(rows))]
        if sg.get('stretch'):
            px = stretched(px, sg.get('ink', INK), sg['fill'])
        if 'pixels' in sg:          # hand-drawn lettering in place of the font, top-left at the rect's corner
            x0, y0, x1, y1 = sg['rect']
            for y in range(y0, y1):
                for x in range(x0, x1):
                    if px[y][x] == sg['ink']:
                        px[y][x] = sg['fill']
            for y, row in enumerate(sg['pixels']):
                for x, v in enumerate(row):
                    if v == '#':
                        px[y0 + y][x0 + x] = sg['ink']
        else:
            draw(px, sg['text'], [(0, len(rows[0]))], sg.get('ink', INK), sg.get('fill'), False, sg.get('rect'))
        for r, row in enumerate(rows):
            for c, n in enumerate(row):
                k, t = at(n)
                o, d = orig[k], sheets[k]
                tile = [px[8 * r + y][8 * c + x] for y in range(8) for x in range(8)]   # the map names each tile, twins or not
                for y in range(8):
                    for x in range(8):
                        put(d, t, x, y, px[8 * r + y][8 * c + x])


def preview():
    rom = game.ROM.read_bytes()
    d = sheet(rom)
    e = redrawn(d)
    pal = [0, 0, 0, 255, 255, 255, 40, 90, 200, 250, 220, 0, 200, 30, 30, 255, 140, 0, 120, 120, 120, 0, 160, 0] + [255, 0, 255] * 6 \
        + [60, 0, 60, 0, 0, 0]
    pal += [0] * (768 - len(pal))
    img = Image.new('P', (2 * 90, 18 * len(spec.TOWN_LABELS)))
    img.putpalette(pal)
    for i, (text, cells, *_) in enumerate(spec.TOWN_LABELS):
        rows = grid(cells)
        for k, src in enumerate((d, e)):
            for y, row in enumerate(compose(src, rows)):
                for x, v in enumerate(row):
                    img.putpixel((k * 90 + x, 18 * i + y), v)
    out = game.REPO / 'reference/gfx/en'
    out.mkdir(parents=True, exist_ok=True)
    img.convert('RGB').resize((img.width * 4, img.height * 4), Image.NEAREST).save(out / 'town-labels.png')
    print('->', out / 'town-labels.png')


SHEET5 = None       # set by redraw.apply: sheet 5 after bubbles.shrink (the town resource's piece list changes with it)


def edited(rom):
    """{sheet: redrawn bytes} for every sheet that changes."""
    sheets = {SHEET: bytearray(SHEET5) if SHEET5 else redrawn(sheet(rom))}
    for sg in spec.TOWN_SIGNS:
        for row in sg['grid']:
            for t in row:
                sheets.setdefault(sg['sheet'] + (t >> 8), sheet(rom, sg['sheet'] + (t >> 8)))
    for ov in spec.TOWN_OVERLAYS:
        for row in ov['bg'][1]:
            for t in row:
                sheets.setdefault(ov['bg'][0] + (t >> 8), sheet(rom, ov['bg'][0] + (t >> 8)))
    orig = {k: bytes(sheet(rom, k)) for k in sheets}
    signs(sheets)
    overlays(sheets, orig)
    return sheets


def overlays(sheets, orig):
    """spec.TOWN_OVERLAYS: OBJ pixels that copy an old sign follow the redrawn sign."""
    for ov in spec.TOWN_OVERLAYS:
        k_obj, obj = ov['obj']
        k_bg, bg = ov['bg']
        n = 0
        for r, row in enumerate(obj):
            for c, t in enumerate(row):
                k, b = k_bg + (bg[r][c] >> 8), bg[r][c] & 255
                for y in range(8):
                    for x in range(8):
                        v = get(orig[k_obj], t, x, y)
                        if v and v == get(orig[k], b, x, y):
                            put(sheets[k_obj], t, x, y, get(sheets[k], b, x, y))
                            n += 1
        assert n > 32, f'overlay {obj} does not line up with {bg}'


def apply(rom: bytearray, free: int) -> int:
    for k, data in sorted(edited(rom).items()):
        data = bytes(data)
        blob = pack(data)
        assert unpack(blob) == data
        free = (free + 3) & ~3
        assert free + len(blob) <= spec.END and set(rom[free:free + len(blob)]) <= {0, 0xff}, f'{free:#x} is not free'
        rom[free:free + len(blob)] = blob
        struct.pack_into('<I', rom, spec.TILE_TABLE + 4 * k, free - spec.TILE_TABLE)
        print(f'town sheet {k}: {len(blob)} bytes at {free:#x}')
        free = (free + len(blob) + 3) & ~3
    return free


if __name__ == '__main__':
    {'preview': preview}[sys.argv[1]]()
