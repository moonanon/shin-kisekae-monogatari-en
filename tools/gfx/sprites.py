#!/usr/bin/python3
"""Sprite sets: an OBJ picture with its own sprite layout, stored as a BPE stream nested in a raw resource and found
through a table of u16 word offsets (not through the resource directory, so images.py never sees them). The title logo
is one.

Unpacked layout: u8 sprite count, u8 palette count, u16 offset of the palettes, then per sprite 8 bytes
(u8 tile count, u16 first tile, u8 shape<<2|size, s16 x, s16 y relative to the anchor), the palettes (16 BGR555 each),
then 4bpp tiles in 1D order.

  sprites.py dump            every SETS entry -> reference/gfx/jp/ID.png (indexed, sprites composed on a canvas)
  sprites.py take ID...      reference/gfx/en/ID.png -> src/gfx/ID.png (changed pixels only), as images.py take
  from sprites import apply  used by redraw.apply: draw src/gfx/ID.png over the original, repack, repoint the table

Pixels outside every sprite rectangle are not stored: lettering must stay inside the original sprites' area."""
import struct
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / 'text')]
import game  # noqa: E402
import spec  # noqa: E402
from bpe import expand  # noqa: E402
from bpe_pack import pack, unpack  # noqa: E402

JP, EN, SRC = game.REPO / 'reference/gfx/jp', game.REPO / 'reference/gfx/en', game.REPO / 'src/gfx'
SIZES = {0: [(8, 8), (16, 16), (32, 32), (64, 64)], 1: [(16, 8), (32, 8), (32, 16), (64, 32)],
         2: [(8, 16), (8, 32), (16, 32), (32, 64)]}


def where(rom, name):
    """(table, index, stream address): SETS[name] is (table address, index); the stream is table + 4 * u16."""
    table, i = spec.SETS[name]
    return table, i, table + 4 * struct.unpack_from('<H', rom, table + 2 * i)[0]


def stream(rom, addr):
    length, size = struct.unpack_from('<II', rom, addr)
    return bytes(expand(rom, addr + 8, length)[0][:size])


def layout(d):
    n, off = d[0], struct.unpack_from('<H', d, 2)[0]
    out = []
    for i in range(n):
        nt, t, ss, x, y = struct.unpack_from('<BHBhh', d, 4 + 8 * i)
        w, h = SIZES[ss >> 2][ss & 3]
        assert nt == w * h // 64
        out.append((t, w, h, x, y))
    x0, y0 = min(s[3] for s in out), min(s[4] for s in out)
    return out, off, (x0, y0, max(s[3] + s[1] for s in out), max(s[4] + s[2] for s in out))


def decode(d):
    sprites, off, (x0, y0, x1, y1) = layout(d)
    pal = []
    for k in range(16 * d[1]):
        c = d[off + 2 * k] | d[off + 2 * k + 1] << 8
        pal += [((c >> s & 31) * 255 + 15) // 31 for s in (0, 5, 10)]
    img = Image.new('P', (x1 - x0, y1 - y0))
    img.putpalette(pal)
    px, tiles = img.load(), off + 32 * d[1]
    for t, w, h, x, y in sprites:
        for j in range(w * h // 64):
            p = tiles + 32 * (t + j)
            for yy in range(8):
                for xx in range(8):
                    px[x - x0 + j % (w // 8) * 8 + xx, y - y0 + j // (w // 8) * 8 + yy] = d[p + yy * 4 + xx // 2] >> 4 * (xx & 1) & 15
    return img


def encode(img, d):
    sprites, off, (x0, y0, _, _) = layout(d)
    out, px, tiles = bytearray(d), img.load(), off + 32 * d[1]
    for t, w, h, x, y in sprites:
        for j in range(w * h // 64):
            p = tiles + 32 * (t + j)
            for yy in range(8):
                for xx in range(0, 8, 2):
                    X, Y = x - x0 + j % (w // 8) * 8 + xx, y - y0 + j // (w // 8) * 8 + yy
                    out[p + yy * 4 + xx // 2] = px[X, Y] & 15 | (px[X + 1, Y] & 15) << 4
    return bytes(out)


def dump(rom):
    JP.mkdir(parents=True, exist_ok=True)
    for name in spec.SETS:
        decode(stream(rom, where(rom, name)[2])).save(JP / f'{name}.png')
        print(name, '->', (JP / f'{name}.png').relative_to(game.REPO))


def take(rom, ids):
    SRC.mkdir(parents=True, exist_ok=True)
    for name in ids:
        old, new = decode(stream(rom, where(rom, name)[2])), Image.open(EN / f'{name}.png')
        assert new.mode == 'P' and new.size == old.size, f'{name}: must stay an indexed PNG of {old.size}'
        a, b, oi, ni = old.convert('RGB').load(), new.convert('RGB').load(), old.load(), new.load()
        out = Image.new('RGBA', old.size, (0, 0, 0, 0))
        op, changed = out.load(), 0
        for y in range(old.height):
            for x in range(old.width):
                if oi[x, y] != ni[x, y]:
                    # index 0 (transparent) is written as alpha 1 so that it differs from "unchanged"
                    op[x, y] = (*b[x, y], 255 if ni[x, y] else 1)
                    changed += 1
        out.save(SRC / f'{name}.png')
        print(name, changed, 'pixels changed -> src/gfx')


def redrawn(rom, name):
    """The original sprite set with src/gfx/name.png drawn over it (alpha 1 = transparent, else nearest colour)."""
    img = decode(stream(rom, where(rom, name)[2]))
    over = Image.open(SRC / f'{name}.png').convert('RGBA')
    pal = img.getpalette()[:48]
    px, ov = img.load(), over.load()
    for y in range(img.height):
        for x in range(img.width):
            r, g, b, a = ov[x, y]
            if a:
                px[x, y] = 0 if a == 1 else min(range(1, 16), key=lambda i: sum((pal[3 * i + k] - (r, g, b)[k]) ** 2 for k in range(3)))
    return img


def apply(rom: bytearray, free: int) -> int:
    """Repack every SETS entry that has a src/gfx overlay at `free`; repoint its table entry. Returns the next free address."""
    for name in spec.SETS:
        if not (SRC / f'{name}.png').exists():
            continue
        table, i, addr = where(rom, name)
        d = stream(rom, addr)
        data = encode(redrawn(rom, name), d)
        blob = pack(data)
        assert unpack(blob) == data
        free = (free + 3) & ~3
        rel = (free - table) // 4
        assert rel < 0x10000 and free + len(blob) <= spec.END, f'{name} cannot be reached from {table:#x} at {free:#x}'
        assert set(rom[free:free + len(blob)]) <= {0, 0xff}, f'{free:#x} is not free'
        rom[free:free + len(blob)] = blob
        struct.pack_into('<H', rom, table + 2 * i, rel)
        print(f'sprites: {name} {len(blob)} bytes at {free:#x}')
        free += len(blob)
    return (free + 3) & ~3


if __name__ == '__main__':
    rom = game.ROM.read_bytes()
    {'dump': lambda: dump(rom), 'take': lambda: take(rom, sys.argv[2:])}[sys.argv[1]]()
