#!/usr/bin/python3
"""Dialogue into the ROM, word wrapped. English is src/text/en/*.json ({"resource:offset": markup}, except the labels and
auto.json); every copy of a repeated line gets the same English, unless src/text/en/own.json gives one record its own. The game's script finds lines by their offset, so no line moves: the
English is added after the resource and the Japanese is overwritten with a redirect to it (printer.py). Translators write plain sentences: newlines are placed
here, to our font's widths, and a full box continues on a new page. `insert.py --test` checks the wrapping.
Every line is checked as it goes in (check_text) and reported to checks.Report, which stops the build."""
import functools, json, multiprocessing, re, struct, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import checks  # noqa: E402
import game  # noqa: E402
import boxes  # noqa: E402
import joins  # noqa: E402
import printer  # noqa: E402
import resources  # noqa: E402
import wrap as layout  # noqa: E402
from bpe_pack import pack, unpack  # noqa: E402
from markup import decode  # noqa: E402

FREE, END = 0x800000, 0x1000000     # past the original 8 MB: the ROM is grown to 16 MB (a cartridge maps up to 32 MB)
# The box is 180 px, and the game breaks a line itself before a character that starts past 168.
BOXES = (180, 184, 208, 224)    # dialogue box widths measured in the game; the printer wraps to each
LINE, ROWS = 180 - printer.MARGIN, 3   # paging is worked out for the narrowest portrait box, so it fits every wider one
NAME_PX = printer.NAME_PX
TAG = re.compile(r'(\{[^}]*\})')

_, _w = printer.font()
WIDTH = dict(zip(printer.CHARS, _w)) | {' ': printer.SPACE}


@functools.lru_cache(maxsize=None)
def width(word):
    return sum(NAME_PX if t in ('{NAME}', '{CAT}') else 0 if t.startswith('{') else sum(WIDTH.get(c, 12) for c in t)      # ♥ ♪ ☆: the game's own, 12 px
               for t in TAG.split(word) if t)


def wrap_page(text):
    """One page of English -> list of pages, each at most ROWS lines at the narrowest box (LINE px). Lines are joined with
    spaces: the printer breaks them to the real width of the box it is in. A hard newline only keeps a word off a row of
    its own, in any box."""
    return list(_wrap_page(text, _gapped, _boxes))


@functools.lru_cache(maxsize=None)
def _wrap_page(text, gapped, judged):
    lines, cur = [], ''
    for word in text.split():
        assert width(word) <= LINE, f'{word!r} is wider than the box'
        if cur and width(cur) + printer.SPACE + width(word) > LINE:
            lines.append(cur)
            cur = word
        else:
            cur = f'{cur} {word}' if cur else word
    lines.append(cur)
    if len(lines) > 1 and ' ' not in lines[-1] and lines[-2].count(' ') > 0:     # no word alone on the last row
        head, _, moved = lines[-2].rpartition(' ')
        if width(f'{moved} {lines[-1]}') <= LINE:
            lines[-2:] = [head, f'{moved} {lines[-1]}']
    return tuple(' '.join(part) if gapped else breaks(part, judged) for part in (lines[i:i + ROWS] for i in range(0, len(lines), ROWS)))


def breaks(lines, judged):
    """The page with as few hard newlines as leave no word alone in the boxes `judged`: none, else the best single one, else the narrow
    box's own rows. Of equals, the one with the most even rows."""
    text = ' '.join(lines)
    if not any(alone(rows(text, box)) for box in judged):
        return text
    words = text.split()
    tries = ['\n'.join(lines)] + [' '.join(words[:k]) + '\n' + ' '.join(words[k:]) for k in range(1, len(words))]

    def cost(page):
        laid = [rows(page, box) for box in judged]
        ragged = sum((max(map(width, rs)) - width(r)) ** 2 for rs in laid for r in rs[:-1])
        return any(len(rows(page, box)) > ROWS for box in BOXES), sum(alone(rs) for rs in laid), ragged

    return min(tries, key=cost)


def alone(rs):
    """How many rows of a wrapped page hold a single word."""
    return sum(' ' not in r.strip() for r in rs if r.strip()) if len(rs) > 1 else 0


def unorphan(seg):
    """A layout (hard newlines) is kept, but a line of it that a box would wrap with one word alone gets its own breaks from
    the narrow box (wrap_page), when the page still fits in ROWS rows of every box."""
    if _gapped or not any(alone(rows(line, box)) for line in seg.split('\n') for box in _boxes):
        return seg
    out = []
    for line in seg.split('\n'):
        lead = line[:len(line) - len(line.lstrip())]
        body = line.strip()
        if not body or width(body) <= LINE:
            out.append(line)
            continue
        parts = wrap_page(body)
        if len(parts) != 1:
            return seg
        out.append(lead + '\n'.join(rows(parts[0], 180)))
    new = '\n'.join(out)
    if all(len(rows(new, box)) <= ROWS for box in BOXES):
        return new
    return seg


def rows(page, box):
    """The rows the printer makes of one page (text between {p} marks) in a box `box` px wide."""
    out, cur = [], ''
    for line in page.split('\n'):
        for word in line.split():
            if cur and width(cur) + printer.SPACE + width(word) > box - printer.MARGIN:
                out.append(cur)
                cur = word
            else:
                cur = f'{cur} {word}' if cur else word
        out.append(cur)
        cur = ''
    return out


GREETING = re.compile(r'Dear [\w-]+,')          # a letter's opening stands on a page of its own
END_MARKS = '.!?♪♥☆★…"”’)'


def ends_sentence(text):
    """Does this page end where a sentence ends (not on a comma, a colon or a bare word)?"""
    t = re.sub(r'(\{[^}]*\}|\s)+$', '', text)
    return bool(t) and (t[-1] in END_MARKS or bool(GREETING.fullmatch(TAG.sub('', t).strip())))


def sentences(text):
    """Split at sentence ends: a word ending in . ! ? (and closing marks) followed by a capital, a digit, a quote or a code."""
    out, cur = [], []
    words = text.split()
    for k, w in enumerate(words):
        cur.append(w)
        nxt = words[k + 1] if k + 1 < len(words) else ''
        if nxt and ends_sentence(w) and re.match(r'[A-Z0-9{"“‘(]', nxt):
            out.append(' '.join(cur))
            cur = []
    if cur:
        out.append(' '.join(cur))
    return out


def paginate(text):
    """Pages of at most ROWS rows that break between sentences; a sentence longer than a page splits where wrap_page puts it."""
    pages, cur = [], ''
    for sent in sentences(text):
        both = f'{cur} {sent}' if cur else sent
        if len(wrap_page(both)) == 1:
            cur = both
        else:
            if cur:
                pages.append(cur)
            cur = sent
    if cur:
        pages.append(cur)
    return [q for page in pages for q in wrap_page(page)]


_boxes = BOXES       # the boxes line breaks are judged in: the one the line opens in, where that is known
_gapped = False     # blue label style ({c:1002}) adds LABEL_GAP px a letter, which width() does not count: no tool-made hard breaks


def wrap(markup, box=None):
    """Pages are repacked: a {p} that does not end a sentence is dropped (the Japanese box broke there, English must not), then
    each stretch is paged between sentences. A {p} after a sentence end stays where the translator put it. A stretch with a
    newline in it is a layout and is not reflowed."""
    global _gapped, _boxes
    _boxes = (box,) if box else BOXES
    _gapped = '{c:1002}' in markup
    parts = re.split(r'(\{ask\})', markup)
    out = []
    for i, part in enumerate(parts):
        if i % 2:
            out.append(part)
            continue
        merged = []
        for seg in part.split('{p}'):
            if merged and not ends_sentence(merged[-1]) and '\n' not in merged[-1] + seg:
                merged[-1] += ' ' + seg.lstrip()
            else:
                merged.append(seg)
        lead, trail = part[:len(part) - len(part.lstrip())], part[len(part.rstrip()):]     # a fragment's edge spaces are part of the joined text
        body = '{p}'.join(unorphan(seg) if '\n' in seg else '{p}'.join(paginate(seg)) for seg in merged)
        body = body[len(lead):] if body.startswith(lead) else body         # a layout kept whole already holds its edges
        body = body[:len(body) - len(trail)] if trail and body.endswith(trail) else body
        out.append(lead + body + trail if part.strip() else part)   # a hard newline is a layout (a board, a list): kept as written
    return ''.join(out)


def records(d):
    """(start of the text area, end, [(offset, body)]) of an expanded dialogue resource, as dump_text.py reads it."""
    q = start = struct.unpack_from('<H', d, 4)[0]
    out = []
    while q < len(d) and d[q] and q + d[q] < len(d):
        body = d[q + 1:q + d[q] + 1]
        if body.find(0, max(0, len(body) - 4)) < 0:
            break
        out.append((q, body))
        q += d[q] + 1
    return start, q, out


def split(body):
    text = body[:body.find(0, max(0, len(body) - 4))].rstrip(b'\0')
    return text, body[len(text):]


def safe(s):
    """A made-up line (stress.py) that always wraps: words glued across a code get a space, and if one is still too wide the codes go."""
    s = re.sub(r'([^\s{}])((?:\{[cx]:[^}]*\})+)(?=[^\s{])', r'\1\2 ', s)
    try:
        wrap(s)
    except AssertionError:
        s = re.sub(r'\{[cx]:[^}]*\}', ' ', s)
        s = ' '.join(w if width(w) <= LINE else ' '.join(w[i:i + 10] for i in range(0, len(w), 10)) for w in s.split(' '))
    return s


def label_width(jp, en):
    """(width of the English label, room the Japanese took at 12 px a character)."""
    plain = lambda t: re.sub(r'\{[^}]*\}', '', t)
    return width(plain(en).replace('\n', ' ')), 12 * len(plain(jp).replace('\n', ''))


def load():
    en = {}
    for path in sorted((game.REPO / 'src/text/en').glob('*.json')):
        if path.stem not in ('auto', 'own') and not path.stem.startswith(('labels', 'system')):     # labels, system strings
            en.update(json.loads(path.read_text()))
    return en


def load_own():
    """{uid: English} for a record whose Japanese also stands elsewhere in another sense (the month 月 and the Moon)."""
    path = game.REPO / 'src/text/en/own.json'
    return json.loads(path.read_text()) if path.exists() else {}


def japanese(rom):
    """{uid: Japanese markup} of every record with Japanese in it, one uid for identical records."""
    out, seen = {}, set()
    for i, rel, start in resources.entries(rom, resources.banks(rom)[game.TEXT_BANK]):
        if rel & 1 and start + rel < len(rom) - 8:
            for q, body in records(resources.resource(rom, start, rel)[0])[2]:
                text = split(body)[0]
                if text not in seen and checks.JP.search(TAG.sub('', decode(text))):
                    seen.add(text)
                    out[f'{i:04d}:{q}'] = decode(text)
    return out


def check_text(report, uid, jp, en, raw, trial=False, width=None):
    """Gates on one record: its text (checks.line) and where the game will put it in every dialogue box (wrap.py). A trial's
    text is machine-made filler, so only its layout counts."""
    every = BOXES[:1] if trial else BOXES
    if not trial:
        checks.line(report, uid, jp, en)
    tall = max(ROWS, *(p.count('\n') + 1 for p in re.split(r'\{p\}|\{ask\}', jp.strip('\n'))))     # a board: the Japanese's own rows
    for box in every:
        if bad := layout.faults(raw, box, tall):
            report.fail('box', uid, f'{box} px box: ' + '; '.join(bad))
            break
    if trial:
        return
    pages = wrap(en, width).replace('{ask}', '{p}').split('{p}')
    for k, page in enumerate(pages):
        body = ' '.join(TAG.sub('', page).split())
        if k + 1 < len(pages) and body and ('\n' not in page or '\n' not in en) and not ends_sentence(page):     # the last may be a fragment
            report.fail('sentence', uid, f'page {k + 1} stops in the middle of a sentence: ...{body[-40:]}')
            break
    for box in (width,) if width else every:
        for page in layout.lay(raw, box):
            texts = [r[1].strip(b' ') for r in page]
            if len(page) > 1 and any(t and b' ' not in t for t in (texts[-1:] if '\n' in en else texts)):      # a layout's short lines are meant
                report.note(uid, f'{box} px box: a word alone on a row')
                return


def apply(rom: bytearray, encode, report, script=None):
    """Write the dialogue; returns {uid: the text bytes the ROM must now hold}. A line that cannot go in is reported and
    stays Japanese. script: {uid: English} instead of the committed English (a stress build)."""
    en = script if script is not None else load()
    bank = resources.banks(rom)[game.TEXT_BANK]
    res = {}
    for i, rel, start in resources.entries(rom, bank):
        if rel & 1 and start + rel < len(rom) - 8:     # the last few directory slots are not resources
            d = resources.resource(rom, start, rel)[0]
            res[i] = (d, start, records(d))
    lines = {(i, q): split(body)[0] for i, (_, _, (_, _, recs)) in res.items() for q, body in recs}
    by_line, source, coded = {}, {}, {}
    for uid, s in en.items():
        r, off = map(int, uid.split(':'))
        text = lines.get((r, off))
        if text is None:
            report.fail('id', uid, 'no such record in the game')
            continue
        if text in by_line and by_line[text] != s:
            report.fail('twice', uid, f'the same Japanese has other English at {source[text]}')
        by_line[text], source[text] = s, uid
    trial = script is not None
    opens = {(i, q): w for i, (d, _, (first, _, recs)) in res.items() for q, w in boxes.widths(d, first, recs).items()}
    shown = {}                                      # {Japanese: {box width or None: the first record shown in it}}
    for (i, q), text in lines.items():
        if text in by_line:
            shown.setdefault(text, {}).setdefault(opens.get((i, q)), f'{i:04d}:{q}')
    for text, s in by_line.items():
        for box, uid in shown[text].items():
            try:
                raw = encode(wrap(s, box))
            except (AssertionError, UnicodeEncodeError) as e:
                report.fail('box', source[text], str(e))
                break
            check_text(report, source[text] if len(shown[text]) == 1 else uid, decode(text), s, raw, trial, box)
            coded.setdefault(text, {})[box] = raw
    own, own_coded = {} if trial else load_own(), {}
    for uid, s in own.items():
        r, off = map(int, uid.split(':'))
        if (r, off) not in lines:
            report.fail('id', uid, 'no such record in the game (own.json)')
            continue
        own_coded[uid] = encode(wrap(s, opens.get((r, off))))
        check_text(report, uid, decode(lines[r, off]), s, own_coded[uid], width=opens.get((r, off)))
    if not trial:
        for i, (d, _, recs) in res.items():
            for _, pieces in joins.sentences(d, recs):
                joins.gate(report, lambda q: source.get(lines[i, q], f'{i:04d}:{q}'), pieces,
                           lambda q: own.get(f'{i:04d}:{q}', by_line.get(lines[i, q])))
                size = sum(joins.VALUE if q is None else len(max(coded.get(lines[i, q], {None: lines[i, q]}).values(), key=len))
                           if f'{i:04d}:{q}' not in own_coded else len(own_coded[f'{i:04d}:{q}']) for q in pieces)
                if size >= game.JOIN_ROOM:
                    report.fail('join', f'{i:04d}:{next(q for q in pieces if q is not None)}',
                                f'the joined sentence may take {size} bytes, its buffer holds {game.JOIN_ROOM - 1}')
    if len(rom) < END:
        rom.extend(b'\xff' * (END - len(rom)))
    todo, expected, left = {}, {}, 0
    for i, (d, start, (first, end, recs)) in res.items():
        left += sum(1 for _, b in recs if split(b)[0] not in coded and checks.JP.search(TAG.sub('', decode(split(b)[0]))))
        if not any(split(b)[0] in coded for _, b in recs):
            continue
        new = bytearray(d)
        added = {}                                  # identical lines of a resource share one copy
        for q, body in recs:
            text, tail = split(body)
            uid = f'{i:04d}:{q}'
            words = own_coded.get(uid, coded.get(text, {}).get(opens.get((i, q))))
            if words is None:
                continue
            eng = words + tail
            if len(body) >= 3:                      # redirect (3 bytes; the English ends in its own 00)
                at = added.get(eng)
                if at is None or (at - (q + 1)) % 2:
                    at = len(new) + (len(new) - (q + 1)) % 2      # the redirect counts in pairs of bytes
                delta = (at - (q + 1)) // 2
                if delta >= 0x8000 or at + len(eng) > 0xffff:
                    report.fail('room', uid, 'out of the redirect\'s reach or past the 64 kB a resource may be')
                    continue
                if added.get(eng) != at:
                    new += bytes(at - len(new)) + eng
                    added[eng] = at
                stub = bytes([2, 0x80 | delta >> 8, delta & 255])
            elif len(eng) > len(body):
                report.fail('room', uid, 'too short to redirect and the English does not fit')
                continue
            else:
                stub = eng
            new[q + 1:q + 1 + len(body)] = stub.ljust(len(body), b'\0')
            expected[uid] = words
        struct.pack_into('<H', new, 0, len(new))    # header: size of the resource
        todo[i] = (bytes(new), start)
    free = FREE
    with ProcessPoolExecutor(mp_context=multiprocessing.get_context('fork')) as pool:
        blobs = list(pool.map(pack, [new for new, _ in todo.values()], chunksize=4))
    for (i, (new, start)), blob in zip(todo.items(), blobs):
        assert unpack(blob) == new, f"resource {i}: pack round trip fails"
        assert free + len(blob) <= END, f"out of space at resource {i}: {free:#x}+{len(blob)} > {END:#x}"
        assert set(rom[free:free + len(blob)]) <= {0, 0xff}, f'{free:#x} is not free'
        rom[free:free + len(blob)] = blob
        struct.pack_into('<I', rom, start + 4 * i, (free - start) | 1)
        free = (free + len(blob) + 3) & ~3
    report.count('dialogue records still Japanese', left)
    print(f'dialogue: {len(expected)} records, {free - FREE} bytes at {FREE:#x}')
    return expected


if __name__ == '__main__' and '--test' in sys.argv:
    s = wrap('{c:120a}This is a fairly long sentence that has to wrap over more than one line of the box. '
             'And this one pushes it on to a second page, {NAME}.')
    assert all(width(r) <= LINE for page in s.split('{p}') for r in rows(page, 180)) and all(len(rows(page, 180)) <= ROWS for page in s.split('{p}'))
    assert s.startswith('{c:120a}This') and '{p}' in s
    print('ok')
