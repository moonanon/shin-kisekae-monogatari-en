#!/usr/bin/python3 -I
"""System strings in the ROM's code/data area (Note Mode, calendar, profile, save and link messages, button hints).

They are plain Shift-JIS, 0-terminated, reached by u32 bus pointers (0x08xxxxxx) from code literal pools and tables, and
printed by the Note Mode's own text routine, not the dialogue printer. Control bytes take one argument:
11 nn (colour), 14 nn (pen x), 15 nn (line feed of nn px); 0a is a newline. 83 d7..db are the button icons.

  system.py              dump to src/text/system_raw.json (gitignored): [{id, addr, sites, len, kind, japanese}]
  system.py --check      round trip every text string through the markup
  system.py check system-01     code checks on src/text/en/system-01.json (tags, line widths, fixed buffers)
  system.py english system-01   that batch's English only, in order (the second read)

English goes in src/text/en/system-NN.json ({id: English}); tools/build.py calls apply(). An English string no longer
than the Japanese is written in place (rest zeroed); a longer one goes to free ROM and every pointer to it is moved.
"""
import json, re, struct, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import game  # noqa: E402

S = game.SYSTEM
NOTE, FIXED, BOX = game.NOTE, game.FIXED, game.BOX
DATES, DAY_LABEL = getattr(game, 'DATES', {}), getattr(game, 'DAY_LABEL', 0)     # dates built in code, where mapped
ICONS = {0xd7: 'A', 0xd8: 'B', 0xd9: 'L', 0xda: 'R', 0xdb: '+'}        # 83 xx: button icons in the game font
ARG = {0x11, 0x14, 0x15}                                              # control bytes with one argument
BARE = {0x0c, 0x10, 0x13}                                             # control bytes without one
JP = re.compile(r'[ぁ-ゖァ-ヺ一-鿿々ｦ-ﾟ]')


def decode(b):
    """Bytes -> markup, or None if they are not text: {A} {B} {L} {R} {+} icons, {x:hh..} controls, \\n newline."""
    out, i = [], 0
    while i < len(b):
        c = b[i]
        if c == 0x0a:
            out.append('\n'); i += 1
        elif c in ARG and i + 1 < len(b):
            out.append('{x:%02x%02x}' % (c, b[i + 1])); i += 2
        elif c in BARE:
            out.append('{x:%02x}' % c); i += 1
        elif c == 0x83 and i + 1 < len(b) and b[i + 1] in ICONS:
            out.append('{%s}' % ICONS[b[i + 1]]); i += 2
        elif 0x20 <= c < 0x7f:
            out.append('{x:%02x}' % c if c in b'{}' else chr(c)); i += 1
        elif 0xa1 <= c <= 0xdf:
            out.append(bytes([c]).decode('cp932')); i += 1
        elif (0x81 <= c <= 0x9f or 0xe0 <= c <= 0xfc) and i + 1 < len(b):
            try:
                ch = bytes(b[i:i + 2]).decode('cp932')
            except UnicodeError:
                return None
            if ch.encode('cp932') != bytes(b[i:i + 2]):
                return None
            out.append(ch); i += 2
        else:
            return None
    return ''.join(out)


_ICON = {v: k for k, v in ICONS.items()}


def px(text):
    """Pen advance of plain text in the Note Mode printer once hooked: our widths for Latin, 12 for anything else."""
    return sum(WIDTH.get(c, 12) for c in text)


def encode(s, latin=None):
    """Markup -> bytes. `latin(text)` encodes the plain-text runs (default: Shift-JIS as written). {to:N} moves the pen to
    N px from the start of the line (a 14 nn skip), so columns stay put whatever the English before them."""
    out, cur = bytearray(), 0
    for i, piece in enumerate(re.split(r'(\{[^}]*\}|\n)', s)):
        if not piece:
            continue
        if i % 2 == 0:
            out += latin(piece) if latin else piece.encode('cp932')
            cur += px(piece)
        elif piece == '\n':
            out += b'\n'
            cur = 0
        elif piece.startswith('{to:'):
            skip = int(piece[4:-1]) - cur
            assert 0 <= skip < 256, f'{s!r}: {piece} is {-skip} px behind the pen'
            if skip:
                out += bytes([0x14, skip])
            cur += skip
        elif piece[1:-1] in _ICON:
            out += bytes([0x83, _ICON[piece[1:-1]]])
            cur += 12
        else:
            b = bytes.fromhex(piece[3:-1])
            out += b
            cur += b[1] if b[0] == 0x14 else 12 if b[0] == 0x13 else 0
    return bytes(out)


def _widths():
    import printer
    _, w = printer.font()
    return dict(zip(printer.CHARS, w)) | {' ': printer.SPACE}


WIDTH = _widths()


def latin(text):
    """Plain English -> bytes for the Note Mode printer: every character full-width Shift-JIS (our proportional font)."""
    wide = {chr(c): chr(c + 0xfee0) for c in range(0x21, 0x7f)}
    wide.update({' ': '\u3000', "'": '’', '"': '”', '~': '〜'})
    return text.translate(str.maketrans(wide)).encode('cp932')


def strings(rom):
    """[{id, addr, sites, len, kind, japanese}] for every pointer target in the area."""
    refs = {}
    for site in range(0, S['sites_below'], 4):
        v = struct.unpack_from('<I', rom, site)[0] - 0x08000000
        if S['lo'] <= v < S['hi']:
            refs.setdefault(v, []).append(site)
    out = []
    for addr in sorted(refs):
        end = rom.index(0, addr)
        b = rom[addr:end]
        jp = decode(b)
        kind = 'text' if jp is not None and JP.search(jp) and addr not in S['data'] else 'data'
        out.append(dict(id=f'S:{addr:05x}', addr=addr, sites=refs[addr], len=len(b), kind=kind,
                        japanese=jp if jp is not None else b.hex(' ')))
    texts = [x for x in out if x['kind'] == 'text']
    for x in texts:                                          # a pointer into another string would break if it moved
        for y in texts:
            assert x is y or not (y['addr'] < x['addr'] <= y['addr'] + y['len']), f"{x['id']} is inside {y['id']}"
    return out


# The Note Mode printer (0x1a350) has its own glyph lookup (0x1a338: SJIS -> 17-byte 12x11 glyph in the font at
# 0x0879be38) and a fixed advance (x += [state + 0xc] at 0x1a48e). Both are hooked: full-width Latin gets our glyph
# (text/printer.py's font, map and widths at its CODE) and our width.
ASM = r"""
    .syntax unified
    .thumb
start:
lookup:                         @ r0 = SJIS code -> r0 = glyph pointer
    push {r4, lr}
    lsls r4, r0, #16
    lsrs r4, r4, #16
    movs r0, r4
    bl index
    cmp r0, #255
    beq 1f
    movs r1, #17
    muls r0, r1, r0
    ldr r1, =GLYPHS
    b 2f
1:  movs r0, r4
    ldr r3, =ORIG_INDEX
    bl via_r3
    movs r1, #17
    muls r0, r1, r0
    ldr r1, =NOTE_FONT
2:  adds r0, r0, r1
    pop {r4}
    pop {r1}
    bx r1
via_r3:
    bx r3

index:                          @ r0 = code -> r0 = our glyph number or 255; uses r1, r2
    lsls r0, r0, #16
    lsrs r0, r0, #16
    lsrs r1, r0, #8
    movs r2, #0
    cmp r1, #0x81
    beq 1f
    cmp r1, #0x82
    bne 2f
    movs r2, #1
    lsls r2, r2, #8
1:  movs r1, #255
    ands r0, r1
    adds r0, r0, r2
    ldr r1, =MAP
    ldrb r0, [r1, r0]
    bx lr
2:  movs r0, #255
    bx lr

advance:                        @ r6 -> text state, r7 = code: x += its width; r1 = x; back into the printer
    ldrb r0, [r6, #0xc]
    cmp r0, #12                 @ grids (calendar, timetable) set their own pitch: keep it
    bne 2f
    movs r0, r7
    bl index
    cmp r0, #255
    beq 1f
    ldr r1, =WIDTHS
    ldrb r0, [r1, r0]
    ldrb r1, [r6, #8]
    adds r1, r1, r0
    strb r1, [r6, #8]
    ldrb r1, [r6, #8]
    subs r1, #5                 @ the wrap test keeps 12 px free; our widest letter needs 7 ("Sagittarius" fits)
    b 3f
1:  ldrb r0, [r6, #0xc]
2:  ldrb r1, [r6, #8]
    adds r1, r1, r0
    strb r1, [r6, #8]
    ldrb r1, [r6, #8]
3:  ldr r3, =ADVANCE_BACK
    bx r3

measure:                        @ r0 -> string: its width in px / 6, rounded up (the calendar's holiday bubble takes
    push {r4, r5, lr}           @ strlen * 6 px, which is right for 12 px kanji only)
    movs r4, r0
    movs r5, #0
1:  ldrb r0, [r4]
    cmp r0, #0
    beq 3f
    adds r4, #1
    cmp r0, #0x80
    bls 1b
    lsls r0, r0, #8
    ldrb r1, [r4]
    adds r4, #1
    orrs r0, r1
    bl index
    cmp r0, #255
    beq 2f
    ldr r1, =WIDTHS
    ldrb r0, [r1, r0]
    adds r5, r5, r0
    b 1b
2:  adds r5, #12
    b 1b
3:  movs r0, #17               @ and 12 px more: the printer breaks a line 12 px short of the window
    adds r0, r0, r5
    movs r1, #6
    swi #6
    pop {r4, r5}
    pop {r1}
    bx r1

dispatch:                       @ for NOTE['dispatch']: the printer's control switch, redone with `ascii` as its default
    bhi 2f                      @ the flags are still those of `cmp r7, #0xff`
    movs r0, r7
    subs r0, #0xa
    cmp r0, #0xd
    bhi ascii
    lsls r0, r0, #2
    ldr r1, =TABLE
    ldr r0, [r1, r0]
    mov pc, r0
2:  ldr r3, =DRAW_BACK
    bx r3
ascii:                          @ a one-byte code that is no control (the item names): printable ASCII is drawn as its
    ldr r3, =SKIP_BACK          @ full-width form, anything else is skipped as before
    movs r0, r7
    subs r0, #0x20
    cmp r0, #0x5e
    bhi 1f
    lsls r0, r0, #1
    adr r1, wide
    ldrh r7, [r1, r0]
    ldr r3, =DRAW_BACK
1:  bx r3
    .ltorg
    .align 2
wide:
"""
# The full typing window as one grid, like the e-mail field's, instead of pages of 12 keys. Four rows of 23 keys, in
# groups of 9, 9 and 5. A key is (shown, typed); the word "space" is nine keys that all type one.
ROWS = ['abcdefghiABCDEFGHI12345', 'jklmnopqrJKLMNOPQR67890', 'stuvwxyz,STUVWXYZ?@.-_!', '\'"():;&+/  space  *=<>♪']
GRID_W = 28                                             # tiles
GRID_ASM = r"""
grid_x:                         @ r0 = column -> r0 = its x in the window
    lsls r1, r0, #3
    adds r1, #4
    cmp r0, #9
    blo 1f
    adds r1, #8
    cmp r0, #18
    blo 1f
    adds r1, #8
1:  movs r0, r1
    bx lr

grid_draw:                      @ r0 = keyboard
    push {r4, r5, r6, r7, lr}
    ldr r7, [r0, #0x30]         @ its window
    movs r0, r7
    movs r1, #0x1f
    ldr r3, =COLOR
    bl call_r3
    movs r0, r7
    ldr r3, =CLEAR
    bl call_r3
    movs r4, #0
2:  lsls r0, r4, #2
    adr r1, grid
    ldrh r0, [r1, r0]
    ldr r3, =GLYPH
    bl call_r3
    push {r0}
    movs r0, r4
    movs r5, #0
3:  cmp r0, #23
    blo 4f
    subs r0, #23
    adds r5, #12
    b 3b
4:  bl grid_x
    movs r1, r0
    movs r2, r5
    pop {r3}
    movs r0, r7
    ldr r6, =BLIT
    bl call_r6
    adds r4, #1
    cmp r4, #92
    blo 2b
    pop {r4, r5, r6, r7}
    pop {r0}
    bx r0

grid_cursor:                    @ r0 = keyboard, r1 = column, r2 = row
    push {r4, r5, r6, lr}
    strb r1, [r0, #0xa]
    strb r2, [r0, #0xb]
    movs r4, r0
    movs r5, r2
    movs r0, r1
    bl grid_x
    ldr r2, [r4, #0x30]
    ldrb r1, [r2, #4]
    lsls r1, r1, #3
    adds r1, r1, r0
    adds r1, #8
    ldrb r2, [r2, #5]
    lsls r2, r2, #3
    movs r0, #12
    muls r5, r0, r5
    adds r2, r2, r5
    adds r2, #14
    movs r0, #0x10
    ldrsb r0, [r4, r0]
    adds r2, r2, r0
    ldr r0, [r4, #0x20]
    ldr r3, =SPRITE
    bl call_r3
    pop {r4, r5, r6}
    pop {r0}
    bx r0

grid_select:                    @ r6 = keyboard: type the key under the cursor, then leave the handler
    ldrb r0, [r6, #0xb]
    movs r1, #23
    muls r0, r1, r0
    ldrb r1, [r6, #0xa]
    adds r0, r0, r1
    lsls r0, r0, #2
    adr r1, grid
    adds r1, r1, r0
    ldrh r1, [r1, #2]
    movs r0, r6
    ldr r3, =INSERT
    bl call_r3
    ldr r3, =DONE
    bx r3

grid_move:                      @ r5, r7 = the column and row asked for: wrap them
    cmp r5, #0
    bge 1f
    movs r5, #22
1:  cmp r5, #22
    ble 2f
    movs r5, #0
2:  cmp r7, #0
    bge 3f
    movs r7, #3
3:  cmp r7, #3
    ble 4f
    movs r7, #0
4:  movs r0, r6
    movs r1, r5
    movs r2, r7
    bl grid_cursor
    ldr r3, =DONE
    bx r3

call_r3:
    bx r3
call_r6:
    bx r6
    .ltorg
    .align 2
grid:
"""


def grid_table(latin):
    out = []
    for row in ROWS:
        assert len(row) == 23, row
        for i, c in enumerate(row):
            typed = ' ' if row[9:18] == '  space  ' and 9 <= i < 18 else c
            out += [int.from_bytes(latin(c), 'big'), int.from_bytes(latin(typed), 'big')]
    return '    .hword ' + ','.join(f'{v:#x}' for v in out) + '\n'


def grid_hooks(rom, to):
    g = game.IME
    def put(site, was, code):
        assert rom[site:site + len(was) // 2].hex() == was, f'{site:#x} is not the expected code'
        rom[site:site + len(code)] = code
    for key, name, was in (('draw', 'grid_draw', 'f0b5474680b4041c'), ('cursor', 'grid_cursor', '70b50b1c141c8372'),
                           ('select', 'grid_select', '174cb57af37a5900c918'), ('hold', 'grid_select', '084cb57af37a5900'),
                           ('move', 'grid_move', '002d24da022501246442')):
        code = '004b1847' if g[key] % 4 == 0 else '014b1847c046'          # ldr r3, [pc, #0 or #4]; bx r3; (nop)
        put(g[key], was, bytes.fromhex(code) + to(name))
    put(g['open'] + 6, '0721', bytes([GRID_W, 0x21]))                    # where to put the window: its width
    put(g['open'] + 0x20, '0722', bytes([GRID_W, 0x22]))                 # and the window itself
    put(g['open'] + 0x2a, 'f021', bytes([0, 0x21]))                      # no page arrows

PROF_ASM = r"""
f1_advance:                     @ the one-byte font's x += pitch: a pitch of 1 marks the profile's fields, which step by
    ldrb r0, [r6, #0xc]         @ each letter's width (F1W) instead of a fixed 8 px cell
    cmp r0, #1
    bne 2f
    ldr r0, [r6, #0x1c]
    subs r0, #1
    ldrb r0, [r0]
    subs r0, #0x20
    adr r1, F1W                 @ adr, not ldr =: the blob is not linked, so a literal holds no ROM address
    ldrb r0, [r1, r0]
2:  ldrb r1, [r6, #8]
    adds r0, r0, r1
    strb r0, [r6, #8]
    ldrb r1, [r6, #8]
    adds r1, #8
    ldr r3, =F1_BACK
    bx r3

prof_pos:                       @ r0 = profile field, r1 = byte offset: the pen there, by the letters' widths
    push {r4, r5, r6, lr}
    ldrb r2, [r0, #0xb]
    ldrb r3, [r0, #0xc]
    ldr r4, [r0, #0x2c]
    ldr r5, [r0, #0x18]
    adds r5, #2
    ldrb r0, [r4, #6]
    lsls r6, r0, #3
1:  subs r1, #1
    bmi 3f
    ldrb r0, [r5]
    adds r5, #1
    subs r0, #0x20
    push {r1}
    adr r1, F1W                 @ adr, not ldr =: the blob is not linked, so a literal holds no ROM address
    ldrb r0, [r1, r0]
    pop {r1}
    adds r2, r2, r0
    cmp r2, r6
    blo 1b
    movs r2, #0
    adds r3, #8
    b 1b
3:  strb r2, [r4, #8]
    strb r3, [r4, #9]
    pop {r4, r5, r6}
    pop {r0}
    bx r0
    .ltorg
    .align 2
F1W:
"""


def f1_widths(rom):
    """Advance of each one-byte font glyph 0x20-0xff: its ink and 1 px (rows are bytes, LSB the leftmost pixel).
    The ASCII glyphs are first moved to the cell's left edge: each glyph paints its whole 8 px cell, so the advance can't
    go below its right edge, and a glyph's own blank columns on the left would otherwise stay as gaps ("R e a d")."""
    out, f = [], game.PROFILE_FIELD
    for c in range(0x20, 0x100):
        n = c - f['high'][1] if 'high' in f and c > f['high'][0] else c - 0x20      # Shin skips a gap above 0xa0
        at = f['font1'] + 7 * n
        if 0x21 <= c <= 0x7e and any(rom[at:at + 7]):
            pad = min((r & -r).bit_length() - 1 for r in rom[at:at + 7] if r)
            rom[at:at + 7] = bytes(r >> pad for r in rom[at:at + 7])
        rows = rom[at:at + 7]
        ink = max((r.bit_length() for r in rows), default=0)
        out.append(ink + 1 if ink else 4)
    return '    .byte ' + ','.join(map(str, out)) + '\n'


def profile_hooks(rom, to):
    p = game.PROFILE_FIELD
    put = lambda a, was, code: (rom[a:a + len(was) // 2].hex() == was or sys.exit(f'{a:#x} is not the expected code'),
                                rom.__setitem__(slice(a, a + len(code)), code))
    assert p['advance'] % 4 == 2
    put(p['advance'], '307b317a40183072317a0831', bytes.fromhex('014b1847c046') + to('f1_advance') + b'\x08\x31')
    put(p['pos'], '30b5c27a037bc46a', bytes.fromhex('004b1847') + to('prof_pos'))
    # strb r5, [r4, #0x11] (font 1); strb r5, [r4, #0xc] (pitch 1: proportional); movs r0, #8; strb r0, [r4, #0xd]
    put(p['setup'], '6574082020736073', bytes.fromhex('65742573082060736073')[:8])
    if 'page' in p:     # the page's field windows: font 1 (hints, entered text) gets pitch 1 (proportional), line 8
        a = p['page']   # ldrb r0,[r4,#2] (a reload) -> movs r1,#12; movs r0,#8 -> movs r1,#8; strb r0,[r5,#0xd] -> strb r1
        put(a, 'a078', bytes.fromhex('0c21'))
        put(a + 0xe, '0820', bytes.fromhex('0821'))
        put(a + 0x12, '6873', bytes.fromhex('6973'))
    for a, was, new in p.get('rows', ()):      # single-row field printers (font 1, pitch 8 -> 1): {site: original, new}
        put(a, was, bytes.fromhex(new))


def hooks(rom, at):
    """Assemble ASM to `at` and hook the Note Mode printer; returns the size."""
    import printer
    _, syms = printer.build()
    base = 0x08000000 + printer.CODE
    equ = dict(GLYPHS=base + syms['glyphs'], MAP=base + syms['map'], WIDTHS=base + syms['widths'],
               ORIG_INDEX=0x08000001 + NOTE['index'], NOTE_FONT=NOTE['font'], ADVANCE_BACK=0x08000001 + NOTE['advance'] + 10,
               SKIP_BACK=0x08000001 + NOTE['skip_to'], TABLE=NOTE.get('table', 0), DRAW_BACK=0x08000001 + NOTE['draw'])
    table = ','.join(f'{struct.unpack(">H", latin(chr(c)))[0]:#x}' for c in range(0x20, 0x7f))
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        ime = {k.upper(): 0x08000001 + game.IME[k] for k in ('color', 'clear', 'glyph', 'blit', 'sprite', 'insert', 'done')}
        ime['F1_BACK'] = 0x08000001 + game.PROFILE_FIELD['advance'] + 12
        (t / 'n.s').write_text(''.join(f'    .equ {k}, {v:#x}\n' for k, v in (equ | ime).items()) + ASM +
                               f'    .hword {table}\n' + GRID_ASM + grid_table(latin) + PROF_ASM + f1_widths(rom))
        run = lambda *a: subprocess.run(a, cwd=t, check=True, capture_output=True, text=True).stdout
        run('clang', '--target=armv4t-none-eabi', '-c', 'n.s', '-o', 'n.o')
        run('llvm-objcopy', '-O', 'binary', '-j', '.text', 'n.o', 'n.bin')
        mine = {line.split()[-1]: int(line.split()[0], 16) for line in run('llvm-nm', 'n.o').splitlines() if len(line.split()) == 3}
        blob = (t / 'n.bin').read_bytes()
    assert set(rom[at:at + len(blob)]) <= {0, 0xff}, f'{at:#x} is not free'
    rom[at:at + len(blob)] = blob
    to = lambda name: struct.pack('<I', 0x08000001 + at + mine[name])
    grid_hooks(rom, to)
    profile_hooks(rom, to)
    # a literal load needs its word aligned: `advance` differs by where the site falls
    advance = '00480047' if NOTE['advance'] % 4 == 0 else '01480047c046'     # ldr r0, [pc, #0 or #4]; bx r0; (nop)
    for key, code in (('lookup', bytes.fromhex('00490847') + to('lookup')),                        # ldr r1, [pc]; bx r1
                      ('advance', bytes.fromhex(advance) + to('advance'))):
        a = NOTE[key]
        if a is None:           # the Note Mode shares the dialogue's glyph lookup, which printer.py hooks
            continue
        assert NOTE[key + '_was'].startswith(rom[a:a + len(code)].hex()), f'{a:#x} is not the expected code'
        rom[a:a + len(code)] = code
    a, sp = NOTE['bubble'], NOTE['spare']           # the bubble's strlen call -> a trampoline in the lookup's unused tail
    assert rom[a:a + 4].hex() == NOTE['bubble_was'] and rom[sp:sp + 8].hex() == NOTE['spare_was']
    rom[sp:sp + 8] = bytes.fromhex('004b1847') + to('measure')                                     # ldr r3, [pc]; bx r3
    off = sp - (a + 4)
    rom[a:a + 4] = struct.pack('<HH', 0xf000 | off >> 12 & 0x7ff, 0xf800 | off >> 1 & 0x7ff)
    if a := NOTE.get('dispatch'):                   # no spare bytes within a `bhi`: take over the whole switch
        assert rom[a:a + 8].hex() == NOTE['dispatch_was'] and a % 4 == 0
        rom[a:a + 8] = bytes.fromhex('004b1847') + to('dispatch')
        return len(blob)
    a, sp = NOTE['skip'], NOTE['ascii_spare']       # bhi loop -> bhi trampoline, in the lookup's other unused tail
    assert rom[a:a + 2].hex() == NOTE['skip_was'] and rom[sp:sp + 8].hex() == NOTE['ascii_spare_was']
    rom[sp:sp + 8] = bytes.fromhex('004b1847') + to('ascii')
    rom[a:a + 2] = bytes([(sp - a - 4) >> 1 & 0xff, 0xd8])
    return len(blob)


WIDEST = 224                    # widest window seen; strings not in BOX whose Japanese wraps by itself get this


def lines(s):
    """Pen x before the last character of each line of markup (as encode() moves it): the printer breaks the line when
    the pen passes width - 12 after a character, so only the last one may reach further."""
    out, cur, last = [], 0, 0
    for i, piece in enumerate(re.split(r'(\{[^}]*\}|\n)', s)):
        if i % 2 == 0:
            cur += last + px(piece[:-1])
            last = px(piece[-1:])
            continue
        cur += last
        last = 0
        if piece == '\n':
            out.append(cur)
            cur = 0
        elif piece.startswith('{to:'):
            cur = max(cur, int(piece[4:-1]))
        elif piece[1:-1] in _ICON:
            last = 12
        else:
            b = bytes.fromhex(piece[3:-1])
            cur += b[1] if b[0] == 0x14 else 0
            last = 12 if b[0] == 0x13 else 0
    return out + [cur]


def problems(x, en):
    if en == '@keep':
        return []
    bad = []
    tags = lambda t: sorted(re.findall(r'\{(?:x:1[15]|[ABLR+])[^}]*\}', t))
    if tags(x['japanese']) != tags(en):
        bad.append(f"tags differ: {tags(x['japanese'])} != {tags(en)}")
    if re.search(r'[ぁ-ゖァ-ヺ一-鿿]', en):
        bad.append('Japanese left')
    w, x0 = BOX.get(x['addr'], (None, 0))
    room = w - 12 - x0 if w else min(max(lines(x['japanese'])), WIDEST - 12)
    for n, px_ in enumerate(lines(en)):
        if px_ > room:
            bad.append(f'line {n + 1} is {px_} px, room {room}')
    try:
        b = encode(en, latin)
    except AssertionError as e:
        return bad + [str(e)]
    if x['addr'] in FIXED:
        most, spots = FIXED[x['addr']]
        if len(b) > most:
            bad.append(f'{len(b)} bytes, at most {most}')
        for off, n in spots.items():
            if b[off:off + 2 * n] != '\u3000'.encode('cp932') * n:
                bad.append(f'no {n} full-width spaces at byte {off}')
    return bad


def check(name):
    raw = {x['id']: x for x in json.loads((game.REPO / 'src/text/system_raw.json').read_text())}
    en = json.loads((game.REPO / 'src/text/en' / f'{name}.json').read_text())
    n = 0
    for k, v in en.items():
        if k not in raw or raw[k]['kind'] != 'text':
            print(k, 'is not a text string'); n += 1
            continue
        for p in problems(raw[k], v):
            print(k, p, '|', v.replace('\n', ' / ')); n += 1
    print(f'{name}: {len(en)} strings, {n} problems')
    sys.exit(bool(n))


def dates(rom):
    base = getattr(game, 'DATE', {}).get('month_base')
    if base is None or not DATES:
        return
    assert 0 < base and base + 11 < 256

    def thumb(at, ops):
        """ops: halfword ints, ('bl', target) or ('b', target) -> bytes placed at `at`."""
        out = bytearray()
        for op in ops:
            pc = at + len(out)
            if isinstance(op, tuple) and op[0] == 'bl':
                off = op[1] - (pc + 4)
                out += struct.pack('<HH', 0xf000 | off >> 12 & 0x7ff, 0xf800 | off >> 1 & 0x7ff)
            elif isinstance(op, tuple):
                off = op[1] - (pc + 4)
                assert -2048 <= off >> 1 < 1024
                out += struct.pack('<H', 0xe000 | off >> 1 & 0x7ff)
            else:
                out += struct.pack('<H', op)
        return bytes(out)

    put = lambda r: [0x2000 | r, 0x7020, 0x3401]                          # movs r0, #r; strb r0, [r4]; adds r4, #1
    month = [0x9900, 0x0609, 0x0f09, *put(2), *put(0x15), 0x3100 | base - 1, 0x7021, 0x3401]   # 02 15 <month label>
    day = [0x9900, 0x0489, 0x0e89, 0x1c20, 0x2202, ('bl', 0xff54), 0x3402]                # itoa(r4, day, 2)
    code = dict(schedule=month + day + [0x2593, 0x23fa],                                    # r5, r3 as the game left them
                schedule_day=put(2) + put(0x15) + put(DAY_LABEL),
                save=put(0x20) + month + day + put(0xef))                                   # space, ..., （
    for name, (start, end, was) in DATES.items():
        assert rom[start:end].hex() == was, f'{start:#x} is not the expected code'
        b = thumb(start, code[name])
        if len(b) + 2 <= end - start:
            b += thumb(start + len(b), [('b', end)])
        assert len(b) <= end - start
        rom[start:end] = b + bytes.fromhex('c046') * ((end - start - len(b)) // 2)          # nop


def load():
    en = {}
    for path in sorted((game.REPO / 'src/text/en').glob('system-*.json')):
        en.update(json.loads(path.read_text()))
    return en


# Strings printed over one another with nothing cleared in between, so each must paint as far as the longest of its set
# (the Japanese pads them with ideographic spaces): {Japanese pattern: centre it}
SETS = {r'^［.*］$': True,          # the dress-up category labels
        r'座\u3000*$': False}       # the star signs on the profile


def padded(xs, en):
    """`en` ({id: English}) with every member of SETS widened with spaces to its set's widest."""
    out = dict(en)
    for pattern, centre in SETS.items():
        ids = [x['id'] for x in xs if x['kind'] == 'text' and x['id'] in en and re.search(pattern, x['japanese'])]
        widest = max((px(en[i]) for i in ids), default=0)
        for i in ids:
            short = widest - px(en[i])
            # a space paints a whole 12 px cell: stop as soon as the last one reaches, or the line wraps onto the next row
            n = max(0, -(-(short - 12) // px(' '))) + 1 if short > 0 else 0
            out[i] = ' ' * (n // 2 if centre else 0) + en[i] + ' ' * (n - n // 2 if centre else n)
    return out


def keyboard(rom):
    """The other keyboards (the full one is replaced by GRID in hooks())."""
    a = game.HALFKEYS                                   # 8 bytes a keyboard: cols, rows, pad, keys pointer
    assert rom[a:a + 2] == bytes([0x17, 3]) and rom[a + 16:a + 18] == bytes([0x19, 3]), 'not the half-width keyboards'
    rom[a:a + 8] = rom[a + 16:a + 24]                   # the reading (kana) field types with the e-mail letters
    a = game.KANJI                                      # R with text typed: enter it (as L does), never convert to kanji
    assert rom[a:a + 2] == bytes.fromhex('301c'), f'{a:#x} is not the conversion call'
    rom[a:a + 2] = bytes.fromhex('cee7')                # b .-0x60, the enter code


# The profile card's second page, its yes/no choices and the birth date print with a third font that is kana only. The
# labels and choices go to the ordinary printer, in English. {colour} is the original's; ':' stays in its column.
MAILBOX = ['.22222..',              # the ZIP field's 〒 (kana font 0xa5) becomes a post box: slot, body, post
           '2222222.',
           '2.....2.',
           '2222222.',
           '2222222.',
           '...2....',
           '...2....',
           '........']


def glyph2(rows):
    """An 8x8 2bpp kana-font glyph: two bytes a row, pixel x in bits 2x, 2x+1."""
    return b''.join(sum('.123'.index(c) << 2 * x for x, c in enumerate(r)).to_bytes(2, 'little') for r in rows)


LABELS = [(4, 'Hobbies', 56), (8, 'Star', 56), (7, 'TV show', 56), (4, 'Goal', 56), (7, 'Treasure', 56),
          (3, 'Crush', 72), (8, 'Confessed', 72), (8, 'Confessed to', 72)]
CHOICES = ['No', 'Yes', 'No', 'Yes', 'Secret']                  # in address order: no, yes (are/aren't), secret


def profile(rom, latin, free):
    """Returns the free address after the English strings."""
    g = game.PROFILE
    def put(a, was, new):
        assert rom[a:a + len(was) // 2].hex() == was, f'{a:#x} is not the expected data'
        rom[a:a + len(new)] = new
    put(g['labels_font'], '02200090', b'\x00')                  # movs r0, #0 (font); str r0, [sp]
    put(g['choice_font'], '02206874', b'\x00')                  # movs r0, #0; strb r0, [r5, #0x11]
    put(g['choice_font'] + 4, '08202873', b'\x0c')              # movs r0, #12: the pen step
    # The choices' colour setter fills the kana font's four-colour table: call the small font's setter instead.
    colour = game.IME['color']
    calls = words = 0
    for a in range(g['choice_font'], g['choice_font'] + 0x80, 2):
        hi, lo = struct.unpack_from('<HH', rom, a)
        if hi >> 11 == 0x1e and lo >> 11 == 0x1f:
            off = ((hi & 0x7ff) << 12) | ((lo & 0x7ff) << 1)
            if a + 4 + off - ((off & 0x400000) << 1) == colour - 0xa0:
                off = colour - a - 4
                struct.pack_into('<HH', rom, a, 0xf000 | (off >> 12 & 0x7ff), 0xf800 | (off >> 1 & 0x7ff))
                calls += 1
    for a in range((g['choice_font'] + 3) & ~3, g['choice_font'] + 0x120, 4):
        v = struct.unpack_from('<I', rom, a)[0]
        if v in (0x2220, 0x3330, 0x6660, 0xeee0):
            struct.pack_into('<I', rom, a, v & 0xf0)
            words += 1
    assert calls >= 3 and words >= 3, f'choice colours not found ({calls}, {words})'
    # The rows move up 2px, level with the entry text: the taller font is cut off at the window's foot otherwise.
    rows = [a for a in range(g['labels_font'], g['labels_font'] + 0xa0, 2)
            if rom[a + 1] == 0x20 and rom[a] >= 8 and rom[a] & 15 == 8 and rom[a + 2:a + 4] == b'\x60\x72']
    assert len(rows) == 8, f'label rows not found ({len(rows)})'
    table = next(struct.unpack_from('<I', rom, a)[0] - 0x08000000
                 for a in range((g['choice_font'] + 0xa) & ~3, g['choice_font'] + 0x120, 4)
                 if rom[a + 3] == 8 and rom[struct.unpack_from('<I', rom, a)[0] & 0x1ffffff] == 0x58)
    for a in rows + [table, table + 3, table + 6]:
        rom[a] -= 2
    put(g['kana_font'] + 16 * 0xa5, 'a80a0000aa2a80008000800080000000', glyph2(MAILBOX))
    date = g['date']                                            # cake, space, yyyy, year, mm, month, dd, day
    put(date + 6, 'a4', b'\xac')
    put(date + 9, '9c', b'\xac')
    put(date + 12, 'a2', b'\x01')
    text = [f'{{x:11{c:02x}}}{t}{{to:{x}}}{{x:1107}}:' for c, t, x in LABELS]
    for old, s in zip(g['labels'] + g['choices'], text + CHOICES):
        sites = [p for p in range(0, S['sites_below'], 4) if struct.unpack_from('<I', rom, p)[0] == 0x08000000 + old]
        b = encode(s, latin) + b'\0'
        assert sites and free + len(b) <= S['end'] and set(rom[free:free + len(b)]) <= {0, 0xff}, f'{old:#x}: {s}'
        rom[free:free + len(b)] = b
        for p in sites:
            struct.pack_into('<I', rom, p, 0x08000000 + free)
        free = (free + len(b) + 3) & ~3
    return free


def options(rom):
    """Drop one row of the Options menu: one fewer row in the wrap, both tables shifted up (the menu string drops its line in
    system)."""
    o = getattr(game, 'OPTIONS', None)
    if not o:
        return
    n, k = o['n'], o['drop']
    for at, old, new in o['edits']:
        assert rom[at:at + 2] == bytes.fromhex(old), f'not the expected options cursor code at {at:#x}'
        rom[at:at + 2] = bytes.fromhex(new)
    for t in (o['handlers'], o['notes']):
        ws = list(struct.unpack_from(f'<{n}I', rom, t))
        gone = ws.pop(k)
        struct.pack_into(f'<{n}I', rom, t, *ws, gone)        # the dropped row's words stay in the last, unreachable slot

def code_patches(rom):
    """Single instructions changed in place (game.CODE_PATCHES: address, old hex, new hex)."""
    for at, old, new in game.CODE_PATCHES:
        assert rom[at:at + len(old) // 2] == bytes.fromhex(old), f'not the expected code at {at:#x}'
        rom[at:at + len(new) // 2] = bytes.fromhex(new)


def apply(rom: bytearray, latin, report):
    dates(rom)
    options(rom)
    code_patches(rom)
    keyboard(rom)
    en = load()
    if not en:
        return
    free = S['free'] + (hooks(rom, S['free']) + 3 & ~3)
    free = profile(rom, latin, free)
    start, moved, kept = free, 0, 0
    xs = strings(bytes(rom))
    texts, unseen = {x['id']: x for x in xs if x['kind'] == 'text'}, 0
    for k, s in en.items():
        if k not in texts:
            report.fail('id', k, 'no such system string in the game')
            continue
        import checks
        if odd := checks.glyphs(s):
            report.fail('glyph', k, f'no glyph for {" ".join(odd)}')
        for why in problems(texts[k], s):
            if 'room' in why and texts[k]['addr'] not in BOX:
                unseen += 1                                     # only the Japanese's own width to go by
            else:
                report.fail('system', k, why)
    report.count('system strings wider than the Japanese in a window not measured', unseen)
    report.count('system strings still Japanese', sum(k not in en for k in texts))
    en = padded(xs, en)
    for x in xs:
        s = en.get(x['id'])
        if x['kind'] != 'text' or s is None or s == '@keep':
            continue
        half = all(c < 0x80 or 0xa1 <= c <= 0xdf for c in rom[x['addr']:x['addr'] + x['len']])
        b = encode(s, (lambda t: t.encode('ascii')) if half else latin)     # half-width labels: the small font, one byte a letter
        assert 0 not in b, f"{x['id']}: a 00 byte in the English"
        if len(b) <= x['len']:
            rom[x['addr']:x['addr'] + x['len'] + 1] = b.ljust(x['len'] + 1, b'\0')
            kept += 1
            continue
        b += b'\0'
        assert free + len(b) <= S['end'] and set(rom[free:free + len(b)]) <= {0, 0xff}, f'{free:#x} is not free'
        rom[free:free + len(b)] = b
        for site in x['sites']:
            assert struct.unpack_from('<I', rom, site)[0] == 0x08000000 + x['addr']
            struct.pack_into('<I', rom, site, 0x08000000 + free)
        free = (free + len(b) + 3) & ~3          # word aligned: the profile labels are read with a word load
        moved += 1
    print(f'system strings: {kept} in place, {moved} moved ({free - start} bytes at {start:#x})')


if __name__ == '__main__':
    rom = game.ROM.read_bytes()
    xs = strings(rom)
    if sys.argv[1:2] == ['check']:
        check(sys.argv[2])
    if sys.argv[1:2] == ['english']:
        for k, v in json.loads((game.REPO / 'src/text/en' / f'{sys.argv[2]}.json').read_text()).items():
            print(k, re.sub(r'\{[^}]*\}', '', v).replace('\n', ' / '))
        sys.exit()
    if '--check' in sys.argv:
        bad = [x['id'] for x in xs if x['kind'] == 'text' and encode(x['japanese']) != rom[x['addr']:x['addr'] + x['len']]]
        print(f"{sum(x['kind'] == 'text' for x in xs)} text strings, {len(bad)} fail the round trip {bad}")
        sys.exit(bool(bad))
    (game.REPO / 'src/text/system_raw.json').write_text(json.dumps(xs, ensure_ascii=False, indent=1))
    print(f"{len(xs)} pointer targets: {sum(x['kind'] == 'text' for x in xs)} text, {sum(x['kind'] == 'data' for x in xs)} data")
