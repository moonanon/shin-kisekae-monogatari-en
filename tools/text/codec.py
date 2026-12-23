"""Decode the game's text bytes to a readable string; control and unknown bytes stay as <XX>."""
from kana import KANA, KATA

def dec(b):
    o = []; i = 0
    while i < len(b):
        c = b[i]
        if 0x81 <= c <= 0x98 and i + 1 < len(b):
            try: o.append(b[i:i + 2].decode('cp932')); i += 2; continue
            except UnicodeDecodeError: pass
        if c == 0x20 or 0x30 <= c <= 0x39 or 0x41 <= c <= 0x5a: ch = chr(c)
        elif c == 0xea: ch = 'ー'
        else: ch = KATA.get(c) or KANA.get(c) or '<%02X>' % c
        o.append(ch); i += 1
    return ''.join(o)
