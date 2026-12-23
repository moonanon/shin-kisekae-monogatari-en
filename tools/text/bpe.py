"""Byte-pair expansion used by the game (routine at ROM 0x08000238, Gage-style BPE, no header, blocks until the input
length is used up). One block: a pair table (runs of 'skip' counts, then per entry left byte, and the right byte only when
left != index), a big-endian 16-bit packed length, then that many packed bytes."""

import struct


def expand_block(src: bytes, p: int):
    """Expand the block at `p`; return (output, next_p)."""
    left = list(range(256))
    right = [0] * 256
    i = 0
    while i < 256:
        c = src[p]
        p += 1
        if c > 127:
            i += c - 127
            c = 0
        if i >= 256:
            break
        for _ in range(c + 1):
            left[i] = src[p]
            p += 1
            if left[i] != i:
                right[i] = src[p]
                p += 1
            i += 1
            if i >= 256:
                break
    n = src[p] << 8 | src[p + 1]
    p += 2
    end = p + n
    whole = [None] * 256                                # what each code expands to, worked out once a block

    def spell(b, above=()):
        if whole[b] is None:
            if left[b] == b:
                whole[b] = bytes([b])
            else:
                if b in above:
                    raise ValueError('a pair contains itself: not a packed block')
                whole[b] = spell(left[b], (*above, b)) + spell(right[b], (*above, b))
                if len(whole[b]) > 1 << 20:
                    raise ValueError('a pair expands to over 1 MB: not a packed block')
        return whole[b]

    packed = src[p:end]
    return b''.join([whole[b] or spell(b) for b in packed]), p + len(packed)


def expand(src: bytes, p: int, length: int):
    """Expand blocks from `p` until `length` input bytes are consumed."""
    end = p + length
    out = bytearray()
    while p < end:
        o, p = expand_block(src, p)
        out += o
    return bytes(out), p


def unpack(rom: bytes, p: int):
    """A stream with its [u32 packed size][u32 unpacked size] header; return (output, next_p, unpacked size)."""
    csize, dsize = struct.unpack_from('<II', rom, p)
    out, end = expand(rom, p + 8, csize)
    return out, end, dsize
