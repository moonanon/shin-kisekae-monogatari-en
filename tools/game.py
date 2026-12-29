"""Everything game-specific. tools/ is otherwise shared with the sister GBA game (Licca-chan no Oshare Nikki): to port,
copy tools/ and rewrite this file."""
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ROM = REPO / 'roms' / 'Shin Kisekae Monogatari (Japan).gba'
MD5 = '055b47930ba47d234d91bdbf63dd974e'
DATA_BASE = 0x155304          # resource container
TEXT_BANK = 3                 # bank of DATA holding dialogue
RES = REPO / 'reference' / 'res'
# Label tables (menus, wardrobe, item names): raw entries of this DATA bank, records [len][data][00], walked by index
LABEL_BANK = 5
LABEL_TABLES = (5, 6, 171)
FREE = 0x7f0000               # unused ROM space the build writes into (checked at build time)


# The text printer's addresses (ROM offsets unless 0x0..-prefixed bus addresses), used by text/printer.py
PRINTER = dict(state=0x03000148, number=0x4044, byte_to_sjis=0x4034, byte_table=0x152d5c, grid_masks=(0x33b7c, 0x33b94, 0x33bac), measure=0xfd9c, measure_back=0xfda4,
               price=dict(div=0xfa52, div_was='1df09fff', mode=0xfb82, pad=0xfb8c, back=0xfbb0),
               strcat=0xff08, strcat_back=0xff10, strcpy=0xff34, strcpy_back=0xff3c, reader=0x32a0, lookup=0x4090,
               plan=dict(at=0x12aca, was='2878c7284bd8fcf7b6fc', back=0x12b96, get_state=0xf440, table=0x15418c),
               typed=0x2dc6, defaults=0xf4aa, defaults_back=0xf4be, typed_return=0x2c52, instant=0x2ef2, space=0x2d20)

# The date line ("4月 1日 火ようび") is a format string in ROM at 0x153328: [number] [label month] [number] [label day] ...; the
# month and day labels are the weekday labels 月 and 日, so their indices are repointed to two labels appended to table 5.
# The month number (width byte `width`, was 2) is flagged 0x80 so the number-op hook (text/printer.py) prints the label
# MONTHS[n - 1] instead, from twelve more labels appended to the same table. `hook` is the number op's handler (its first
# five instructions are replaced), `getvar` reads a format variable, `back` is the handler after those five, `loop` is the
# format interpreter's next-op point.
DATE = dict(table=5, month=0x153330, month_was=0x2e, day=0x153335, day_was=0x2d, month_label=' ', day_label=' ',
            day_x=0x153337, day_x_was=0x1c, day_x_to=0x10,     # the weekday line's box: 116 px was 1 short of "Wednesday Morning"
            width=0x15332d, width_was=2, hook=0x10d9e, getvar=0x10ad8, back=0x10da8, loop=0x10e26,
            months=['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'])

# Note Mode's dress-up item names (text/items.py)
ITEMS = dict(block=0x77e2d0, first=80, stride=28)

# The timetable's subject stickers (gfx/stickers.py): the first of 15 streams
STICKERS = 0x77aa24

# System strings (text/system.py): Shift-JIS strings in the code/data area reached by u32 pointers from code literal pools and
# tables below `sites_below`; `data` are pointer targets that decode as text but are not (tables, keyboard grids).
SYSTEM = dict(lo=0x34000, hi=0x36400, sites_below=0x160000, free=0x7ac000, end=0x7b0000,
              data={0x3543c, 0x3543e, 0x35b3e, 0x356de, 0x35059, 0x34f78, 0x34f7c, 0x34f80, 0x34f88, 0x34f98, 0x346e4, 0x356dc,
                    0x35190, 0x35194, 0x35010})

# The full typing window (text/system.py GRID_ASM): hook sites, and the game's routines it calls
# The profile card's own field editor: font-1 advance site, cursor routine,
# field setup, the one-byte 8x7 font (codes above 0xa0 skip 0x22 glyphs)
# Options menu (Note Mode): the cursor's wrap (`edits`: addr, old hex, new hex), handler and help-line tables of u32. Row
# `drop` (the Japanese input tutorial, which teaches an input the English build removed) is taken out.
OPTIONS = dict(edits=[(0x23d44, '0321', '0221')], handlers=0x1552f8, notes=0x1552d0, n=3, drop=0)
# Single instructions changed in place (text/system.py code_patches): address, old, new.
CODE_PATCHES = [(0x12132, '7520', '6720')]     # name entry's OK box: the opening mark, 81 75 (corner bracket) -> 81 67 (quote)
# The buffers sentences are joined in: six of 64 bytes inside the script engine's block, right before the shop list's prices and
# names, which a long English sentence overwrote. Now six of JOIN_ROOM bytes at the top of EWRAM, 4 KB the heap no longer gets.
JOIN_ROOM = 256
CODE_PATCHES += [
    (0x174a4, '8023db02', 'fc239b02'), (0x18228, '8021c902', 'fc218902'),       # both heap set-ups: EWRAM 0x40000 -> 0x3f000 bytes
    (0xf284, '10b50a4b1a6811788801ce24640000191418013111701b681878052801d900201870201c10bc02bc084700004c010003',
             '10b50a4b1b6819780802074c24180131052900d900211970201c10bc02bc0847' + 'c046' * 4 + '00f003024c010003'),   # the next buffer
    (0xf2b4, '02480068ce2149004018' + '7047' + '4c010003', '02487047' + 'c046' * 4 + '00f00302')]                   # the first one
PROFILE_FIELD = dict(advance=0x1a876, pos=0x1e29c, setup=0x1e688, font1=0x7aa660, high=(0xa0, 0x42))
IME = dict(draw=0x2429c, cursor=0x23e44, open=0x248b4, select=0x24ac2, hold=0x24c7c, move=0x24cfe, done=0x25190,
           color=0x19a58, clear=0x19d2c, glyph=0x1a338, blit=0x1a4f8, sprite=0x1965c, insert=0x2406c)
KANJI = 0x24bca         # where R starts kanji conversion
HALFKEYS = 0x34fa0      # the half-width keyboards: kana, digits, letters
# The Note Mode printer and the holiday bubble (text/system.py)
NOTE = dict(bubble=0x1c2b6, bubble_was='13f0bff9', spare=0x1a340, spare_was='0801401801494018', lookup=0x1a338, lookup_was='00b5fff7d7ff011c', advance=0x1a48e, advance_was='307b337ac0183072317a', font=0x0879be38,
            index=0x1a2ec, skip=0x1a38c, skip_was='e2d8', skip_to=0x1a354, draw=0x1a444,
            ascii_spare=0x1a348, ascii_spare_was='02bc084738be7908')

# Strings the game copies into a buffer of fixed size and then writes digits into at fixed byte offsets (code at the
# pointer site: memcpy 0x802f3d8, digits 0x8018b9c): the English keeps its length under the buffer and full-width
# spaces at those offsets. {id: (most bytes, {offset: number of placeholder characters})}
FIXED = {0x34b2c: (69, {24: 4, 34: 2, 45: 4, 55: 2}), 0x35404: (54, {22: 3}), 0x3523c: (10, {}), 0x3535c: (8, {})}

# Measured windows (drive.py --exec 0801a47c, text state +6 = width in tiles, +0xa = start x): {id: (width px, start x)}.
# A line must end 12 px short of the width or the printer breaks it itself, mid-word. Others: the Japanese's own lines.
BOX = {0x34b74: (216, 0), 0x34b2c: (144, 0), 0x354a8: (224, 4), 0x3556c: (224, 4), 0x3596c: (176, 4), 0x359e0: (176, 4),
       0x35a48: (176, 4), 0x35a7c: (144, 0), 0x35c2c: (144, 0), 0x3563c: (144, 0), 0x3479c: (184, 0), 0x347e8: (184, 0),
       0x35b40: (184, 0), 0x35b98: (184, 0), 0x35bd0: (184, 0), 0x34710: (208, 0), 0x34738: (184, 0), 0x34aa0: (224, 0),
       0x34abc: (224, 0), 0x34ad8: (224, 0), 0x34cd4: (136, 0), 0x35c78: (80, 0), 0x3566c: (80, 0), 0x34b20: (96, 48),
       0x34838: (80, 0), 0x35480: (24, 0), 0x35488: (24, 0), 0x35248: (176, 0), 0x34424: (176, 0),
       **{a: (224, 0) for a in (0x3505c, 0x350ac, 0x350d0, 0x35108, 0x356b8, 0x35694, 0x350ec)},    # hint bars
       **{a: (88, 0) for a in range(0x34c24, 0x34cbc, 4)},          # timetable subjects (the label under the grid)
       **{a: (240, 0) for a in range(0x34970, 0x34aa0, 4)}}         # holidays: the bubble is as wide as the text (measure)

# Dates built in code with the kanji 月 and 日 (schedule rows: "4月 1日 火よう日"; save slots: "4月 1日（火）"). Rewritten to
# print the month name label (game.DATE month_base + month - 1, the Jan..Dec labels build.py appends to table 5), then the
# day; the schedule's よう日 becomes the label "day" (5:52). itoa = 0x800ff54. {name: (start, end, original bytes)}
DATES = dict(
    schedule=(0x12918, 0x12950, '00990906090f201c0222fdf717fb02348c20207001348e202070013400998904890e201c0222fdf709fb0234'
                                '932525700134fa2323700134'),
    schedule_day=(0x12988, 0x1299c, 'e020207001349e20207001342570013423700134'),
    save=(0x160fe, 0x1613c, '00990906090f201c0222f9f724ff02348c20207001348e202070013400998904890e201c0222f9f716ff0234'
                            '932020700134fa2020700134ef2020700134'))
DAY_LABEL = 52                  # table 5 label ようび, "day" in English

# The profile card's kana-font text (text/system.py profile)
PROFILE = dict(kana_font=0xaaf5c, labels_font=0x1efac, choice_font=0x1e0b8, date=0x35198,
               labels=[0x351a8, 0x351b4, 0x351c8, 0x351dc, 0x351e8, 0x351f4, 0x35208, 0x3521c],
               choices=[0x34f78, 0x34f7c, 0x34f80, 0x34f88, 0x34f98])

# tools/emu/playall.py: {name: (drive.py words from power-on, drive.py options)}
RUNS = {
    'boot-new': ('start ' + 'a ' * 130, '--every 60 --wait 300 --hold 8'),               # New Game: intro, names, Mimi's first lessons
    'boot-note': ('start none none down down a none none a none a a none b b down a none a a b b right a none a a',
                  '--every 60 --wait 600 --hold 8'),                                     # Note Mode: menu, calendar, timetable, profile
}

# Leftover debug menu: the code below, in the room, turns on byte [*0x0300014c] + 0x35e; the R menu
# then has a fourth item, デバグ. drive.py routes and cheats: (presses, verified, what) and (--set values, what).
ROUTES = {
    'debug_on': ('b,a,b,a,left,down,down,right,up,b,select', True, 'secret code in the room (use --every 20): debug flag on'),
    'debug_menu': ('b,a,b,a,left,down,down,right,up,b,select,none,none,r,none,none,down,down,down,a', True,
                   'from the room: code, R menu, デバグ -> the debug menu (use --every 20)'),
}
CHEATS = {'debug': ('0x03004c9e=1', 'debug flag on (address seen in the room state; the code route is the sure way)')}

# The commands that show a line, and the box they open (tools/text/boxes.py; measured on 3,000 lines of the event runs).
BOX_OPENERS = ((rb'\x13\x00[^\x00]\x81\x06\x00\x01\x00\x06..', 180),      # with Mari's portrait
               (rb'\x13\x00\x00\x81\x06\x00\x01\x00\x06..', 224),      # the same command with no portrait
               (rb'\x13\x00\x00\x00.\x06..', 224))

# Event jump (debug menu > Events > EVTNO): state EVENT_STATE has the number box open at 19.
# Right/Left = +/-1, Down/Up = +/-10, range 19..200; A sets it, Down + A presses GO. playall.py plays each event.
EVENT_STATE = 'evtno'
EVENTS = range(19, 201)


def event_presses(n, reading=150):
    """Buttons from EVENT_STATE to event n, then A through the scene (A also takes a choice's first answer)."""
    tens, ones = divmod(n - 19, 10)
    return ['none'] + ['down'] * tens + ['right'] * ones + ['a', 'none', 'down', 'a'] + ['a', 'none'] * (reading // 2)
