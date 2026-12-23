#!/usr/bin/python3
"""Town shop bubbles cut to their English: every one-row bubble gets the same padding around its label (spec.BUBBLE_PAD).

A bubble is OBJ cells on a 16 px map grid; each cell copies a run of the town
resource's piece list (sheet-5 tile numbers) to OBJ VRAM. The pixels a bubble shows are composed from its own pieces, the
plain interior columns to the right of the tail are cut until the label has BUBBLE_PAD px of fill on each side, the right
cap slides in, and the freed columns become transparent. The bubble's tiles then get their own sheet slots (shared bottom
tiles such as 0x13/0x16 are used by every bubble), taken from tiles that duplicate another once the Japanese is painted
out. Cells and map records are not moved.

  from bubbles import shrink; shrink(resource_bytes, sheet5) -> (new sheet5, new resource)
  bubbles.py preview     reference/gfx/en/town-bubbles.png (every bubble, before | after, x4)"""
import collections, struct, sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / 'text')]
import game  # noqa: E402
import spec  # noqa: E402
import tiles  # noqa: E402

DIMS = {(0, 0): (8, 8), (0, 1): (16, 16), (0, 2): (32, 32), (1, 0): (16, 8), (1, 1): (32, 8), (1, 2): (32, 16),
        (2, 0): (8, 16), (2, 1): (8, 32), (2, 2): (16, 32)}


def town(rom):
    import resources
    for bank in resources.banks(rom):
        if bank[0] == spec.TOWN_RES[0]:
            for i, rel, start in resources.entries(rom, bank):
                if i == spec.TOWN_RES[1]:
                    return bytearray(resources.resource(rom, start, rel)[0])


def records(res):
    """Type-1 OBJ records: (row, x, cell id)."""
    n, i, out = struct.unpack_from('<I', res, spec.TOWN_OBJ)[0], spec.TOWN_OBJ + 4, []
    end = i + n
    while i < end:
        if res[i] == 1:
            out.append((res[i + 2], res[i + 1], struct.unpack_from('<I', res, i + 4)[0] & 0x3ff))
            i += 8
        else:
            i += 4
    return sorted(out)


def cell(res, k):
    """(width px, first piece index) of cell k; height is 16 for every bubble cell."""
    c = struct.unpack_from('<H', res, spec.TOWN_CELLS + 2 * k)[0]
    w, h = DIMS[(c >> 12 & 3, c >> 10 & 3)]
    return w, h, c & 0x3ff


def groups(res):
    """Runs of 16 px tall cells side by side on one map row: [[cell ids]]."""
    out, prev = [], None
    for row, x, k in records(res):
        w, h, _ = cell(res, k)
        if h != 16:
            prev = None
            continue
        if prev and prev[0] == row and x == prev[1] and k not in out[-1]:
            out[-1].append(k)
        else:
            out.append([k])
        prev = (row, x + max(1, w // 16))
    return out


def grid(res, pieces, ids):
    """Two rows of piece positions (indexes into the piece list) for a bubble's cells."""
    rows = [[], []]
    for k in ids:
        w, _, t = cell(res, k)
        n = w // 8
        for r in range(2):
            rows[r] += [t + r * n + j for j in range(n)]
    return rows


def plain(px, x, fill):
    """A column of the interior: border, fill, border, no tail below."""
    col = [px[y][x] for y in range(len(px))]
    return fill in col and col.count(fill) >= 6


def cut(px, text, fill):
    """px with interior columns removed so the label has BUBBLE_PAD px of fill each side; -> (px, glyphs) or None."""
    w = len(px[0])
    y = 5
    xs = [x for x in range(w) if px[y][x] == fill]
    if not xs:
        return None
    x0, x1 = xs[0], xs[-1] + 1
    gs = next((g for g in (tiles.glyphs(text), tiles.glyphs(text, narrow=True)) if tiles.text_width(g) <= x1 - x0 - 2), None)
    if gs is None:
        return None
    n = (x1 - x0) - (tiles.text_width(gs) + 2 * spec.BUBBLE_PAD)
    cols = [tuple(px[yy][x] for yy in range(len(px))) for x in range(w)]
    ref = collections.Counter(cols[x] for x in range(x0, x1)).most_common(1)[0][0]    # the plain interior column
    drop = [x for x in range(x1 - 2, x0 + 1, -1) if cols[x] == ref][:max(n, 0)]   # any plain column, from the right
    if n < 0:                                    # grow into the cells' transparent right edge, a plain column at a time
        free = 0
        while free < w and all(row[w - 1 - free] == 0 for row in px):
            free += 1
        add = min(-n, free)
        if add:
            at = next(x for x in range(x1 - 2, x0, -1) if cols[x] == ref) + 1
            out = [row[:at] + [row[at - 1]] * add + row[at:w - add] for row in px]
            normal = tiles.glyphs(text)
            return out, normal if tiles.text_width(normal) <= x1 - x0 + add - 2 else gs
    if not drop:
        return px, gs                            # already as tight as it goes: only centred
    keep = [x for x in range(w) if x not in drop]
    return [[row[x] for x in keep] + [0] * len(drop) for row in px], gs


def write(px, gs, fill, top, ink=tiles.INK):
    y = 5
    xs = [x for x in range(len(px[0])) if px[y][x] == fill]
    x0, x1 = xs[0], xs[-1] + 1
    pen = x0 + (x1 - x0 - tiles.text_width(gs) + 1) // 2
    for g in gs:
        if g is None:
            pen += tiles.FONT['space']
            continue
        for yy, r in enumerate(g):
            for xx, ch in enumerate(r):
                if ch == '#':
                    assert px[top + yy][pen + xx] == fill, 'label runs over the edge'
                    px[top + yy][pen + xx] = ink
        pen += len(g[0]) + 1


def tile_of(px, r, c):
    return bytes(px[8 * r + y][8 * c + x] for y in range(8) for x in range(8))


def pack_tile(vals):
    return bytes(vals[2 * i] | vals[2 * i + 1] << 4 for i in range(32))


def bubbles(res, sheet5):
    """[(text, cell ids)] for every label in spec.TOWN_LABELS found on the map."""
    pieces = struct.unpack_from(f'<{spec.TOWN_PIECES_N}H', res, spec.TOWN_PIECES)
    first = {}
    for ids in groups(res):
        rows = grid(res, pieces, ids)
        first.setdefault(pieces[rows[0][0]], ids)
    out = []
    for text, cells, *_ in spec.TOWN_LABELS:
        ids = first.get(cells[0][0][0])
        if ids:
            out.append((text.replace('|', ' '), ids))
    return out


def shrink(res, sheet5, only=None):
    """-> (new sheet5 bytes, new resource bytes, report lines). `sheet5` is the redrawn sheet (English already in)."""
    res, d = bytearray(res), bytearray(sheet5)
    n = spec.TOWN_PIECES_N
    pieces = list(struct.unpack_from(f'<{n}H', res, spec.TOWN_PIECES))
    want, notes = {}, []                          # piece position -> 32-byte tile
    for text, ids in bubbles(res, d):
        if only and text not in only:
            continue
        rows = grid(res, pieces, ids)
        px = tiles.compose(d, [[pieces[p] for p in row] for row in rows])
        fills = collections.Counter(v for row in px for v in row if v not in (0, tiles.INK))
        fill = next(v for v, _ in fills.most_common() if v in (2, 4, 6))
        if fill == 6:                            # grey: a name and the shared 教室 (CLASS) cell, kept as tiles.py draws them
            continue
        top = min((y for y, row in enumerate(px) if tiles.INK in row), default=None)      # the label stays on its row
        if top is None:                          # not a label (a building sprite matched by its first tile)
            continue
        px = [[fill if v == tiles.INK else v for v in row] for row in px]
        got = cut(px, text, fill)
        if got is None:
            notes.append(f'{text}: kept (no room to cut)')
            continue
        px, gs = got
        try:
            write(px, gs, fill, top)
        except AssertionError as e:
            notes.append(f'{text}: kept ({e})')
            continue
        xs = [x for x in range(len(px[0])) if px[5][x] == fill]
        notes.append(f'{text}: {len(px[0]) - sum(1 for x in range(len(px[0])) if all(px[y][x] == 0 for y in range(16)))} px, '
                     f'pad {(xs[-1] + 1 - xs[0] - tiles.text_width(gs)) / 2:g}')
        for r in range(2):
            for c, p in enumerate(rows[r]):
                want[p] = pack_tile(tile_of(px, r, c))
    # tiles still named by pieces we do not touch keep their number; the rest of the sheet is free once duplicates merge
    content = lambda t: bytes(d[32 * t:32 * t + 32])
    kept = {}
    for p, t in enumerate(pieces):
        if p not in want and t not in spec.TOWN_SHEET_KEEP:
            kept.setdefault(content(t), t)
    for p, t in enumerate(pieces):
        if p not in want and t not in spec.TOWN_SHEET_KEEP:
            pieces[p] = kept[content(t)]
    used = set(pieces[p] for p in range(n) if p not in want) | set(spec.TOWN_SHEET_KEEP)
    pool = [t for t in range(256) if t not in used]
    have = {c: t for c, t in kept.items()}
    for p, c in sorted(want.items()):
        if c not in have:
            assert pool, 'sheet 5 has no free tile left'
            t = pool.pop(0)
            d[32 * t:32 * t + 32] = c
            have[c] = t
        pieces[p] = have[c]
    struct.pack_into(f'<{n}H', res, spec.TOWN_PIECES, *pieces)
    notes.append(f'{len(pool)} sheet-5 tiles still free')
    return bytes(d), bytes(res), notes


def preview():
    rom = game.ROM.read_bytes()
    res = town(rom)
    e = tiles.redrawn(tiles.sheet(rom))
    new, res2, notes = shrink(res, e)
    print('\n'.join(notes))
    p0 = struct.unpack_from(f'<{spec.TOWN_PIECES_N}H', res, spec.TOWN_PIECES)
    p1 = struct.unpack_from(f'<{spec.TOWN_PIECES_N}H', res2, spec.TOWN_PIECES)
    bs = bubbles(res, e)
    pal = [255, 0, 255, 255, 255, 255, 40, 90, 200, 250, 220, 0, 200, 30, 30, 255, 140, 0, 120, 120, 120, 0, 160, 0] \
        + [255, 0, 255] * 6 + [60, 0, 60, 0, 0, 0]
    pal += [0] * (768 - len(pal))
    img = Image.new('P', (2 * 90, 18 * len(bs)))
    img.putpalette(pal)
    for i, (text, ids) in enumerate(bs):
        rows = grid(res, p0, ids)
        for k, (src, pc) in enumerate(((e, p0), (new, p1))):
            for y, row in enumerate(tiles.compose(src, [[pc[p] for p in r] for r in rows])):
                for x, v in enumerate(row):
                    img.putpixel((k * 90 + x, 18 * i + y), v)
    out = game.REPO / 'reference/gfx/en/town-bubbles.png'
    img.convert('RGB').resize((img.width * 4, img.height * 4), Image.NEAREST).save(out)
    print('->', out)


if __name__ == '__main__':
    {'preview': preview}[sys.argv[1]]()
