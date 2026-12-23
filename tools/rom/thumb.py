#!/usr/bin/python3
"""Disassemble Thumb code: tools/rom/thumb.py ADDR [LENGTH]. Literal-pool loads show the loaded value."""
import struct, sys
from pathlib import Path
import capstone
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import game  # noqa: E402

rom = game.ROM.read_bytes()
start = int(sys.argv[1], 16) & 0x1fffffe
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
md.skipdata = True
for i in md.disasm(rom[start:start + int(sys.argv[2], 0) if len(sys.argv) > 2 else start + 64], 0x08000000 + start):
    note = ''
    if i.mnemonic == 'ldr' and '[pc' in i.op_str:
        off = int(i.op_str.split('#')[1].rstrip(']'), 0) if '#' in i.op_str else 0
        a = ((i.address + 4) & ~3) + off - 0x08000000
        note = f'  ; ={struct.unpack_from("<I", rom, a)[0]:#010x}'
    print(f'{i.address:08x}  {i.mnemonic} {i.op_str}{note}')
