#!/usr/bin/env python3
"""Walk the game's resource directory ('DATA' container at ROM 0x155304) and expand every resource.

Directory: 8-byte header ('DATA', 'TMb\\0'), then 8-byte bank entries (id, type, u16 count, u32 offset from the container).
Bank type 2 = array of u32 offsets from the bank start; an entry with bit 0 set is a compressed resource
(bit cleared = raw). Compressed resource: u32 packed length, u32 unpacked size, then BPE blocks (bpe.py).

    python3 -I tools/text/resources.py --list            # banks and counts
    python3 -I tools/text/resources.py --dump DIR        # write DIR/bNN/iiii.bin (expanded) and index.tsv
"""
import argparse
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bpe import expand

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from game import ROM, DATA_BASE as BASE


def banks(rom):
    out = []
    for k in range(7):
        e = rom[BASE + 8 + k * 8:BASE + 16 + k * 8]
        out.append((k, e[1], e[2] | e[3] << 8, struct.unpack('<I', e[4:])[0]))
    return out


def entries(rom, bank):
    k, typ, count, off = bank
    start = BASE + off
    if typ != 2:
        return []
    return [(i, struct.unpack('<I', rom[start + 4 * i:start + 4 * i + 4])[0], start) for i in range(count)]


def resource(rom, start, rel):
    """Return (bytes, compressed?) for the entry whose offset word is `rel` in the bank starting at `start`."""
    comp = rel & 1
    p = start + (rel & ~1)
    if not comp:
        return None, False
    length, size = struct.unpack('<II', rom[p:p + 8])
    data, _ = expand(rom, p + 8, length)
    return data[:size], True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--dump', default='')
    a = ap.parse_args()
    rom = ROM.read_bytes()
    bs = banks(rom)
    if a.list or not a.dump:
        for b in bs:
            print(f'bank {b[0]} type {b[1]} count {b[2]} offset {b[3]:#x} (ROM {BASE + b[3]:#x})')
        return
    out = Path(a.dump)
    idx = []
    for b in bs:
        d = out / f'b{b[0]:02d}'
        d.mkdir(parents=True, exist_ok=True)
        for i, rel, start in entries(rom, b):
            try:
                data, comp = resource(rom, start, rel)
            except Exception as e:  # malformed entry
                idx.append(f'{b[0]}\t{i}\t{rel:#x}\terror {e}')
                continue
            if data is None:
                idx.append(f'{b[0]}\t{i}\t{rel:#x}\traw')
                continue
            (d / f'{i:04d}.bin').write_bytes(data)
            idx.append(f'{b[0]}\t{i}\t{start + (rel & ~1):#x}\t{len(data)}')
    (out / 'index.tsv').write_text('\n'.join(idx) + '\n')
    print(len(idx), 'entries ->', out)


if __name__ == '__main__':
    main()
