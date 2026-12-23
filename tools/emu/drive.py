#!/usr/bin/env python3
"""Drive the game headless to a screen by name: a base savestate plus named routes (button presses), played in Mesen 2
with tools/emu/drive.lua, one contact sheet of the distinct screens per run.

    python3 -I tools/emu/drive.py --wait 300 start --save title          # power on, wait 300 frames, press Start, save
    python3 -I tools/emu/drive.py --base title a a down a                # from a saved state
    python3 -I tools/emu/drive.py --base title --dump wram,vram none     # no press, dump WRAM and VRAM
    python3 -I tools/emu/drive.py --list

Output: build/drive/<name>/sheet.png (a shot just before each press and at the end), u<n>.png, end.png, log.txt.
States live in reference/emu/states/<name>.mss (gitignored). `--save NAME` writes one at the end of the run. The base
`boot` is no state: power-on, `--wait` frames of waiting before the first press.
A word that isn't a route is a button (a b start select up down left right; `none` waits one slot).
Routes marked `?` in --list are not verified yet: check the sheet and fix the table.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
OUT = REPO / 'build' / 'drive'
STATES = REPO / 'reference' / 'emu' / 'states'
BUTTONS = {'none', 'a', 'b', 'l', 'r', 'start', 'select', 'up', 'down', 'left', 'right'}
sys.path.insert(0, str(HERE.parent))
import game  # noqa: E402
from game import ROM  # noqa: E402

# name -> (presses, verified, what it shows). Fill in as screens are mapped.
ROUTES: dict[str, tuple[str, bool, str]] = {
    'ok': ('a', False, 'confirm (check whether this game confirms with A or Start)'),
    'back': ('b', False, 'cancel'),
}

# RAM map (once found): CPU-bus addresses (gameboyMemory): 0xC000-0xDFFF WRAM.
# name -> (--set values, what). Empty until the stat block is located.
CHEATS: dict[str, tuple[str, str]] = {}
ROUTES.update(getattr(game, 'ROUTES', {}))     # each game's own, in tools/game.py
CHEATS.update(getattr(game, 'CHEATS', {}))


def expand(words: list[str]) -> list[str]:
    out = []
    for w in words:
        if w in ROUTES:
            out += [p for p in ROUTES[w][0].split(',') if p]
        elif w in BUTTONS:
            out.append(w)
        else:
            raise SystemExit(f'{w!r} is neither a route (--list) nor a button')
    return out


def newest_rom() -> Path:
    built = sorted((REPO / 'build').glob('*(en).gba'), key=lambda p: p.stat().st_mtime)
    return built[-1] if built else ROM


def sheet(run: Path, cols: int = 4) -> Path | None:
    shots = sorted(run.glob('u*.png'), key=lambda p: int(p.stem[1:])) + sorted(run.glob('end.png'))
    if not shots:
        return None
    w, h = 240, 160
    img = Image.new('RGB', (w * cols, h * ((len(shots) + cols - 1) // cols)))
    for i, p in enumerate(shots):
        img.paste(Image.open(p).convert('RGB').resize((w, h), Image.NEAREST), ((i % cols) * w, (i // cols) * h))
    img.save(run / 'sheet.png')
    return run / 'sheet.png'


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('words', nargs='*')
    ap.add_argument('--base', default='boot', help='state in reference/emu/states/ (default boot = power-on)')
    ap.add_argument('--every', type=int, default=30, help='frames per press slot (default 30)')
    ap.add_argument('--hold', type=int, default=4, help='frames each press is held (default 4)')
    ap.add_argument('--wait', type=int, default=10, help='frames before the first press (default 10)')
    ap.add_argument('--tail', type=int, default=3, help='empty slots after the last press (default 3)')
    ap.add_argument('--frames', type=int, default=0, help='run this many frames in all (overrides --tail)')
    ap.add_argument('--shot', type=int, default=0, help='also shoot every N frames')
    ap.add_argument('--rom', default='', help='ROM (default: newest build/*.gba, else the original)')
    ap.add_argument('--jp', action='store_true', help='play the original ROM even if a build exists')
    ap.add_argument('--save', default='', metavar='NAME', help='write reference/emu/states/NAME.mss at the end')
    ap.add_argument('--set', default='', metavar='ADDR=VAL,...', help='RAM writes once after the state loads '
                    '(hex bus address, 0x02000000 = EWRAM, decimal or 0x value, :h/:w for 16/32 bits, default 8)')
    ap.add_argument('--poke', default='', metavar='ADDR=VAL,...', help='RAM writes every frame')
    ap.add_argument('--cheat', default='', metavar='NAME,...', help='preset --set values: ' + (', '.join(CHEATS) or 'none yet'))
    ap.add_argument('--watch', default='', help='LO-HI: log bus writes to that hex range to <run>/watch.log')
    ap.add_argument('--rwatch', default='', help='LO-HI: log bus reads of that hex range (runs) to <run>/rwatch.log')
    ap.add_argument('--exec', default='', dest='xaddr', help='ADDR: log each execution of that hex address to <run>/exec.log')
    ap.add_argument('--textlog', action='store_true', help='log every string shown, with its window, to <run>/text.log')
    ap.add_argument('--dump', default='', metavar='ewram,iwram,vram,pal,oam,sram,rom', help='write these memories at the end')
    ap.add_argument('--name', default='', help='run directory name (default: from the words)')
    ap.add_argument('--list', action='store_true')
    a = ap.parse_args()
    if a.list:
        for name, (seq, ok, what) in ROUTES.items():
            print(f"{name:16s} {'' if ok else '?'} {seq if len(seq) < 40 else seq[:37] + '...':40s} {what}")
        for name, (sets, what) in CHEATS.items():
            print(f'--cheat {name:12s} {what}')
        return
    presses = expand(a.words)
    sets = [a.set] if a.set else []
    for c in filter(None, a.cheat.split(',')):
        if c not in CHEATS:
            raise SystemExit(f'unknown --cheat {c} (known: {", ".join(CHEATS) or "none"})')
        sets.append(CHEATS[c][0])
    state = ''
    if a.base != 'boot':
        state = str(STATES / f'{a.base}.mss')
        if not Path(state).exists():
            raise SystemExit(f'no {state} (make it with --save, or --base boot)')
    rom = Path(a.rom) if a.rom else ROM if a.jp else newest_rom()
    name = a.name or ('_'.join([a.base] + a.words) or 'run')[:64]
    run = OUT / re.sub(r'[^\w.=-]', '_', name)
    shutil.rmtree(run, ignore_errors=True)
    run.mkdir(parents=True)
    STATES.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, 'PM_OUT': str(run), 'PM_STATE': state, 'PM_SEQ': ','.join(presses),
           'PM_EVERY': str(a.every), 'PM_HOLD': str(a.hold), 'PM_WAIT': str(a.wait), 'PM_TAIL': str(a.tail),
           'PM_SET': ','.join(filter(None, sets)), 'PM_POKE': a.poke, 'PM_SHOT': str(a.shot), 'PM_DUMP': a.dump,
           'PM_FRAMES': str(a.frames) if a.frames else '', 'PM_WATCH': a.watch, 'PM_EXEC': a.xaddr, 'PM_RWATCH': a.rwatch}
    env['PM_STATEPTR'] = f"{game.PRINTER['state']:x}"
    if a.textlog:
        env['PM_TEXTLOG'] = f"{0x08000000 + game.PRINTER['reader']:x},{0x0800000c + game.NOTE['skip_to']:x}"
    if a.save:
        env['PM_SAVE_TO'] = str(STATES / f'{a.save}.mss')
    frames = a.frames or a.wait + a.every * (len(presses) + a.tail)
    env['PM_TIMEOUT'] = str(60 + frames // 20)
    r = subprocess.run([str(HERE / 'mesen.sh'), str(HERE / 'drive.lua'), str(rom)], env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    (run / 'stdout.txt').write_text(r.stdout)
    out = sheet(run)
    log = (run / 'log.txt').read_text() if (run / 'log.txt').exists() else ''
    print(log.strip() or f'no log (exit {r.returncode}; see {run}/stdout.txt)')
    print(f'{" ".join(presses) or "(no presses)"}\n-> {out.relative_to(REPO) if out else run}')
    sys.exit(0 if 'OK ' in log else 1)


if __name__ == '__main__':
    main()
