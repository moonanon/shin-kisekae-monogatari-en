#!/usr/bin/python3
"""The game's pictures: [w tiles][h tiles][bpp 4|8][palettes], palettes (16 BGR555 colours each), then w*h tiles in rows.

  images.py dump             every picture -> reference/gfx/jp/bNN-iiii.png (indexed PNG), catalog.tsv, sheet-NN.png
  images.py take ID...       after redrawing reference/gfx/en/ID.png: keep only the changed pixels, as src/gfx/ID.png
                             (transparent elsewhere), which is what gets committed and built in
  images.py check            every picture re-encodes to its own bytes

A redraw keeps the size and may use only the picture's own colours. For 4bpp pictures with several palettes, each
8x8 tile keeps the palette the PNG gives its pixels (index = palette*16 + colour)."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / 'text')]
import game  # noqa: E402
import resources  # noqa: E402

JP, EN, SRC = game.REPO / 'reference/gfx/jp', game.REPO / 'reference/gfx/en', game.REPO / 'src/gfx'


def parse(d):
    if len(d) < 36 or d[2] not in (4, 8) or not d[0] or not d[1] or not 1 <= d[3] <= 16:
        return None
    w, h, bpp, n = d[:4]
    if len(d) != 4 + 32 * n + w * h * 8 * bpp:
        return None
    return w, h, bpp, n


def pictures(rom):
    """(id, bytes) of every compressed or raw directory entry that is a picture."""
    out = []
    for bank in resources.banks(rom):
        for i, rel, start in resources.entries(rom, bank):
            try:
                if rel & 1:
                    d = resources.resource(rom, start, rel)[0]
                else:
                    p = start + rel
                    w, h, bpp, n = rom[p:p + 4]
                    d = rom[p:p + 4 + 32 * n + w * h * 8 * bpp]
            except Exception:
                continue
            if parse(d):
                out.append((f'b{bank[0]:02d}-{i:04d}', d))
    return out


def decode(d):
    w, h, bpp, n = parse(d)
    pal = []
    for k in range(16 * n):
        c = d[4 + 2 * k] | d[5 + 2 * k] << 8
        pal += [((c >> s & 31) * 255 + 15) // 31 for s in (0, 5, 10)]
    img = Image.new('P', (w * 8, h * 8))
    img.putpalette(pal)
    px, p = img.load(), 4 + 32 * n
    for t in range(w * h):
        for y in range(8):
            for x in range(8):
                v = d[p + y * 8 + x] if bpp == 8 else d[p + y * 4 + x // 2] >> (4 * (x & 1)) & 15
                px[(t % w) * 8 + x, (t // w) * 8 + y] = v
        p += 8 * bpp
    return img


def encode(img, original):
    """Picture bytes for an indexed image, keeping the original's header and palettes."""
    w, h, bpp, n = parse(original)
    assert img.size == (w * 8, h * 8) and img.mode == 'P', 'wrong size or not indexed'
    out, px = bytearray(original[:4 + 32 * n]), img.load()
    for t in range(w * h):
        vals = [px[(t % w) * 8 + x, (t // w) * 8 + y] for y in range(8) for x in range(8)]
        if bpp == 8:
            out += bytes(vals)
        else:
            out += bytes(vals[i] & 15 | (vals[i + 1] & 15) << 4 for i in range(0, 64, 2))
    return bytes(out)


def dump(rom):
    JP.mkdir(parents=True, exist_ok=True)
    pics, seen, rows, unique = pictures(rom), {}, [], []
    for name, d in pics:
        w, h, bpp, n = parse(d)
        same = seen.setdefault(d, name)
        rows.append(f'{name}\t{w * 8}x{h * 8}\t{bpp}\t{n}\t{"" if same == name else same}')
        if same == name:
            img = decode(d)
            img.save(JP / f'{name}.png')
            unique.append((name, img))
    (JP / 'catalog.tsv').write_text('id\tsize\tbpp\tpalettes\tsame as\n' + '\n'.join(rows) + '\n')
    x = y = rowh = page = 0
    sheet = draw = None
    for name, img in unique + [(None, None)]:
        if img is not None:
            cw, ch = max(img.width, 64) + 4, img.height + 14
            if x + cw > 1000:
                x, y, rowh = 0, y + rowh, 0
        if sheet is not None and (img is None or y + ch > 1200):
            sheet.save(JP / f'sheet-{page:02d}.png')
            page, sheet, x, y, rowh = page + 1, None, 0, 0, 0
        if img is None:
            break
        if sheet is None:
            sheet = Image.new('RGB', (1000, 1200), (90, 90, 90))
            draw = ImageDraw.Draw(sheet)
        draw.text((x, y), name, fill=(255, 255, 255))
        sheet.paste(img.convert('RGB'), (x, y + 12))
        x, rowh = x + cw, max(rowh, ch)
    print(len(pics), 'pictures,', len(unique), 'different,', page, 'sheets ->', JP.relative_to(game.REPO))


def take(rom, ids):
    SRC.mkdir(parents=True, exist_ok=True)
    pics = dict(pictures(rom))
    for name in ids:
        old, new = decode(pics[name]), Image.open(EN / f'{name}.png')
        assert new.mode == 'P' and new.size == old.size, f'{name}: must stay an indexed PNG of {old.size}'
        assert encode(new, pics[name])  # raises if it cannot be built
        a, b = old.convert('RGB').load(), new.convert('RGB').load()
        out = Image.new('RGBA', old.size, (0, 0, 0, 0))
        idx, op, changed = new.load(), out.load(), 0
        for y in range(old.height):
            for x in range(old.width):
                if a[x, y] != b[x, y] or old.load()[x, y] != idx[x, y]:
                    op[x, y] = (*b[x, y], 255)
                    changed += 1
        out.save(SRC / f'{name}.png')
        print(name, changed, 'pixels changed -> src/gfx')


def check(rom):
    bad = [n for n, d in pictures(rom) if encode(decode(d), d) != d]
    print(len(pictures(rom)), 'pictures,', len(bad), 'do not re-encode', bad[:10])
    sys.exit(bool(bad))


if __name__ == '__main__':
    rom = game.ROM.read_bytes()
    cmd = sys.argv[1]
    take(rom, sys.argv[2:]) if cmd == 'take' else dump(rom) if cmd == 'dump' else check(rom)
