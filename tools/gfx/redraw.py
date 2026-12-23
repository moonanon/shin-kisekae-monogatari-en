#!/usr/bin/python3
"""Redraw the Japanese lettering in the game's pictures as English, at build time (nothing of the game's art is committed:
SPEC says where to clear and what to write; the picture comes from the player's own ROM).

  redraw.py preview [ID...]   draw the SPEC pictures -> reference/gfx/en/ID.png (+ ID-x4.png to look at)
  from redraw import apply; apply(rom)   used by tools/build.py: repack the redrawn pictures into free ROM space

A picture keeps its size and uses only its own palette. Each SPEC entry clears a box to a flat colour and writes text in
the project's own font (src/font/en-vwf.*, proportional, black = ink):
  box    (x0, y0, x1, y1) pixels, x1/y1 exclusive            text   the English
  fill   RGB to clear to (nearest palette colour), or None   fg     text colour RGB      shadow  RGB or None, drawn at +1,+1
  align  'left' | 'center' | 'right'                          dx, dy nudge in pixels
A SPEC item may also be a function img -> None (chunky letters drawn with letter.py, in the game's spec.py).
Pictures with lettering that is more than plain text (titles, curly or outlined logos) are drawn by hand into
reference/gfx/en/ID.png and committed as src/gfx/ID.png (changed pixels only) with `images.py take`.
Sprite sets outside the directory (the title logo) are handled by sprites.py and packed first by apply()."""
import json, struct, sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / 'text')]
import game  # noqa: E402
import images  # noqa: E402
import plates  # noqa: E402
import resources  # noqa: E402
import sprites  # noqa: E402
import tiles  # noqa: E402
import bubbles  # noqa: E402
from bpe_pack import pack, unpack  # noqa: E402

FONT = json.loads((game.REPO / 'src/font/en-vwf.json').read_text())
SHEET = Image.open(game.REPO / 'src/font/en-vwf.png').convert('L')
CAP_TOP, CAP_BOTTOM = 3, 11               # cap line and baseline rows in a 16-row cell

import spec  # noqa: E402  (this game's SPEC and free ROM range)
SPEC, FREE, END = spec.SPEC, spec.FREE, spec.END
WHITE, YELLOW = spec.WHITE, spec.YELLOW


def text_width(text):
    return sum(FONT['widths'][c] for c in text)


def glyph(c):
    n = ord(c) - FONT['first']
    return n % 16 * 8, n // 16 * 16


def nearest(img, rgb):
    pal = img.getpalette()
    return min(range(len(pal) // 3), key=lambda i: sum((pal[3 * i + k] - rgb[k]) ** 2 for k in range(3)))


def draw(img, item):
    px = img.load()
    x0, y0, x1, y1 = item['box']
    pal = img.getpalette()
    base = px[x1 - 3, (y0 + y1) // 2]
    if item.get('fill'):
        base = nearest(img, item['fill'])
    for y in range(y0, y1):
        for x in range(x0, x1):
            px[x, y] = base
    shadow = item.get('shadow')
    if shadow == 'dark':
        c = pal[3 * base:3 * base + 3]
        shadow = tuple(int(v * 0.82) for v in c)
    fg, sh = nearest(img, item['fg']), nearest(img, shadow) if shadow else None
    text = item['text']
    w = text_width(text)
    x = {'left': x0, 'center': x0 + (x1 - x0 - w) // 2, 'right': x1 - w}[item.get('align', 'left')] + item.get('dx', 0)
    top = y0 + (y1 - y0 - (CAP_BOTTOM - CAP_TOP + 1)) // 2 - CAP_TOP + item.get('dy', 0)
    for pass_, colour in ((1, sh), (0, fg)):
        if colour is None:
            continue
        pen = x
        for c in text:
            gx, gy = glyph(c)
            for yy in range(16):
                for xx in range(8):
                    if SHEET.getpixel((gx + xx, gy + yy)) < 128:
                        X, Y = pen + xx + pass_, top + yy + pass_
                        if x0 <= X < x1 and y0 <= Y < y1:
                            px[X, Y] = colour
            pen += FONT['widths'][c]
        assert x <= x0 + (x1 - x0) and pen - 1 + (1 if sh is not None else 0) <= x1, f'{text!r} is wider than its box {item["box"]}'
    return img


def redrawn(pic, name):
    img = images.decode(pic)
    for item in SPEC[name]:
        item(img) if callable(item) else draw(img, item)
    return img


def preview(*ids):
    rom = game.ROM.read_bytes()
    pics = dict(images.pictures(rom))
    out = game.REPO / 'reference/gfx/en'
    out.mkdir(parents=True, exist_ok=True)
    for name in ids or SPEC:
        img = redrawn(pics[name], name)
        img.save(out / f'{name}.png')
        img.convert('RGB').resize((img.width * 4, img.height * 4), Image.NEAREST).save(out / f'{name}-x4.png')
        print(name, '->', (out / f'{name}.png').relative_to(game.REPO))


def apply(rom: bytearray):
    """Repack every redrawn picture into free space and point its directory entry at it."""
    pics = dict(images.pictures(bytes(rom)))
    where = {}
    for bank in resources.banks(rom):
        for i, rel, start in resources.entries(rom, bank):
            where[f'b{bank[0]:02d}-{i:04d}'] = (start, i, rel)
    free = sprites.apply(rom, FREE)       # first: a sprite set's u16 word offset reaches only 256 KiB past its table
    for name in SPEC:
        data = images.encode(redrawn(pics[name], name), pics[name])
        blob = pack(data)
        assert unpack(blob) == data and free + len(blob) <= END, f'{name} does not fit at {free:#x}'
        assert set(rom[free:free + len(blob)]) <= {0, 0xff}, f'{free:#x} is not free'
        start, i, rel = where[name]
        assert rel & 1, f'{name} is stored raw'
        rom[free:free + len(blob)] = blob
        struct.pack_into('<I', rom, start + 4 * i, (free - start) | 1)
        free = (free + len(blob) + 3) & ~3
    for block in spec.TOWN_BLOCKS:
        name = 'b%02d-%04d' % block['res']
        start, i, rel = where[name]
        data = bytearray(resources.resource(bytes(rom), start, rel)[0])
        at = block['at']
        assert struct.unpack_from('<4H', data, at) == block['was'], f'{name}: not the expected map block'
        struct.pack_into('<4H', data, at, *block['new'])
        if block['res'] == spec.TOWN_RES:
            tiles.SHEET5, data, notes = bubbles.shrink(data, tiles.redrawn(tiles.sheet(bytes(rom))))
            data = bytearray(data)
            print('town bubbles: ' + '; '.join(notes))
        blob = pack(bytes(data))
        assert unpack(blob) == data and free + len(blob) <= END and set(rom[free:free + len(blob)]) <= {0, 0xff}
        rom[free:free + len(blob)] = blob
        struct.pack_into('<I', rom, start + 4 * i, (free - start) | 1)
        print(f'town map: {len(blob)} bytes at {free:#x}')
        free = (free + len(blob) + 3) & ~3
    if not getattr(spec, 'TOWN_BREATHE', False):
        breathe_off(rom)
    free = tiles.apply(rom, free)
    plates.apply(rom)
    print(f'pictures: {len(SPEC)} redrawn, {free - FREE} bytes at {FREE:#x}')
    assert free <= END


def breathe_off(rom):
    pulse = spec.TOWN_PULSE
    assert struct.unpack_from('<8I', rom, pulse['at']) == pulse['was'], 'not the expected bubble pulse table'
    struct.pack_into('<8I', rom, pulse['at'], *[0] * 8)
    slide = spec.TOWN_SLIDE
    assert rom[slide['at']:slide['at'] + 8] == slide['was'], 'not the expected bubble slide table'
    rom[slide['at']:slide['at'] + 8] = bytes(8)


if __name__ == '__main__':
    {'preview': preview}[sys.argv[1]](*sys.argv[2:])
