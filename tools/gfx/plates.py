#!/usr/bin/python3
"""Speaker name plates: the small hexagon above the dialogue box. Each is a sprite set (sprites.py) 48 px wide with the
name painted in. Here it is blanked, widened to 64 px and lettered in the chunky pixel letters, at build time from the
player's ROM. spec.PLATES lists the u16 word-offset table and which entry says what.

  plates.py preview     reference/gfx/en/plates.png (every plate, x4)
  from plates import apply; apply(rom)     (redraw.apply)

Every entry of the table is repacked into the space the originals took (the u16 offsets cannot reach free ROM)."""
import struct
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / 'text')]
import game  # noqa: E402
import spec  # noqa: E402
import sprites  # noqa: E402
from letter import chunky, notches, paint, shift  # noqa: E402
from bpe_pack import pack, unpack  # noqa: E402

W, OLD = 64, 48


def redrawn(d, name):
    """(sprite set 64 px wide reading `name`, its picture)."""
    img = sprites.decode(d)
    assert img.size == (OLD, 16), f'{name}: not a name plate'
    pal, px = img.getpalette()[:48], img.load()
    rgb = lambda i: pal[3 * i:3 * i + 3]
    near = lambda c: min(range(1, 16), key=lambda i: sum((a - b) ** 2 for a, b in zip(rgb(i), c)))
    at = spec.PLATES['blank']
    body = [px[at, y] for y in range(16)]     # a column with no lettering
    for x in range(at + 1, OLD - at):
        for y in range(16):
            px[x, y] = body[y]
    big = Image.new('P', (W, 16))
    big.putpalette(img.getpalette())
    big.paste(img.crop((0, 0, OLD // 2, 16)), (0, 0))
    for x in range(OLD // 2, W - OLD // 2):
        big.paste(img.crop((OLD // 2 - 1, 0, OLD // 2, 16)), (x, 0))
    big.paste(img.crop((OLD // 2, 0, OLD, 16)), (W - OLD // 2, 0))

    ink, w = chunky(name)
    assert w <= W - 12, f'{name!r} is too wide for a plate'
    ink = shift(ink, (W - w) // 2, spec.PLATES['top'])
    light, base = near((255, 255, 255)), rgb(body[8])
    paint(big, shift(ink, 1, 1), near([v * 55 // 100 for v in base]))
    paint(big, notches(ink), near([(v + 255) // 2 for v in base]))
    paint(big, ink, light)
    out = big.load()

    pal_at = struct.unpack_from('<H', d, 2)[0]
    _, _, (left, top, _, _) = sprites.layout(d)
    data = bytearray([2, d[1]]) + struct.pack('<H', 20)          # two 32x16 sprites, the left edge where it was
    for tile, x in ((0, left), (8, left + 32)):
        data += struct.pack('<BHBhh', 8, tile, 1 << 2 | 2, x, top)
    data += d[pal_at:pal_at + 32 * d[1]]
    for sx in (0, 32):
        for j in range(8):
            for y in range(8):
                for x in range(0, 8, 2):
                    X, Y = sx + j % 4 * 8 + x, j // 4 * 8 + y
                    data.append(out[X, Y] | out[X + 1, Y] << 4)
    return bytes(data), big


def entries(rom):
    """[(stream address, packed length)] for every table entry, and the end of the area they fill."""
    p, out = spec.PLATES, []
    for k in range(p['count']):
        a = p['table'] + 4 * struct.unpack_from('<H', rom, p['table'] + 2 * k)[0]
        out.append(a)
    ends = sorted(set(out))[1:] + [p['end']]
    end_of = dict(zip(sorted(set(out)), ends))
    return [(a, end_of[a] - a) for a in out], p['end']


def template(rom, ent, k):
    """The plate to letter entry k on: the one of its colour whose own name leaves the ends clear (long Japanese names
    reach the frame)."""
    return sprites.stream(rom, ent[next(t for t, ks in spec.PLATES['colours'].items() if k in ks)][0])


def apply(rom: bytearray):
    p = getattr(spec, 'PLATES', None)
    if not p:
        return
    ent, end = entries(bytes(rom))
    blobs = []
    for k, (a, n) in enumerate(ent):
        blob = bytes(rom[a:a + n])
        if k in p['names']:
            data = redrawn(template(rom, ent, k), p['names'][k])[0]
            blob = pack(data)
            assert unpack(blob) == data
        blobs.append(blob)
    at, free = {}, min(a for a, _ in ent)
    for k, blob in enumerate(blobs):
        if blob not in at:
            free = (free + 3) & ~3
            assert free + len(blob) <= end, f'name plates do not fit before {end:#x}'
            rom[free:free + len(blob)] = blob
            at[blob], free = free, free + len(blob)
        struct.pack_into('<H', rom, p['table'] + 2 * k, (at[blob] - p['table']) // 4)
    print(f'name plates: {len(p["names"])} redrawn, {end - free} bytes spare')


def preview():
    rom = game.ROM.read_bytes()
    ent, _ = entries(rom)
    names = spec.PLATES['names']
    sheet = Image.new('RGB', (4 * (W + 4), 20 * ((len(names) + 3) // 4)), (90, 90, 90))
    for i, (k, name) in enumerate(names.items()):
        sheet.paste(redrawn(template(rom, ent, k), name)[1].convert('RGB'), (i % 4 * (W + 4) + 2, i // 4 * 20 + 2))
    out = game.REPO / 'reference/gfx/en/plates.png'
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.resize((sheet.width * 4, sheet.height * 4), Image.NEAREST).save(out)
    print('->', out)


if __name__ == '__main__':
    {'preview': preview}[sys.argv[1]]()
