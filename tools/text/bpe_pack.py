#!/usr/bin/python3 -I
"""Byte-pair *compressor* matching the game's decompressor (ROM 0x210; see bpe.py expand).

pack(data) -> b'[u32 csize][u32 dsize]' + blocks. A block is: pair table (runs: byte >127 skips (b-127) identity entries and is
followed by exactly one entry; byte n<=127 is followed by n+1 entries; an entry is `left` and, when left != index, `right`),
u16 big-endian packed length, packed bytes. Expansion uses a stack, so nesting depth is capped (MAXDEPTH) to keep it shallow.
Self-test: python3 -I tools/text/bpe_pack.py [dir-of-bin-files]  (round-trips every file through bpe.expand)."""
import pathlib, struct, sys
from collections import Counter
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from bpe import expand

MAXDEPTH = 28
BLOCK = 4096


def _block(data):
    seq = bytes(data)
    depth = {i: 0 for i in range(256)}
    pairs = {}  # code -> (left, right)
    used = set(seq)
    free = [c for c in range(256) if c not in used]
    while free:
        cnt = Counter(zip(seq, seq[1:]))
        for pair in cnt:
            if pair[0] == pair[1]:                      # a run of one byte: only pairs that do not overlap count
                cnt[pair] = seq.count(bytes(pair))
        best = None
        for (a, b), n in sorted(cnt.items(), key=lambda kv: -kv[1]):      # stable: the first pair met wins a tie
            if n < 3:
                break
            if 1 + max(depth[a], depth[b]) <= MAXDEPTH:
                best = (a, b); break
        if not best:
            break
        c = free.pop(0)
        a, b = best
        pairs[c] = best
        depth[c] = 1 + max(depth[a], depth[b])
        seq = seq.replace(bytes(best), bytes([c]))
    t = bytearray()
    ent = lambda i: bytes([i]) if i not in pairs else bytes(pairs[i])
    i = 0
    while i < 256:
        if i not in pairs:
            k = 0
            while i + k < 256 and i + k not in pairs and k < 128:
                k += 1
            t.append(127 + k); i += k
            if i < 256:
                t += ent(i); i += 1
        else:
            m = 0
            while i + m < 256 and i + m in pairs and m < 128:
                m += 1
            t.append(m - 1)
            for j in range(m):
                t += ent(i + j)
            i += m
    return bytes(t) + struct.pack('>H', len(seq)) + seq


def pack(data: bytes, block: int = BLOCK) -> bytes:
    body = b''.join(_block(data[i:i + block]) for i in range(0, len(data), block))
    return struct.pack('<II', len(body), len(data)) + body


def unpack(blob: bytes) -> bytes:
    cs, ds = struct.unpack_from('<II', blob)
    out, end = expand(blob, 8, cs)
    assert end == 8 + cs and len(out) == ds, (end, cs, len(out), ds)
    return out


if __name__ == '__main__':
    d = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parents[2] / 'reference/res/b03')
    n = a = b = 0
    for f in sorted(d.glob('*.bin'))[:int(sys.argv[2]) if len(sys.argv) > 2 else None]:
        raw = f.read_bytes(); blob = pack(raw)
        assert unpack(blob) == raw, f
        n += 1; a += len(raw); b += len(blob)
    print(f'{n} files round-trip; {a} -> {b} bytes ({b / a:.0%})')
