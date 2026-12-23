"""Game bytes <-> the markup translators see. Lossless: encode(decode(b)) == b for every dumped record (--check)."""
import re
from kana import KANA, KATA

# control/punctuation bytes shown as one character
SINGLE = {0x01: '\n', 0xea: 'ー', 0xeb: '…', 0xec: '・', 0xed: '「', 0xee: '」', 0xef: '（', 0xf0: '）',
          0xf1: '、', 0xf2: '。', 0xf3: '〜', 0xf4: '－', 0xf5: '♥', 0x7a: 'ヴ'}
NAMES = {b'\x02\x02': '{p}', b'\x02\x03': '{ask}', b'\x02\x13\x01': '{NAME}', b'\x02\x13\x02': '{CAT}'}


def decode(b):
    out, i = [], 0
    while i < len(b):
        c = b[i]
        if c == 2 and i + 1 < len(b):
            n = 2 if b[i + 1] < 0x10 else 3
            seq = bytes(b[i:i + n])
            out.append(NAMES.get(seq) or '{c:%s}' % seq[1:].hex())
            i += n
            continue
        if 0x81 <= c <= 0x98 and i + 1 < len(b):
            try:
                ch = bytes(b[i:i + 2]).decode('cp932')
                if ch.encode('cp932') == bytes(b[i:i + 2]) and ch not in SINGLE.values():
                    out.append(ch); i += 2
                    continue
            except UnicodeError:
                pass
        if c in SINGLE:
            out.append(SINGLE[c])
        elif c == 0x20 or 0x30 <= c <= 0x39 or 0x41 <= c <= 0x5a:
            out.append(chr(c))
        else:
            out.append(KATA.get(c) or KANA.get(c) or '{x:%02x}' % c)
        i += 1
    return ''.join(out)


_BACK = {**{v: bytes([k]) for k, v in KANA.items()}, **{v: bytes([k]) for k, v in KATA.items()},
         **{v: bytes([k]) for k, v in SINGLE.items()}, **{v: k for k, v in NAMES.items()}}


def encode(s):
    """Japanese markup back to bytes (the English encoder comes with the inserter)."""
    out = bytearray()
    for tok in re.findall(r'\{[^}]*\}|.', s, re.S):
        if tok in _BACK:
            out += _BACK[tok]
        elif tok.startswith('{c:'):
            out += b'\x02' + bytes.fromhex(tok[3:-1])
        elif tok.startswith('{x:'):
            out += bytes.fromhex(tok[3:-1])
        elif tok == ' ' or (tok.isascii() and tok.isalnum()):
            out += tok.encode()
        else:
            out += tok.encode('cp932')
    return bytes(out)
