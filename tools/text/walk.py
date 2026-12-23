#!/usr/bin/python3 -I
"""Read a built ROM back the way the game does: every directory entry, label table, redirect and pointer is followed to its
string and the string to its terminator, and what is there is compared with what the build meant to write. This is the gate
for "English that did not reach the ROM" and for a string that runs on past its end. Called by tools/build.py; it also writes
build/<rom>.strings.json ({'names': {text bytes: id}, 'english': [text bytes]}), which tools/emu/playall.py uses to name the strings it sees."""
import json, struct, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import game  # noqa: E402
import insert  # noqa: E402
import labels  # noqa: E402
import resources  # noqa: E402
import wrap  # noqa: E402


def follow(d, p):
    """Follow 02 8x yy from p to the text; None if it leaves the resource."""
    while p + 2 < len(d) and d[p] == 2 and d[p + 1] & 0x80:
        p += ((d[p + 1] & 0x7f) << 8 | d[p + 2]) * 2
    return p if p < len(d) else None


def end_of(d, p):
    """The terminator of the string at p, stepping over codes whole (an argument may be 00); -1 if there is none."""
    while p < len(d):
        if d[p] == 0:
            return p
        if d[p] == 2 and p + 1 < len(d):
            p += 2 if d[p + 1] < 0x10 else wrap.ARGS.get(d[p + 1], 3)
        else:
            p += 2 if 0x81 <= d[p] <= 0x98 else 1
    return -1


def dialogue(rom, before):
    """{uid: bytes up to the terminator, or None if it never ends} for every record of the original's dialogue."""
    out = {}
    for i, rel, start in resources.entries(rom, resources.banks(rom)[game.TEXT_BANK]):
        if i not in before:
            continue
        d = resources.resource(rom, start, rel)[0]
        for q in before[i]:
            p = follow(d, q + 1)
            end = end_of(d, p) if p is not None else -1
            out[f'{i:04d}:{q}'] = bytes(d[p:end]) if end >= 0 else None
    return out


def check(rom, original, expected, tables, report, names_to):
    """expected: {uid: bytes} dialogue the build wrote; tables: {table: [records]} it meant to be in each label table."""
    before = {}
    for i, rel, start in resources.entries(original, resources.banks(original)[game.TEXT_BANK]):
        if rel & 1 and start + rel < len(original) - 8:
            before[i] = {q: body for q, body in insert.records(resources.resource(original, start, rel)[0])[2]}
    found = dialogue(rom, before)
    names, english = {}, {b.hex() for b in expected.values()}
    for uid, b in found.items():
        i, q = map(int, uid.split(':'))
        if b is None:
            report.fail('walk', uid, 'the string has no end inside its resource')
            continue
        names.setdefault(b.hex(), uid)
        want = expected.get(uid)
        if want is not None and b != want:
            report.fail('walk', uid, f'the ROM holds {b[:30]!r}, the build meant {want[:30]!r}')
        elif want is None and b != before[i][q][:end_of(before[i][q], 0)]:
            report.fail('walk', uid, 'the Japanese record changed and no English was meant for it')
    for t, want in tables.items():
        got = labels.records(rom, t)
        if got != want:
            report.fail('walk', f'table {t}', f'{len(got)} labels in the ROM, {len(want)} meant, or their text differs')
    old_labels = {r for t in game.LABEL_TABLES for r in labels.records(original, t)}
    for t in game.LABEL_TABLES:
        for n, r in enumerate(labels.records(rom, t)):
            names.setdefault(r.hex(), f'{t}:{n}')
            if r not in old_labels:
                english.add(r.hex())
    for x in range(0, game.SYSTEM['sites_below'], 4):       # system strings moved to free ROM end in there
        v = struct.unpack_from('<I', rom, x)[0] - 0x08000000
        if game.SYSTEM['free'] <= v < game.SYSTEM['end'] and rom.find(0, v, game.SYSTEM['end']) < 0:
            report.fail('walk', f'{x:#x}', 'a system string runs out of its area')
    names_to.write_text(json.dumps({'names': names, 'english': sorted(english)}))
    print(f'walked {len(found)} dialogue records and {sum(len(labels.records(rom, t)) for t in game.LABEL_TABLES)} labels')
