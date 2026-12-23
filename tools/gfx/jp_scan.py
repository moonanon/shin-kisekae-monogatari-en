#!/usr/bin/python3 -I
"""Find the game's own kana and kanji in pictures: every spot of a picture is compared with the shapes of the 12 px font.

    jp_scan.py rom [ROM]             the pictures of a built ROM (default: build/<rom> (en).gba)
    jp_scan.py shots PATH...         screenshots, or folders of them (build/drive/pa-*)

It finds text drawn with the game's font (stickers, screens nobody dumped). It misses hand-drawn lettering, the small kana
font and scaled sprites, so the contact sheets of `images.py dump` still need looking at. Exit code 1 on a find.
A find checked by eye and found to be art goes in src/gfx/jp-scan-allow.tsv (picture, letters, why); it is then listed
apart and does not fail the run."""
import collections, hashlib, json, os, struct, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / 'text')]
import game  # noqa: E402
import images  # noqa: E402

FONT = getattr(game, 'FONT12', game.NOTE['font']) - 0x08000000
W, H = 12, 11
SHAPES = None


def shapes():
    """{11 rows of 12 bits: character} for kana and kanji with enough ink to be told from art."""
    rom = game.ROM.read_bytes()
    at = struct.unpack_from('<I', rom, game.PRINTER['number'] + 0x20)[0] - 0x08000000     # the code -> glyph ranges
    out = {}
    ranges = []
    while (r := struct.unpack_from('<HH', rom, at))[0] != 0xffff and len(ranges) < 0x40:
        ranges.append(r)
        at += 4
    for (code, n), (_, end) in zip(ranges, ranges[1:]):
        for k in range(end - n):
            try:
                c = (code + k).to_bytes(2, 'big').decode('cp932')
            except UnicodeDecodeError:
                continue
            if not ('ぁ' <= c <= 'ヶ' or '一' <= c <= '鿿'):
                continue
            bits = int.from_bytes(rom[FONT + 17 * (n + k):FONT + 17 * (n + k) + 17], 'little')
            rows = tuple(bits >> W * y & 0xfff for y in range(H))
            if bits.bit_count() >= 20 and sum(map(bool, rows)) >= 7:
                out[rows] = c
    return out


def scan(pixels, w, h):
    """[(x, y, character)] in a list of colour numbers, row by row."""
    global SHAPES
    if SHAPES is None:
        found = shapes()
        SHAPES = found, {r[4] << 12 | r[5] for r in found}
    full, middle = SHAPES
    hits = []
    for colour, n in collections.Counter(pixels).items():
        if n < 20 or n > 0.7 * len(pixels):                # too little ink for a letter, or the background
            continue
        rows = [0] * (h + H)
        for y in range(h):
            row = pixels[y * w:(y + 1) * w]
            if colour in row:
                rows[y] = sum(1 << x for x, c in enumerate(row) if c == colour)
        for y in range(h - H + 1):
            a, b = rows[y + 4], rows[y + 5]
            if not a and not b:
                continue
            both = a | b
            for x in range(max(0, (both & -both).bit_length() - W), min(w - 8, both.bit_length())):
                if ((a >> x & 0xfff) << 12 | b >> x & 0xfff) in middle:
                    c = full.get(tuple(rows[y + k] >> x & 0xfff for k in range(H)))
                    if c:
                        hits.append((x, y, c))
    return sorted(hits, key=lambda t: (t[1], t[0]))


def one(job):
    name, img = job
    img = Image.open(img).convert('RGB').quantize(64) if isinstance(img, Path) else img
    return name, scan(list(img.getdata()), *img.size)


def main():
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == 'rom':
        rom = Path(args[0]) if args else game.REPO / 'build' / f'{game.ROM.stem} (en).gba'
        jobs = [(n, images.decode(d)) for n, d in images.pictures(rom.read_bytes())]
    else:
        files = [f for a in map(Path, args) for f in (sorted(a.glob('*.png')) if a.is_dir() else [a]) if f.name != 'sheet.png']
        same = {f.read_bytes(): f for f in files}
        jobs = [(f'{f.parent.name}/{f.name}', f) for f in same.values()]
    # The answer depends only on the picture and this file, so a picture already scanned is not scanned again.
    store = game.REPO / 'build/jp-scan.json'
    mine = hashlib.sha1(Path(__file__).read_bytes()).hexdigest()
    old = json.loads(store.read_text()) if store.exists() else {}
    done = old.get('done', {}) if old.get('tool') == mine else {}
    key = [hashlib.sha1(img.read_bytes() if isinstance(img, Path) else repr(img.size).encode() + img.tobytes()).hexdigest() for _, img in jobs]
    fresh = list({k: (k, img) for k, (_, img) in zip(key, jobs) if k not in done}.values())
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 4) * 3 // 4)) as pool:
        done.update(pool.map(one, fresh, chunksize=4))
    store.parent.mkdir(exist_ok=True)
    store.write_text(json.dumps({'tool': mine, 'done': done}))
    allow_file = game.REPO / 'src/gfx/jp-scan-allow.tsv'
    allow = {tuple(r.split('\t')[:2]) for r in allow_file.read_text().splitlines()[1:] if r} if allow_file.exists() else set()
    found = [(n, done[k]) for (n, _), k in zip(jobs, key) if done[k]]
    art = [n for n, hits in found if (n, ''.join(c for _, _, c in hits)) in allow]
    found = [(n, hits) for n, hits in found if n not in art]
    if art:
        print(f'allowed as art ({allow_file.name}): {", ".join(art)}')
    texts = {}
    for n, hits in found:
        texts.setdefault(''.join(c for _, _, c in hits), []).append((n, hits[0][:2]))
    for text, where in texts.items():
        print(f'{where[0][0]} at {where[0][1]}: {text[:80]}' + (f'   (and {len(where) - 1} more)' if len(where) > 1 else ''))
    print(f'{len(jobs)} pictures ({len(fresh)} not scanned before), {len(found)} with Japanese letters')
    sys.exit(bool(found))


if __name__ == '__main__':
    main()
