#!/usr/bin/env python3
"""Sentences the game assembles from pieces: script lines with a name, item or number between them.

    python3 -I tools/text/joins.py            # every assembled sentence in English, ___ for what the game puts in
    python3 -I tools/text/joins.py --jp       # with the Japanese

The bytecode joins N pieces with `81 01 80 82 N`; a piece is a script line (`06` and its u16 offset) or code that yields a
string. Copies of a line share one English, so it serves every sentence it appears in: read them all together, and give
the odd one out its own in src/text/en/own.json.
gate() stops the build when a piece would touch its neighbour with no space ("I'll have the" + "Hamburger")."""
import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import game  # noqa: E402

JOIN = re.compile(rb'\x81\x01\x80\x82([\x02-\x0f])', re.S)
END = re.compile(rb'\x13\x00[\x00-\x03]|\x36\x00|\x81\x01\x80[\x82\x86]|\x81\x06\x00\x01', re.S)     # shown, a choice list, the next one
CODES = re.compile(r'\{(?!NAME|CAT)[^}]*\}')
GAP = 32                                      # the code that yields one value is shorter; past it stands another command
VALUE = 36                                    # most bytes a value takes (the longest item name is 33)
SUFFIX = re.compile(r'(day|G|pt)\b')              # pieces that belong to the word or number before them


def sentences(d, records):
    """[(offset in the code, [record offset or None for a value the game fills in])] of one expanded resource."""
    first, _, recs = records
    at = {q - first for q, _ in recs}
    code, out = d[:first], []
    for m in JOIN.finditer(code):
        i, gap, pieces = m.end(), 0, []
        stop = END.search(code, i)
        stop = stop.start() if stop else len(code)
        while i < stop and len(pieces) < m[1][0]:
            ref = struct.unpack_from('<H', code, i + 1)[0] if code[i] == 6 and i + 3 <= stop else None
            if gap > GAP:
                break
            if ref in at and (ref or not gap):      # a 0 inside a value's own arguments is no line
                pieces += [None] * (gap > 0) + [ref + first]
                i, gap = i + 3, 0
            else:
                i, gap = i + 1, gap + 1
        if gap > 1 and len(pieces) < m[1][0]:   # one byte is the closing 00
            pieces.append(None)
        if any(p is not None for p in pieces) and None in pieces:
            out.append((m.start(), pieces))
    return out


def gate(report, uid_of, pieces, english):
    """Report a piece that touches the value beside it. uid_of(offset) -> id, english(offset) -> its markup or None."""
    for k, q in enumerate(pieces):
        en = CODES.sub('', (english(q) or '').replace('{p}', '\n').replace('{ask}', '\n')) if q is not None else ''
        if not en.strip('.'):                   # nothing, or an opening "..."
            continue
        if k + 1 < len(pieces) and pieces[k + 1] is None and re.search(r'[\w,.;:!?]\Z', en):
            report.fail('join', uid_of(q), f'the game adds a word right after ...{en[-30:]!r}: end it with a space')
        if k and pieces[k - 1] is None and re.match(r'\w', en) and not SUFFIX.match(en):
            report.fail('join', uid_of(q), f'the game adds a word right before {en[:30]!r}: start it with a space')


def main():
    import insert
    import resources
    rom = game.ROM.read_bytes()
    en, own, found = insert.load(), insert.load_own(), {}
    for i, rel, start in resources.entries(rom, resources.banks(rom)[game.TEXT_BANK]):
        if rel & 1 and start + rel < len(rom) - 8:
            d = resources.resource(rom, start, rel)[0]
            recs = insert.records(d)
            found[i] = (d, recs, {q: insert.decode(insert.split(b)[0]) for q, b in recs[2]})
    shared = {text[q]: en[f'{i:04d}:{q}'] for i, (_, _, text) in found.items() for q in text if f'{i:04d}:{q}' in en}
    for i, (d, recs, text) in found.items():
        for at, pieces in sentences(d, recs):
            ids = ' '.join(str(q) for q in pieces if q is not None)
            words = [None if q is None else own.get(f'{i:04d}:{q}', shared.get(text[q], text[q])) for q in pieces]
            print(f'{i:04d}@{at:#06x} [{ids}]', ''.join(w if w is not None else '___' for w in words).replace('\n', '\\n'))
            if '--jp' in sys.argv:
                print('    ', ''.join('___' if q is None else text[q] for q in pieces).replace('\n', '\\n'))


if __name__ == '__main__':
    main()
