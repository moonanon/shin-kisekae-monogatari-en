#!/usr/bin/python3 -I
"""Throwaway English for `build.py --stress` (never released): every string as long as its box
can hold, with its id in front so a screenshot names its source, and every code of the Japanese kept."""
import json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import game  # noqa: E402
import insert  # noqa: E402

WORDS = 'Wow, my mammoth wardrobe must make women swoon with wonder every warm summer morning.'.split()
NAMES = ('WWWWW', 'MMMMM')                 # the longest names the entry takes, in the widest letters


def fill(uid, jp, en):
    """One dialogue record: each page filled to the last row of the narrowest box."""
    plain = re.sub(r'\{[^}]*\}|\s', '', jp)
    if '\n' in en or len(plain) < 12:      # a layout, a choice or a fragment: its own length, only the codes matter
        return en
    out = []
    for n, page in enumerate(insert.wrap(en).split('{p}')):
        body, tail = re.fullmatch(r'(.*?)((?:\{[^}]*\}|\s)*)', page, re.S).groups()
        body = ' '.join(([uid.replace(':', '.')] if n == 0 else []) + body.split())
        k = 0
        while len(insert.wrap_page(f'{body} {WORDS[k % len(WORDS)]}')) == 1:
            body += ' ' + WORDS[k % len(WORDS)]
            k += 1
        while len(insert.wrap_page(body.rstrip('.,') + '.')) > 1 and ' ' in body:
            body = body.rpartition(' ')[0]
        out.append(body.rstrip('.,') + '.' + tail)
    return '{p}'.join(out)


def script(records):
    """{uid: English} for every record with Japanese in it. records: {uid: Japanese markup}."""
    out = {}
    for uid, jp in records.items():
        # the codes of the Japanese round dummy words of about twice its length
        en = ''.join(t if t.startswith('{') else ' '.join((WORDS * 9)[:max(1, len(t) // 3)]) if t.strip() else ''
                     for t in re.split(r'(\{[^}]*\})', jp))
        out[uid] = fill(uid, jp, insert.safe(en))
    return out


def label(jp):
    """A label as wide as the Japanese it replaces."""
    room = 12 * len(re.sub(r'\{[^}]*\}|\s', '', jp))
    out = 'W'
    while insert.width(out + 'm') <= room:
        out += 'm'
    return out
