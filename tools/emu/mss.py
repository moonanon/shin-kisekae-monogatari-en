#!/usr/bin/env python3
"""Read a Mesen 2 .mss savestate: header + zlib frame + rom name + zlib state blob of `key\\0 <u32 size> <bytes>` fields.

    python3 -I reference/emu/mss.py <state.mss> [key ...]     # list fields, or dump the named ones to build/states/<name>/
    from mss import load, rom_name; s = load(path); s['memoryManager.workRam']
"""

import re
import sys
import zlib
from pathlib import Path

STATES = Path.home() / '.config' / 'Mesen2' / 'SaveStates'


def _after_frame(path) -> bytes:
    p = Path(path)
    d = (p if p.exists() else STATES / p.name).read_bytes()
    z = zlib.decompressobj()
    z.decompress(d[35:])  # video frame
    return z.unused_data  # <u32 len> rom name, 9 more bytes, then the zlib state blob


def rom_name(path) -> str:
    """The file name of the ROM the state was saved on (`base.sfc`, `eng-out-<time>.sfc`)."""
    rest = _after_frame(path)
    return rest[4 : 4 + int.from_bytes(rest[:4], 'little')].decode()


def load(path) -> dict[str, bytes]:
    rest = _after_frame(path)
    blob = zlib.decompress(rest[4 + int.from_bytes(rest[:4], 'little') + 9 :])
    fields, pos = {}, 0
    for m in re.finditer(rb'([a-zA-Z_][\w.\[\]]{2,60})\x00', blob):
        if m.start() < pos:
            continue
        size = int.from_bytes(blob[m.end() : m.end() + 4], 'little')
        fields[m.group(1).decode()] = blob[m.end() + 4 : m.end() + 4 + size]
        pos = m.end() + 4 + size
    return fields


def main() -> None:
    s = load(sys.argv[1])
    keys = sys.argv[2:]
    if not keys:
        for k, v in s.items():
            print(f'{len(v):8d} {k}')
        return
    out = Path(__file__).resolve().parents[2] / 'build' / 'states' / Path(sys.argv[1]).stem
    out.mkdir(parents=True, exist_ok=True)
    for k in keys:
        (out / f'{k}.bin').write_bytes(s[k])


if __name__ == '__main__':
    main()
