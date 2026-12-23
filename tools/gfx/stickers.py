#!/usr/bin/python3 -I
"""The Note Mode timetable's subject stickers (国 算 理 ...): 16x16 sprites, each its own byte-pair stream, 15 in a row from
game.STICKERS. A stream holds 16 header bytes, a 16-colour palette, 4 bytes, then four 4bpp tiles. Each is repainted with three
or fewer letters in its own ink and shadow colours and goes back in place. The same file in Shin Kisekae and Licca.

  stickers.py preview        before and after, 4x -> build/stickers.png"""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / 'text')]
import game  # noqa: E402
from bpe_pack import pack, unpack  # noqa: E402

PAL, TILES = 16, 52
WHITE = 0x7fff
SUBJECTS = ['ENG', 'MTH', 'SCI', 'SOC', 'MUS', 'PE', 'MOR', 'ART', 'HOM', 'LIF', 'ACT', 'INT', 'LAN', 'ELE', 'ETC']
LETTERS = {k: v.split() for k, v in {
    'A': '.##. #..# #..# #### #..# #..# #..#', 'C': '.### #... #... #... #... #... .###',
    'E': '#### #... #... ###. #... #... ####', 'F': '#### #... #... ###. #... #... #...',
    'G': '.### #... #... #.## #..# #..# .###', 'H': '#..# #..# #..# #### #..# #..# #..#',
    'I': '### .#. .#. .#. .#. .#. ###', 'L': '#... #... #... #... #... #... ####',
    'M': '#...# ##.## #.#.# #.#.# #...# #...# #...#', 'N': '#..# ##.# ##.# #.## #.## #..# #..#',
    'O': '.##. #..# #..# #..# #..# #..# .##.', 'P': '###. #..# #..# ###. #... #... #...',
    'R': '###. #..# #..# ###. #.#. #..# #..#', 'S': '.### #... #... .##. ...# ...# ###.',
    'T': '### .#. .#. .#. .#. .#. .#.', 'U': '#..# #..# #..# #..# #..# #..# .##.'}.items()}


def streams(rom):
    """(address, room, unpacked bytes) of the 15 stickers."""
    at = game.STICKERS
    for _ in SUBJECTS:
        room = 8 + struct.unpack_from('<I', rom, at)[0]
        data = unpack(bytes(rom[at:at + room]))
        assert len(data) == TILES + 134 and data[1:12].hex() == '010101010001010e003000', f'{at:#x} is not a sticker'
        yield at, room, data
        at = (at + room + 3) & ~3


def spot(x, y):
    return TILES + ((y >> 3) * 2 + (x >> 3)) * 32 + (y & 7) * 4 + (x & 7) // 2, 4 * (x & 1)


def pixels(d):
    return [[d[p] >> s & 15 for p, s in (spot(x, y) for x in range(16))] for y in range(16)]


def redrawn(d, text):
    old = [v for row in pixels(d) for v in row]
    pal = struct.unpack_from('<16H', d, PAL)
    back, *rest = sorted(set(old), key=old.count, reverse=True)
    ink = next(v for v in rest if pal[v] == WHITE)
    shadow = min((v for v in rest if v != ink), key=lambda v: sum(pal[v] >> s & 31 for s in (0, 5, 10)))
    pts, x = set(), 0
    for ch in text:
        g = LETTERS[ch]
        pts |= {(x + i, y) for y, row in enumerate(g) for i, c in enumerate(row) if c == '#'}
        x += len(g[0]) + 1
    x0, y0 = (16 - x) // 2, 4                       # x counts the shadow's column
    assert x <= 16, f'{text} is {x} px wide'
    out = bytearray(d)
    for y in range(16):
        for xx in range(16):
            here = (xx - x0, y - y0)
            v = ink if here in pts else shadow if (here[0] - 1, here[1] - 1) in pts else back
            p, s = spot(xx, y)
            out[p] = out[p] & ~(15 << s) | v << s
    return bytes(out)


def apply(rom):
    for (at, room, d), text in zip(list(streams(rom)), SUBJECTS):
        new = redrawn(d, text)
        blob = pack(new)
        assert unpack(blob) == new and len(blob) <= room, f'{text} packs to {len(blob)} bytes, room {room}'
        rom[at:at + len(blob)] = blob               # the header gives the length: what follows is never read
    print(f'timetable stickers: {len(SUBJECTS)}')


def preview():
    from PIL import Image
    rom = game.ROM.read_bytes()
    img = Image.new('RGB', (16 * len(SUBJECTS), 34), 'white')
    for n, ((_, _, d), text) in enumerate(zip(streams(rom), SUBJECTS)):
        pal = struct.unpack_from('<16H', d, PAL)
        for k, pic in enumerate((d, redrawn(d, text))):
            for y, row in enumerate(pixels(pic)):
                for x, v in enumerate(row):
                    img.putpixel((16 * n + x, 18 * k + y), tuple((pal[v] >> s & 31) * 255 // 31 for s in (0, 5, 10)))
    out = game.REPO / 'build/stickers.png'
    img.resize((img.width * 4, img.height * 4), Image.NEAREST).save(out)
    print(out)


if __name__ == '__main__':
    preview()
