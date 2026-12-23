#!/usr/bin/env python3
"""Play a ROM in a second emulator (a libretro core such as mGBA), headless, with drive.py's button words.

usage: second.py --core mgba_libretro.so --rom ROM --name RUN [--every N] [--wait N] [--hold N] [--from K] [--dump] [--base STATE] [--save STATE] words...
A picture is saved at the end of each word (build/second/RUN/uK.png), K counting from --from. `none` presses nothing;
`WORD*N` repeats. The run starts from power-on with an empty save, or from a state made with --save (same ROM only: it holds RAM and VRAM).
"""
import argparse
import ctypes as C
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
IDS = dict(b=0, select=2, start=3, up=4, down=5, left=6, right=7, a=8, l=10, r=11)

ap = argparse.ArgumentParser()
ap.add_argument('--core', required=True)
ap.add_argument('--rom', required=True)
ap.add_argument('--name', required=True)
ap.add_argument('--every', type=int, default=45)
ap.add_argument('--wait', type=int, default=300)
ap.add_argument('--hold', type=int, default=8)
ap.add_argument('--from', type=int, default=0, dest='first')
ap.add_argument('--base', help='start from this state (build/second/states/NAME) instead of power-on')
ap.add_argument('--save', help='write a state of this name at the end')
ap.add_argument('--dump', action='store_true', help='write the work RAM (EWRAM) at the end to <run>/ram.bin')
ap.add_argument('words', nargs='+')
a = ap.parse_args()
words = [w.partition('*')[0] for w in a.words for _ in range(int(w.partition('*')[2] or 1))]
out = ROOT / 'build/second' / a.name
out.mkdir(parents=True, exist_ok=True)
for old in out.glob('u*.png'):
    old.unlink()

core = C.CDLL(a.core)
state = dict(fmt=0, held=None, frame=None)
folder = str(out).encode()
ENV = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)
VIDEO = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
SAMPLE = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
BATCH = C.CFUNCTYPE(C.c_size_t, C.c_void_p, C.c_size_t)
POLL = C.CFUNCTYPE(None)
INPUT = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)


def env(cmd, data):
    cmd &= 0xffff
    if cmd in (9, 31):
        C.cast(data, C.POINTER(C.c_char_p))[0] = folder
    elif cmd == 10:
        state['fmt'] = C.cast(data, C.POINTER(C.c_int))[0]
    elif cmd == 3:
        C.cast(data, C.POINTER(C.c_bool))[0] = True
    else:
        return False
    return True


def video(data, w, h, pitch):
    if data:
        state['frame'] = (C.string_at(data, pitch * h), w, h, pitch)


def save(path):
    raw, w, h, pitch = state['frame']
    mode = {0: 'BGR;15', 1: 'BGRX', 2: 'BGR;16'}[state['fmt']]
    Image.frombytes('RGB', (w, h), raw, 'raw', mode, pitch).resize((w * 2, h * 2), 0).save(path)


class Game(C.Structure):
    _fields_ = [('path', C.c_char_p), ('data', C.c_void_p), ('size', C.c_size_t), ('meta', C.c_char_p)]


keep = [ENV(env), VIDEO(video), SAMPLE(lambda l, r: None), BATCH(lambda d, n: n), POLL(lambda: None),
        INPUT(lambda port, dev, idx, key: int(state['held'] is not None and key == IDS[state['held']]))]
for name, cb in zip(('environment', 'video_refresh', 'audio_sample', 'audio_sample_batch', 'input_poll', 'input_state'), keep):
    getattr(core, 'retro_set_' + name)(cb)
core.retro_init()
rom = Path(a.rom).read_bytes()
buf = C.create_string_buffer(rom, len(rom))
core.retro_load_game.restype = C.c_bool
assert core.retro_load_game(C.byref(Game(str(a.rom).encode(), C.cast(buf, C.c_void_p), len(rom), None))), 'the core refused the ROM'
core.retro_serialize_size.restype = C.c_size_t
states = ROOT / 'build/second/states'
if a.base:
    core.retro_run()
    blob = (states / a.base).read_bytes()
    assert core.retro_unserialize(blob, C.c_size_t(len(blob))), 'the core refused the state'
for _ in range(0 if a.base else a.wait):
    core.retro_run()
for k, w in enumerate(words, 1):
    for f in range(a.every):
        state['held'] = w if f < a.hold and w != 'none' else None
        core.retro_run()
    if k >= a.first:
        save(out / f'u{k}.png')
if a.save:
    blob = C.create_string_buffer(core.retro_serialize_size())
    assert core.retro_serialize(blob, C.c_size_t(len(blob))), 'the core gave no state'
    states.mkdir(exist_ok=True)
    (states / a.save).write_bytes(blob.raw)
if a.dump:
    core.retro_get_memory_data.restype, core.retro_get_memory_size.restype = C.c_void_p, C.c_size_t
    (out / 'ram.bin').write_bytes(C.string_at(core.retro_get_memory_data(2), core.retro_get_memory_size(2)))
print(f'{len(words)} words, {a.wait + a.every * len(words)} frames -> {out}')
