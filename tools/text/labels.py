#!/usr/bin/python3 -I
"""The label tables (menus, wardrobe, item names). `labels.py` dumps them to src/text/labels_raw.json (gitignored,
[{id: "table:index", japanese}]). English goes in src/text/en/labels-NN.json ({id: English}); tools/build.py inserts it.

A table is a chain of [len][len bytes][00]; the game walks it by index from the start, so strings may grow and the
whole table may move (its offset in the resource directory is the only thing to change)."""
import json, struct, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import game  # noqa: E402
import resources  # noqa: E402
from markup import decode  # noqa: E402


def slot(rom, index):
    """(address of the directory's offset word, table start) for a raw entry of the label bank."""
    k, _, _, off = resources.banks(rom)[game.LABEL_BANK]
    start = game.DATA_BASE + off
    word = start + 4 * index
    return word, start + struct.unpack_from('<I', rom, word)[0]


def records(rom, index):
    p, out = slot(rom, index)[1], []
    while rom[p] and rom[p + 1 + rom[p]] == 0:
        out.append(bytes(rom[p + 1:p + 1 + rom[p]]))
        p += rom[p] + 2
    return out


if __name__ == '__main__':
    rom = game.ROM.read_bytes()
    out = [{'id': f'{t}:{i}', 'japanese': decode(r)} for t in game.LABEL_TABLES for i, r in enumerate(records(rom, t))]
    (game.REPO / 'src/text').mkdir(parents=True, exist_ok=True)
    (game.REPO / 'src/text/labels_raw.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(len(out), 'labels')
