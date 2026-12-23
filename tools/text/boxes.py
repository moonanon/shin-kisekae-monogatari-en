#!/usr/bin/python3 -I
"""Which dialogue box a script line opens in, read from the commands that show it.
game.BOX_OPENERS lists (pattern, width): the last two bytes a pattern matches are the line's offset. insert.py uses the width
to judge line breaks; a line with no known box, or one shown in two kinds of box, is judged in all of them."""
import re
import struct

import game


def widths(d, start, recs):
    """{record offset: box width} of an expanded dialogue resource whose text area begins at `start`."""
    seen = {}
    for pattern, width in getattr(game, 'BOX_OPENERS', ()):
        for m in re.finditer(pattern, d[:start], re.S):
            seen.setdefault(start + struct.unpack('<H', m[0][-2:])[0], set()).add(width)
    return {q: next(iter(seen[q])) for q, _ in recs if len(seen.get(q, ())) == 1}
