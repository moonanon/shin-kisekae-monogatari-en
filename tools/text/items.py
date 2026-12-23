#!/usr/bin/python3 -I
"""Note Mode's dress-up item names: 330 records of 28 bytes (u32 attributes, 20-byte name, u32 offset) at the start of a
compressed block at game.ITEMS['block']. English is src/text/en/labels-items.json ({record number: English}); it goes in as one-byte
ASCII, which the Note Mode printer draws through the hook in system.py. The block is repacked in place."""
import json, struct

import game
from bpe_pack import pack, unpack

N = game.ITEMS


def apply(rom, report):
    at = N['block']
    packed, size = struct.unpack_from('<II', rom, at)
    old = bytes(rom[at:at + 8 + packed])
    data = bytearray(unpack(old))
    assert len(data) == size
    en = json.loads((game.REPO / 'src/text/en/labels-items.json').read_text())
    for k, s in en.items():
        p = N['first'] + N['stride'] * int(k) + 4
        b = s.encode('ascii')
        if not 0 < len(b) <= 20 or not 0 <= int(k) < (size - N['first']) // N['stride']:
            report.fail('item', k, f'{s!r} is over 20 letters, or there is no such item')
            continue
        data[p:p + 20] = b.ljust(20, b'\0')
    for block in (4096, 6144, 8192, 3072):          # it goes back in place: take the first chunk size that fits
        new = pack(bytes(data), block)
        if len(new) <= len(old):
            break
    assert unpack(new) == data and len(new) <= len(old), f'item names pack to {len(new)} bytes, room {len(old)}'
    rom[at:at + len(old)] = new.ljust(len(old), b'\0')
    print(f'item names: {len(en)}, {len(new)} of {len(old)} bytes')
