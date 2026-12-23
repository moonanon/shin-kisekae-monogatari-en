"""GBA BIOS decompression (LZ77 type 0x10), with a strict validity check so it can scan a ROM for blobs."""


def lz77(rom: bytes, off: int, limit: int = 0x40000):
    """Decompress the stream at `off`; return (data, end_offset) or None if it is not a clean LZ77 stream."""
    if off + 4 > len(rom) or rom[off] != 0x10:
        return None
    size = rom[off + 1] | rom[off + 2] << 8 | rom[off + 3] << 16
    if size == 0 or size > limit:
        return None
    out = bytearray()
    p = off + 4
    n = len(rom)
    while len(out) < size:
        if p >= n:
            return None
        flags = rom[p]
        p += 1
        for bit in range(8):
            if len(out) >= size:
                break
            if flags & (0x80 >> bit):
                if p + 1 >= n:
                    return None
                b0, b1 = rom[p], rom[p + 1]
                p += 2
                ln = (b0 >> 4) + 3
                disp = ((b0 & 15) << 8 | b1) + 1
                if disp > len(out):
                    return None
                for _ in range(ln):
                    out.append(out[-disp])
            else:
                if p >= n:
                    return None
                out.append(rom[p])
                p += 1
    return bytes(out[:size]), p
