#!/usr/bin/python3 -I
"""Build build/<rom name> (en).gba from your own ROM: our proportional font (text/printer.py), dialogue
(text/insert.py) and the label tables (src/text/en/labels-*.json). Needs clang and llvm (to assemble the printer).

Any fault the checks find stops the build (text/checks.py) and leaves no ROM. Test ROMs, never released:
  --stress   fill every box to its limit (text/stress.py)"""
import argparse, hashlib, json, struct, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / 'text'), str(HERE / 'gfx')]
import checks  # noqa: E402
import game  # noqa: E402
import insert  # noqa: E402
import items  # noqa: E402
import labels  # noqa: E402
import printer  # noqa: E402
import redraw  # noqa: E402
import stickers  # noqa: E402
import stress  # noqa: E402
import system  # noqa: E402
import walk  # noqa: E402
from markup import decode, encode  # noqa: E402


SEEN = game.REPO / 'src/text/windows-seen.json'      # {label id: [window widths in px]}, from tools/emu/playall.py
GRID_TABLE = getattr(game, 'GRID_TABLE', 5)          # labels 0-14 of this table are the name-entry letter grid


def english(s, grid=False, short=False):
    """Markup to game bytes: digits, capitals and space are one byte, anything else its Shift-JIS full-width form.
    grid (name entry): lowercase letters stay one byte (what it shows is what the name receives) and a space is the full-width one,
    which the printer advances like a cell (a one-byte space is a 4 px word gap and the cursor boxes then miss the cells)."""
    wide = {chr(c): chr(c + 0xfee0) for c in range(0x21, 0x7f)
            if not (chr(c).isdigit() or 'A' <= chr(c) <= 'Z' or ((grid or short) and 'a' <= chr(c) <= 'z'))}
    if grid:
        wide[' '] = '\u3000'
    wide.update({"'": '’', '"': '”', '~': '〜'})
    parts = []
    for i, piece in enumerate(__import__('re').split(r'(\{[^}]*\})', s)):
        parts.append(piece if i % 2 else piece.translate(str.maketrans(wide)))
    return encode(''.join(parts))


def check_label(report, key, jp, s, raw, seen):
    """A label's text, and its width: against the windows it was seen in (tools/emu/playall.py), else the Japanese's own.
    -> 1 if it is wider than the Japanese and nobody has seen its window."""
    checks.line(report, key, jp, s)
    if s.endswith('{ask}') or '{p}' in s or '\n' in s:
        return 0
    if key in seen:
        for box in seen[key]:
            if len(insert.layout.lay(raw, box)[0]) > 1:
                report.fail('label', key, f'wraps in its {box} px window')
        return 0
    w, room = insert.label_width(jp, s)
    if w > room:
        report.note(key, f'label {s!r} is {w} px, the Japanese {room} px; its window is not measured')
    return int(w > room)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--out', help='file name in build/')
    ap.add_argument('--stress', action='store_true')
    ap.add_argument('--accept', metavar='REASON', help='write the current problems into src/text/known-problems.json (a baseline)')
    a = ap.parse_args()
    trial = a.stress
    (game.REPO / 'build').mkdir(exist_ok=True)
    out = game.REPO / 'build' / (a.out or f'{game.ROM.stem} ({"en stress" if a.stress else "en"}).gba')
    original = game.ROM.read_bytes()
    if hashlib.md5(original).hexdigest() != game.MD5:
        sys.exit(f'{game.ROM.name} is not the expected dump (md5 {game.MD5})')
    out.unlink(missing_ok=True)                 # a build that stops leaves no ROM to be played by mistake
    rom, report = bytearray(original), checks.Report()
    ledger = checks.Ledger(rom)
    if a.stress:
        printer.DEFAULT_NAMES = stress.NAMES
    en = {}
    label_files = [p for p in (game.REPO / 'src/text/en').glob('labels-*.json') if p.stem != 'labels-items']      # items.py's
    for path in sorted(label_files, key=lambda p: (p.stem != 'labels-shared', p.stem)):   # shared phrases first: later files win
        en.update(json.loads(path.read_text()))
    free = game.FREE
    date = dict(getattr(game, 'DATE', {}))
    seen = json.loads(SEEN.read_text()) if SEEN.exists() else {}
    known, tables, wide, japanese = set(), {}, 0, 0
    squash = lambda t: t.replace(' ', '').replace('\u3000', '')
    by_jp = {}                                  # identical Japanese gets the same English wherever it is
    for t in game.LABEL_TABLES:
        for i, r in enumerate(labels.records(rom, t)):
            known.add(f'{t}:{i}')
            if f'{t}:{i}' in en:
                by_jp.setdefault(squash(decode(r)), en[f'{t}:{i}'])
    for key in set(en) - known:
        report.fail('id', key, 'no such label in the game')
    for t in game.LABEL_TABLES:
        recs = labels.records(rom, t)
        if not any(f'{t}:{i}' in en or squash(decode(r)) in by_jp for i, r in enumerate(recs)):
            continue
        new = bytearray()
        for i, r in enumerate(recs):
            b = r
            s = en.get(f'{t}:{i}') or by_jp.get(squash(decode(r)))
            grid = t == GRID_TABLE and i <= 14
            jp = decode(r)
            if a.stress and s and s != '@keep' and not grid and not checks.TAG.search(jp) and '\n' not in s:
                s = stress.label(jp)
            if s and s != '@keep':
                b = english(insert.wrap(s) if s.endswith('{ask}') else s, grid=grid)    # {ask}: a dialogue box
                if not grid and not trial:
                    wide += check_label(report, f'{t}:{i}', jp, s, b, seen)
            elif not s and checks.JP.search(checks.TAG.sub('', jp)):
                japanese += 1
            tables.setdefault(t, []).append(b)
            assert 0 < len(b) < 256, f'{t}:{i} is {len(b)} bytes'
            new += bytes([len(b)]) + b + b'\0'
        if t == date.get('table'):                   # labels the date line points at instead of the weekday kanji
            for k, text in enumerate((date['month_label'], date['day_label'], *date['months'])):
                b = english(text)
                tables[t].append(b)
                new += bytes([len(b)]) + b + b'\0'
                date['new'] = date.get('new', []) + [len(recs) + k]
            game.DATE['month_base'] = date['new'][2]                   # the label index of January
            assert rom[date['width']] == date['width_was'], f"{date['width']:#x} is not the month's width"
            rom[date['width']] = 0x80 | date['width_was']               # month as a name, by the hook in text/printer.py
            for key, label in (('month', 0), ('day', 1)):
                assert rom[date[key]] == date[key + '_was'], f'{date[key]:#x} is not the date label'
                rom[date[key]] = date['new'][label]
        new += b'\0'
        assert set(rom[free:free + len(new)]) <= {0, 0xff}, f'{free:#x} is not free'
        word, _ = labels.slot(rom, t)
        base = word - 4 * t
        rom[free:free + len(new)] = new
        struct.pack_into('<I', rom, word, free - base)
        print(f'table {t}: {len(new)} bytes at {free:#x}')
        free = (free + len(new) + 3) & ~3
    if 'day_x' in date:
        assert rom[date['day_x']] == date['day_x_was'], f"{date['day_x']:#x} is not the weekday line's x"
        rom[date['day_x']] = date['day_x_to']
    report.count('labels still Japanese', japanese)
    if not trial:
        report.count('labels wider than the Japanese in a window nobody has seen', wide)
    ledger.step('labels', rom, report)
    short = lambda s: english(s, short=True)        # dialogue: one byte a letter, so a resource stays small
    script = stress.script(insert.japanese(rom)) if a.stress else None
    expected = insert.apply(rom, short, report, script)
    ledger.step('dialogue', rom, report)
    system.apply(rom, system.latin, report)
    ledger.step('system strings', rom, report)
    items.apply(rom, report)
    ledger.step('item names', rom, report)
    printer.apply(rom)
    ledger.step('printer', rom, report)
    redraw.apply(rom)
    stickers.apply(rom)
    ledger.step('pictures', rom, report)
    walk.check(bytes(rom), original, expected, tables, report, out.with_suffix('.strings.json'))
    ledger.write(game.REPO / 'build/changes.txt')
    if a.accept:
        report.accept(a.accept)
    if not report.finish(stop=not trial):
        sys.exit(1)
    out.write_bytes(rom)
    print(out.name, hashlib.md5(rom).hexdigest())


if __name__ == '__main__':
    main()
