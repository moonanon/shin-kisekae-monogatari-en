#!/usr/bin/python3 -I
"""The dialogue printer's own layout, step by step, on the encoded bytes (text/printer.py ASM: softwrap, typed, space, plus the
game's break before a character that starts past width - 12). insert.py decides where lines should go; this says where the game
will put them, so a mistake in one shows up against the other. `wrap.py --test` runs the self-checks."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import markup  # noqa: E402
import printer  # noqa: E402

_glyphs, _w = printer.font()
_map = printer.table()
ARGS = {0x17: 6, 0x19: 4}                    # length of a 02 nn code, where it is not 2 (nn < 10) or 3 (the reader's jump table)


def code_width(code):
    """Pen advance of a Shift-JIS code: ours, or the game's 12 px."""
    if code >> 8 in (0x81, 0x82):
        n = _map[(code >> 8 & 2) << 7 | code & 0xff]
        if n != 0xff:
            return _w[n]
    return 12


def _one(b):
    """A one-byte character's advance: digits and letters are ours, anything else is kana."""
    c = markup.SINGLE.get(b) or chr(b)
    try:
        if b < 0x80 and chr(b).isalnum():                               # Latin: the byte table maps 0x61-0x7a to letters, not kana
            return code_width(printer.sjis(chr(b)))
        return code_width(int.from_bytes(c.encode('cp932'), 'big')) if b in markup.SINGLE else 12
    except UnicodeEncodeError:                                          # the game's heart
        return 12


def _next(raw, i):
    """(bytes used, advance) of the character at i."""
    b = raw[i]
    if 0x81 <= b <= 0x98 and i + 1 < len(raw):
        return 2, code_width(b << 8 | raw[i + 1])
    return 1, _one(b)


def _softwrap(raw, i, x, box):
    """True if the space at i becomes a newline."""
    room, i = box - printer.MARGIN - x - printer.SPACE, i + 1
    while i < len(raw):
        b = raw[i]
        if b == 2:
            if raw[i + 1] < 0x10:
                return False
            if raw[i + 1] == 0x13:
                room -= printer.NAME_PX
                if room < 0:
                    return True
            i += 3
            continue
        if b <= 0x20:
            return False
        n, w = _next(raw, i)
        room -= w
        if room < 0:
            return True
        i += n
    return False


def lay(raw, box):
    """Encoded text -> pages of rows; a row is (px, text bytes, 'cut' if the game broke it inside a word)."""
    pages, rows, x, i, start, gap, cut = [], [], 0, 0, 0, 0, ''

    def row(end):
        nonlocal x, cut
        rows.append((x, bytes(raw[start:end]), cut))
        x, cut = 0, ''

    while i < len(raw) and raw[i]:
        b = raw[i]
        if b == 1 or (b == 0x20 and _softwrap(raw, i, x, box)):
            row(i)
            i += 1
            start = i
        elif b == 0x20:
            x += printer.SPACE
            i += 1
        elif b == 2:
            c = raw[i + 1]
            if c in (2, 3):
                row(i)
                pages.append(rows)
                rows = []
                i += 2
                start = i
                continue
            if c == 0x10:
                gap = printer.LABEL_GAP if raw[i + 2] == 2 else 0
            elif c == 0x13:
                x += printer.NAME_PX
            i += 2 if c < 0x10 else ARGS.get(c, 3)
        else:
            n, w = _next(raw, i)
            if x > box - 12:                 # the game's own break, wherever it falls
                cut = 'cut' if i > start and raw[i - 1] != 0x20 else ''
                row(i)
                start = i
            x += w + gap
            i += n
    if x or start < i:
        row(i)
    if rows:
        pages.append(rows)
    return pages


def faults(raw, box, most):
    """What goes wrong in a box `box` px wide with `most` rows."""
    out = []
    for n, page in enumerate(lay(raw, box), 1):
        if len(page) > most:
            out.append(f'page {n} needs {len(page)} rows of {most}')
        if any(r[2] for r in page):
            out.append(f'page {n}: a word is cut in the middle')
    return out


if __name__ == '__main__' and '--test' in sys.argv:
    full = lambda s: ''.join(c if c.isalnum() or c == ' ' else chr(ord(c) + 0xfee0) for c in s).encode('cp932')
    long = full('This is a fairly long line. It has to wrap over more than one row of the box')
    assert not faults(long, 180, 3) and len(lay(long, 180)[0]) == 3
    assert all(r[0] <= 180 - printer.MARGIN + printer.SPACE for r in lay(long, 180)[0])
    assert faults(b'W' * 40, 180, 3) == ['page 1: a word is cut in the middle']
    assert faults(b'A\1B\1C\1D', 180, 3) == ['page 1 needs 4 rows of 3']
    assert len(lay(b'A\2\2B', 180)) == 2
    print('ok')
