#!/usr/bin/python3 -I
"""Dump the uncompressed [len][data][00] text records around the kana palette (ROM 0x7558a5) to src/text/records_raw.json.
Same layout and text codec as Licca-chan no Oshare Nikki (codec.py/kana.py are copies of Licca's)."""
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from codec import dec
repo = pathlib.Path(__file__).resolve().parents[2]
rom = next((repo / 'roms').glob('*.gba')).read_bytes()
LO, HI = int(sys.argv[1], 0) if len(sys.argv) > 1 else 0x7558a0, int(sys.argv[2], 0) if len(sys.argv) > 2 else 0x780000
recs = []; p = LO; skipped = 0
while p < HI:
    n = rom[p]
    if n and p + 1 + n < len(rom) and rom[p + 1 + n] == 0:
        recs.append({'offset': hex(p), 'len': n, 'text': dec(rom[p + 1:p + 1 + n]), 'hex': rom[p + 1:p + 1 + n].hex()}); p += n + 2
    else:
        skipped += 1; p += 1
(repo / 'src/text').mkdir(parents=True, exist_ok=True)
(repo / 'src/text/records_raw.json').write_text(json.dumps(recs, ensure_ascii=False, indent=1))
print(len(recs), 'records,', skipped, 'skipped bytes; last record ends', hex(p))
