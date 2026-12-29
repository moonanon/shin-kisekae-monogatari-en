#!/usr/bin/python3
"""Proportional English for the game's 12 px text printer. apply(rom) puts our glyphs, their
widths and a little Thumb code at CODE, and hooks:

  reader  text reader: the bytes 02 8x yy mean "continue 2 * (x<<8|yy) bytes further on" (insert.py's redirect)
  lookup  glyph lookup: a full-width Latin code gets our glyph
  typed   typed text:   pen += that glyph's width
  instant instant text: the same
  space   space byte:   pen += SPACE (a digit's width where it pads a number)

The addresses are per game: game.PRINTER. The game's text, kana included, is otherwise unchanged. The 8 px small mode is not touched."""
import json, struct, subprocess, sys, tempfile
from pathlib import Path
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import game  # noqa: E402

CODE = 0x7e0000
ROWS, SIZE = 11, 17                 # the game draws 12x11: 17 bytes a glyph
TOP = 3                             # first row of our 8x16 cell that is drawn
SPACE = 4
MARGIN = 10                         # a box's text may reach this far short of its width (180 px box: 170): the game breaks a line before
                                    # a character that starts past width - 12, and our narrowest, "!", is 2 px
MENU_PAD = 8                        # extra px on a menu box's text width (the more-arrow column)
LABEL_GAP = 1                       # extra advance on blue label text (text style 2)
DEFAULT_NAMES = ('Mari', 'Mimi')    # the name entry starts from the saved name and appends to it; its limit is 5 bytes and a saved name of 6 or more hangs it,
INSTALL_DEFAULTS = True             # so a name is one byte a letter (lowercase included: see apply(), byte_table) and these fit
NAME_PX = 48                        # room kept for a printed name or other variable
CHARS = [chr(c) for c in range(0x21, 0x7f) if chr(c) != '_'] + list('‘’“”')     # '_' stays the game's: rows of it are ruled lines


def sjis(c):
    """The Shift-JIS code the game holds for an English character (full-width form)."""
    wide = c if c > '~' else chr(ord(c) + 0xfee0)
    try:
        return int.from_bytes(wide.encode('cp932'), 'big')
    except UnicodeEncodeError:
        return None


def name_bytes(name):
    """A default name for the save data: one byte a letter (the name entry holds 5), padded to the 12-byte field."""
    out = name.encode('ascii')
    assert len(out) <= 5, name
    return out.ljust(12, b'\0')


def font():
    """(glyph data, widths) in CHARS order, with the full-width space last."""
    meta = json.loads((game.REPO / 'src/font/en-vwf.json').read_text())
    img = Image.open(game.REPO / 'src/font/en-vwf.png').convert('L')
    glyphs, widths = bytearray(), bytearray()
    ascii_of = dict(zip('‘’“”', '\'\'""'))
    for c in CHARS:
        a = ascii_of.get(c, c)
        n = ord(a) - meta['first']
        x0, y0 = n % 16 * 8, n // 16 * 16
        below = [(x, y) for y in range(TOP + ROWS, 16) for x in range(8) if img.getpixel((x0 + x, y0 + y)) < 128]
        assert not below, f'{a!r} has ink below the drawn rows'
        bits = 0
        for y in range(ROWS):
            for x in range(8):
                if img.getpixel((x0 + x, y0 + TOP + y)) < 128:
                    bits |= 1 << (12 * y + x)
        glyphs += bits.to_bytes(SIZE, 'little')
        widths.append(meta['widths'][a])
    return bytes(glyphs + bytes(SIZE)), bytes(widths + bytes([SPACE]))


def table():
    """512 bytes: glyph number for SJIS 81xx then 82xx, 0xff = the game's own."""
    t = bytearray([0xff]) * 512
    for n, c in enumerate(CHARS + [' ']):
        code = 0x8140 if c == ' ' else sjis(c)
        if code and code >> 8 in (0x81, 0x82):
            t[(code >> 8 & 2) << 7 | code & 0xff] = n
    return bytes(t)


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
    ldr r1, =BASE + glyphs - start
    adds r0, r0, r1
    b 2f
1:  movs r0, r4
    ldr r3, =NUMBER             @ the game's code -> glyph number
    bl via_r3
    lsls r1, r0, #4
    adds r1, r1, r0
    FONT_BASE
    adds r0, r0, r1
2:  pop {r4}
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
    ldr r1, =BASE + map - start
    ldrb r0, [r1, r0]
    bx lr
2:  movs r0, #255
    bx lr

width:                          @ r0 = code -> r0 = pen advance
    push {lr}
    bl index
    cmp r0, #255
    beq 1f
    ldr r1, =BASE + widths - start
    ldrb r0, [r1, r0]
    pop {pc}
1:  ldr r0, =STATE
    ldr r0, [r0]
    ldrb r0, [r0, #10]
    pop {pc}

    .balign 4
    .global reader
reader:                         @ r4 = text pointer; follows redirects, then does the replaced instructions
1:  ldrb r0, [r4]
    cmp r0, #2
    bne 2f
    ldrb r0, [r4, #1]
    cmp r0, #0x80
    blo 2f
    movs r1, #127
    ands r0, r1
    lsls r0, r0, #8
    ldrb r1, [r4, #2]
    orrs r0, r1
    lsls r0, r0, #1
    adds r4, r4, r0
    b 1b
2:  ldrb r5, [r4]
    cmp r5, #0x20
    bne 4f
    bl softwrap                 @ a space becomes a newline when the next word would pass the box edge
    movs r5, r0
4:  adds r4, #1
    movs r0, r5
    ldr r3, =BYTE_TO_SJIS
    ldr r1, =BASE + 3f - start + 1
    mov lr, r1
    bx r3
    .balign 4
3:  ldr r3, =READER_RETURN
    bx r3

    .balign 4
softwrap:                       @ r4 -> a space; r0 = 0x20, or 1 (newline) if the word after it does not fit the box
    push {r5, r6, r7, lr}
    ldr r0, =STATE
    ldr r6, [r0]
    ldrb r5, [r6, #0x1e]        @ box width; 0 = not a box
    cmp r5, #0
    beq 7f
    subs r5, #MARGIN
    ldrb r0, [r6, #6]           @ pen x
    subs r5, r5, r0
    subs r5, #SP_PX
    adds r7, r4, #1
1:  ldrb r0, [r7]
    cmp r0, #0x20
    beq 7f
    cmp r0, #2
    beq 4f
    cmp r0, #0x20
    blo 7f
    cmp r0, #0x81
    blo 3f
    cmp r0, #0x98               @ kanji lead bytes are 81-98; 99-fc are one-byte kana and punctuation, the hyphen among them
    bhi 3f
2:  lsls r0, r0, #8             @ two-byte character
    ldrb r1, [r7, #1]
    orrs r0, r1
    adds r7, #2
    b 5f
3:  adds r7, #1                 @ one byte: the game's own code -> SJIS
    ldr r3, =BYTE_TO_SJIS
    bl via_r3
5:  bl width
    subs r5, r5, r0
    bmi 9f
    b 1b
4:  ldrb r1, [r7, #1]           @ 02 xx: a page or question ends the word; 02 13 xx is a name; 02 xx yy is a style code
    cmp r1, #0x10
    blo 7f
    cmp r1, #0x13
    bne 6f
    subs r5, #NAME_PX
    bmi 9f
6:  adds r7, #3
    b 1b
7:  movs r0, #0x20
    b 8f
9:  movs r0, #1
8:  pop {r5, r6, r7, pc}
    .ltorg

    .balign 4
    .global measure
measure:                        @ the game's string measurer (r0 = text, r1 = mode), mode 2 = width in px for a menu box:
    cmp r1, #3                  @ follow a redirect record and add up our proportional widths; mode 3 (ours) = the exact width of a
    beq 1f                      @ shop's goods name (mode 2 counts a space as 12 px, the slack the choice boxes are sized with)
    cmp r1, #2
    bne 9f
1:  ldrb r2, [r0]
    cmp r2, #2
    bne 2f
    ldrb r2, [r0, #1]
    cmp r2, #0x80
    blo 2f
    movs r3, #127
    ands r2, r3
    lsls r2, r2, #8
    ldrb r3, [r0, #2]
    orrs r2, r3
    lsls r2, r2, #1
    adds r0, r0, r2
    b 1b
2:  push {r4, r5, r6, r7, lr}
    movs r7, r1
    movs r6, r0
    movs r4, r0
    movs r5, #0
3:  ldrb r0, [r4]
    adds r4, #1
    cmp r0, #0
    beq 8f
    cmp r0, #2                  @ 02 10 nn (colour) and 02 16 nn (spacing) take no width: a shop greys out what costs too much with 02 10 04
    bne 10f
    ldrb r1, [r4]
    cmp r1, #0x10
    beq 1f
    cmp r1, #0x16
    bne 7f
1:  adds r4, #2
    b 3b
10: cmp r0, #0x20
    blo 7f                      @ any other control code (a name): the game's own measure, 12 px a character
    cmp r0, #0x20
    bne 11f
    cmp r7, #3
    bne 11f
    adds r5, #SP_PX
    b 3b
11: cmp r0, #0x81
    blo 4f
    cmp r0, #0x98
    bhi 4f
5:  lsls r0, r0, #8             @ two-byte character
    ldrb r1, [r4]
    adds r4, #1
    orrs r0, r1
    b 6f
4:  ldr r3, =BYTE_TO_SJIS
    bl via_r3
6:  bl width
    adds r5, r5, r0
    b 3b
8:  movs r0, r5
    cmp r7, #3
    beq 12f
    adds r0, #MENU_PAD          @ a menu's arrow sits in the box's right edge column: keep it clear of the last letter
12: pop {r4, r5, r6, r7}
    pop {r1}
    bx r1
7:  movs r0, r6
    movs r1, #2
    pop {r4, r5, r6, r7}
    pop {r3}
    mov lr, r3
9:  push {r4, r5, r6, r7, lr}   @ the replaced instructions, then back into the game's loop
    adds r5, r0, #0
    adds r7, r1, #0
    movs r6, #0
    ldr r3, =MEASURE_BACK
    bx r3
    .ltorg

    .balign 4
    .global price
price:                          @ a shop list row: r4 = output after the name, r6 = px from the name's end to the widest name's, r5 = row.
    movs r0, r6                 @ Pad with spaces so that every price starts on the same pixel: the first space is 0-3 px wider
    movs r1, #3
    ands r1, r0
    lsrs r6, r0, #2
    movs r0, #2
    strb r0, [r4]
    strb r1, [r4, #2]
    movs r2, #0x16
    strb r2, [r4, #1]
    movs r1, #0x20
    strb r1, [r4, #3]
    strb r0, [r4, #4]
    strb r2, [r4, #5]
    movs r0, #0
    strb r0, [r4, #6]
    adds r4, #7
1:  cmp r6, #0
    beq 2f
    strb r1, [r4]
    adds r4, #1
    subs r6, #1
    b 1b
2:  adds r7, #4                 @ the replaced instructions' other results (the row's price index is in r1 in one game, r3 in the other)
    adds r0, r5, #1
    mov r10, r0
    lsls r1, r5, #1
    movs r3, r1
    ldr r2, =PRICE_BACK
    bx r2
    .ltorg

    .balign 4
    .global strcat
strcat:                         @ the game's string append (r0 = dst, r1 = src): the source record may be a redirect (a message built
1:  ldrb r2, [r1]               @ from pieces measures and copies it), so follow it first
    cmp r2, #2
    bne 2f
    ldrb r2, [r1, #1]
    cmp r2, #0x80
    blo 2f
    movs r3, #127
    ands r2, r3
    lsls r2, r2, #8
    ldrb r3, [r1, #2]
    orrs r2, r3
    lsls r2, r2, #1
    adds r1, r1, r2
    b 1b
2:  ldrb r2, [r1]               @ a piece that starts with 02 7f 01 ({c:7f01}) turns the number just joined into a month name: "4" -> "April"
    cmp r2, #2
    bne 9f
    ldrb r2, [r1, #1]
    cmp r2, #0x7f
    bne 9f
    adds r1, #3
    push {r1, r4, r5, r6, r7}
    movs r2, r0                 @ r2 = the end of what is there, then the start of its number
3:  ldrb r3, [r2]
    adds r2, #1
    cmp r3, #0
    bne 3b
    subs r2, #1
    movs r4, #0                 @ value
    movs r5, #1                 @ place
4:  cmp r2, r0
    bls 7f
    subs r6, r2, #1
    ldrb r3, [r6]
    movs r7, r3
    subs r7, #0x30              @ a one-byte digit
    cmp r7, #9
    bls 6f
    movs r7, r3
    subs r7, #0x4f              @ a full-width digit, 82 4f-58
    cmp r7, #9
    bhi 7f
    cmp r6, r0
    bls 7f
    subs r6, #1
    ldrb r3, [r6]
    cmp r3, #0x82
    bne 7f
6:  muls r7, r5
    adds r4, r4, r7
    movs r2, r6
    movs r7, #10
    muls r5, r7
    b 4b
7:  subs r4, #1
    cmp r4, #11
    bhi 8f                      @ not 1 to 12: leave the number
    movs r7, #10
    muls r4, r7
    ldr r3, =BASE + full_months - start
    adds r3, r3, r4
5:  ldrb r7, [r3]
    strb r7, [r2]
    adds r3, #1
    adds r2, #1
    cmp r7, #0
    bne 5b
8:  pop {r1, r4, r5, r6, r7}
9:  STRCAT_HEAD                 @ the replaced instructions
    ldr r3, =STRCAT_BACK
    bx r3
    .ltorg

    .balign 4
    .global strcpy
strcpy:                         @ the game's string copy (r0 = dst, r1 = src), the same
1:  ldrb r2, [r1]
    cmp r2, #2
    bne 2f
    ldrb r2, [r1, #1]
    cmp r2, #0x80
    blo 2f
    movs r3, #127
    ands r2, r3
    lsls r2, r2, #8
    ldrb r3, [r1, #2]
    orrs r2, r3
    lsls r2, r2, #1
    adds r1, r1, r2
    b 1b
2:  push {r4, r5, lr}           @ the replaced instructions
    adds r5, r0, #0
    adds r4, r1, #0
    adds r0, r4, #0
    ldr r3, =STRCPY_BACK
    bx r3
    .ltorg

    .balign 4
    .global typed
typed:                          @ r4 = code, r6 -> text state
    cmp r4, #0x5f               @ a ruled line's '_': the game's own advance plus spacing (8 - 2), nothing of ours
    bne 4f
    ldr r2, [r6]
    ldrb r0, [r2, #10]
    ldrb r1, [r2, #12]
    adds r0, r0, r1
    b 7f
4:  movs r0, r4
    bl width
    ldr r2, [r6]
    ldrb r1, [r2, #12]          @ positive extra spacing and an advance set = fixed-pitch cells (name-entry grid): the game's
    cmp r1, #0                  @ own advance (a negative spacing, 0xfe, is the digits' tightening: proportional)
    beq 6f
    cmp r1, #0x80
    bhs 6f
    ldrb r1, [r2, #10]
    cmp r1, #0
    beq 6f
    movs r0, r1
    b 5f                        @ fixed pitch: no label gap
6:
    ldrb r1, [r2, #1]
    cmp r1, #2
    bne 5f
    adds r0, #LABEL_GAP
5:  ldrb r1, [r2, #12]          @ negative spacing squeezes the game's wide digits: ours are already narrow
    cmp r1, #0x80
    bhs 7f
    adds r0, r0, r1
7:  ldrb r1, [r2, #6]
    adds r0, r0, r1
    strb r0, [r2, #6]
    ldr r0, =TYPED_RETURN
    bx r0

    .balign 4
    .global space
space:                          @ the space byte: pen += SPACE, or a digit's width where it pads a number (negative spacing)
    ldr r0, =STATE
    ldr r2, [r0]
    ldrb r1, [r2, #12]
    movs r3, #SP_PX
    cmp r1, #0x80
    blo 1f
    movs r1, #0
    movs r3, #DIGIT_PX
1:  adds r1, r1, r3
    ldrb r0, [r2, #6]
    adds r0, r0, r1
    strb r0, [r2, #6]
    ldr r0, =SPACE_RETURN
    bx r0
    .ltorg

    .balign 4
    .global instant
instant:                        @ r7 = code << 16, r6 -> text state
    lsrs r0, r7, #16
    bl width
    ldr r1, [r6]
    ldrb r2, [r1, #12]          @ the name-entry grid's fixed-pitch cells, as in typed
    cmp r2, #0
    beq 6f
    cmp r2, #0x80
    bhs 6f
    ldrb r2, [r1, #10]
    cmp r2, #0
    beq 6f
    movs r0, r2
    b 5f
6:  ldrb r2, [r1, #1]
    cmp r2, #2
    bne 5f
    adds r0, #LABEL_GAP
5:  ldrb r2, [r1, #6]
    adds r0, r0, r2
    strb r0, [r1, #6]
    ldr r0, =INSTANT_RETURN
    bx r0

    .if MONTH_INLINE
    .balign 4
    .global plans_week
plans_week:                     @ r0 = output, r1 = packed date (month bits 4-7, week bits 14-16) -> r0 = end: "Apr Week 1"
    push {r4, lr}
    lsls r2, r1, #24
    lsrs r2, r2, #28
    lsls r4, r1, #15
    lsrs r4, r4, #29
    subs r2, #1
    cmp r2, #11
    bls 1f
    movs r2, #0
1:  lsls r2, r2, #2
    adr r1, month_names
    adds r1, r1, r2
    movs r2, #4
2:  ldrb r3, [r1]
    cmp r3, #0
    beq 3f
    strb r3, [r0]
    adds r0, #1
    adds r1, #1
    subs r2, #1
    bne 2b
3:  adr r1, month_suffix
4:  ldrb r3, [r1]
    cmp r3, #0
    beq 5f
    strb r3, [r0]
    adds r0, #1
    adds r1, #1
    b 4b
5:  adds r4, #0x30
    strb r4, [r0]
    adds r0, #1
    pop {r4}
    pop {r1}
    bx r1
    .endif

    .balign 4
    .global month
month:                         @ the format interpreter's number op: width >= 0x80 prints month label MONTH_BASE + n - 1
    ldrb r5, [r6]               @ (the five replaced instructions)
    adds r6, #1
    ldr r0, [r7, #0x30]
    ldrb r1, [r6]
    adds r6, #1
    cmp r5, #0x80
    bhs 1f
    ldr r3, =NUM_BACK
    bx r3
1:  ldr r3, =GETVAR
    bl via_r3
    subs r0, #1
    cmp r0, #11
    bls 2f
    movs r0, #0
2:
    .if MONTH_INLINE
    lsls r0, r0, #2             @ copy months[n - 1] (four bytes, zero-padded), then the suffix, straight into the output
    adr r1, month_names
    adds r1, r1, r0
    movs r2, #4
3:  ldrb r0, [r1]
    cmp r0, #0
    beq 4f
    strb r0, [r4]
    adds r4, #1
    adds r1, #1
    subs r2, #1
    bne 3b
4:  adr r1, month_suffix
5:  ldrb r0, [r1]
    cmp r0, #0
    beq 6f
    strb r0, [r4]
    adds r4, #1
    adds r1, #1
    b 5b
6:  ldr r3, =FMT_LOOP
    bx r3
    .balign 4
month_names:
    .byte MONTH_NAMES
month_suffix:
    .byte MONTH_SUFFIX
    .balign 4
    .else
    adds r0, #MONTH_BASE
    movs r1, #2
    strb r1, [r4]
    movs r1, #0x15
    strb r1, [r4, #1]
    strb r0, [r4, #2]
    adds r4, #3
    ldr r3, =FMT_LOOP
    bx r3
    .endif


    .balign 4
    .global plan
plan:                           @ the schedule's line for a day, built in code: r4 = output, r5 -> the plan (number, appointment), r6 = 2, r7 = 1
    ldrb r0, [r5]
    cmp r0, #0xc7
    bhi 5f
    ldr r3, =GET_STATE
    bl plan_r3
    ldrb r1, [r5, #1]
    lsls r1, r1, #3
    adds r1, #0x5c
    adds r2, r0, r1             @ r2 -> the appointment
    movs r0, #0x15
    strb r0, [r4, #1]
    strb r6, [r4]
    ldrb r1, [r2, #2]
    movs r0, #0xae              @ "Booked"
    cmp r1, #1
    beq 1f
    movs r0, #0xaf              @ "Invites"
1:  strb r0, [r4, #2]
    strb r7, [r4, #3]           @ new line
    adds r4, #4
    ldrb r1, [r5]
    lsls r1, r1, #3
    ldr r0, =PLANS
    adds r1, r1, r0             @ r1 -> the outing's record
    ldrb r0, [r1, #4]
    lsls r0, r0, #31
    beq 2f
    ldrb r0, [r1, #1]           @ "Ichijo-san's"
    lsls r0, r0, #25
    lsrs r0, r0, #29
    bl person
    ldr r3, =BASE + plan_s - start
    bl puts
    b 4f
2:  ldr r3, =BASE + plan_with - start       @ "With Ichijo-san" (" and friends")
    bl puts
    ldrb r0, [r2, #4]
    bl person
    ldrb r0, [r1, #1]
    lsls r0, r0, #28
    bpl 4f
    ldr r3, =BASE + plan_friends - start
    bl puts
4:  strb r7, [r4]
    adds r4, #1
    ldrh r0, [r1, #4]
    lsrs r0, r0, #7
    adds r5, #2
    b 6f
5:  ldr r3, =BASE + plan_job - start        @ "Job: Burger Shop"
    bl puts
    ldrb r0, [r5]
    adds r0, #0x19
6:  strb r6, [r4]
    movs r3, #0x19
    strb r3, [r4, #1]
    strb r7, [r4, #2]
    strb r0, [r4, #3]
    adds r4, #4
    ldr r3, =PLAN_BACK
plan_r3:
    bx r3
person:                         @ r0 = who: their name's label
    adds r0, #0x49
    strb r0, [r4, #2]
    movs r0, #0x15
    strb r0, [r4, #1]
    strb r6, [r4]
    adds r4, #3
    bx lr
puts:                           @ copy r3 to r4 without its 00
    ldrb r0, [r3]
    cmp r0, #0
    beq 7f
    strb r0, [r4]
    adds r3, #1
    adds r4, #1
    b puts
7:  bx lr
    .ltorg

    .balign 4
    .global defaults
defaults:                       @ r3 -> the new save's data (any alignment): the default names, then back into the game's init
    ldr r1, =BASE + defname - start
    movs r0, #0x14
    adds r0, r0, r3
    movs r4, #12
1:  ldrb r2, [r1]
    strb r2, [r0]
    adds r1, #1
    adds r0, #1
    subs r4, #1
    bne 1b
    movs r0, #0x20
    adds r0, r0, r3
    movs r4, #12
2:  ldrb r2, [r1]
    strb r2, [r0]
    adds r1, #1
    adds r0, #1
    subs r4, #1
    bne 2b
    movs r2, #0
    ldr r0, =DEFAULTS_BACK
    bx r0
    .ltorg
    .balign 4
defname: .byte DEFNAME_BYTES
map:     .incbin "map.bin"
full_months: .byte FULL_MONTHS
plan_job:     .byte PLAN_JOB
plan_with:    .byte PLAN_WITH
plan_friends: .byte PLAN_FRIENDS
plan_s:       .byte PLAN_S
    .balign 4
widths:  .incbin "widths.bin"
glyphs:  .incbin "glyphs.bin"
"""


FULL_MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']


PLAN_WORDS = {'PLAN_JOB': 'Job: ', 'PLAN_WITH': 'With ', 'PLAN_FRIENDS': ' and friends', 'PLAN_S': '’s'}


def coded(text):
    """English as the bytes of a 0-terminated .byte list: letters, digits and space one byte, the rest full-width."""
    out = b''.join(c.encode() if c == ' ' or c.isascii() and c.isalnum() else sjis(c).to_bytes(2, 'big') for c in text)
    return ','.join(str(b) for b in out + b'\0')


def build():
    """(blob for CODE, {symbol: offset})."""
    glyphs, widths = font()
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        (t / 'glyphs.bin').write_bytes(glyphs)
        (t / 'widths.bin').write_bytes(widths)
        (t / 'map.bin').write_bytes(table())
        g = game.PRINTER
        thumb = lambda a: f'{0x08000000 + a + 1:#x}'
        font_at = f'ldr r0, ={g["font"]:#x}' if 'font' in g else 'ldr r0, =STATE\n    ldr r0, [r0]\n    ldr r0, [r0, #0x20]'
        asm = ASM.replace('FONT_BASE', font_at)
        asm = asm.replace('STRCAT_HEAD', g.get('strcat_head', 'push {r4, r5, r6, lr}; adds r4, r0, #0; adds r6, r1, #0; movs r1, #0'))
        equ = {'MARGIN': str(MARGIN), 'SP_PX': str(SPACE), 'DIGIT_PX': str(widths[CHARS.index('0')]), 'NAME_PX': str(NAME_PX), 'LABEL_GAP': str(LABEL_GAP), 'MENU_PAD': str(MENU_PAD), 'BASE': f'{0x08000000 + CODE:#x}', 'STATE': f'{g["state"]:#x}', 'NUMBER': thumb(g['number']),
               'BYTE_TO_SJIS': thumb(g['byte_to_sjis']), 'READER_RETURN': thumb(g['reader'] + 10),
               'TYPED_RETURN': thumb(g['typed_return']), 'SPACE_RETURN': thumb(g['space'] + 0x10), 'MEASURE_BACK': thumb(g.get('measure_back', 0)), 'PRICE_BACK': thumb(g.get('price', {}).get('back', 0)), 'STRCAT_BACK': thumb(g.get('strcat_back', 0)), 'STRCPY_BACK': thumb(g.get('strcpy_back', 0)), 'INSTANT_RETURN': thumb(g['instant'] + 10)}
        defname = ','.join(str(b) for b in name_bytes(DEFAULT_NAMES[0]) + name_bytes(DEFAULT_NAMES[1]))
        equ['DEFAULTS_BACK'] = thumb(g.get('defaults_back', 0))
        pl = g.get('plan', {})
        equ.update(GET_STATE=thumb(pl.get('get_state', 0)), PLANS=f'{0x08000000 + pl.get("table", 0):#x}', PLAN_BACK=thumb(pl.get('back', 0)))
        for k, text in PLAN_WORDS.items():
            asm = asm.replace('.byte ' + k + '\n', '.byte ' + coded(text) + '\n')
        d = game.DATE if 'month_base' in getattr(game, 'DATE', {}) else None
        equ.update(MONTH_BASE=str(d['month_base']) if d else '0', NUM_BACK=thumb(d['back']) if d else '0',
                   GETVAR=thumb(d['getvar']) if d else '0', FMT_LOOP=thumb(d['loop']) if d else '0')
        inline = d and d.get('inline')          # month name written as bytes, not a label (a full table: no index left)
        equ['MONTH_INLINE'] = '1' if inline else '0'
        asm = asm.replace('MONTH_NAMES', ','.join(str(b) for m in d['months'] for b in m.encode().ljust(4, b'\0')[:4])
                          if inline else '0')
        asm = asm.replace('MONTH_SUFFIX', ','.join(str(b) for b in d['suffix'].encode() + b'\0') if inline else '0')
        asm = asm.replace('DEFNAME_BYTES', defname)
        asm = asm.replace('FULL_MONTHS', ','.join(str(b) for m in FULL_MONTHS for b in m.encode().ljust(10, b'\0')))
        (t / 'p.s').write_text(''.join(f'    .equ {k}, {v}\n' for k, v in equ.items()) + asm)
        run = lambda *a: subprocess.run(a, cwd=t, check=True, capture_output=True, text=True).stdout
        run('clang', '--target=armv4t-none-eabi', '-c', 'p.s', '-o', 'p.o')
        run('llvm-objcopy', '-O', 'binary', '-j', '.text', 'p.o', 'p.bin')
        syms = {line.split()[-1]: int(line.split()[0], 16) for line in run('llvm-nm', 'p.o').splitlines()
                if len(line.split()) == 3}
        relocs = run('llvm-objdump', '-r', 'p.o')
        assert 'R_ARM' not in relocs, 'unresolved relocations:\n' + relocs
        return (t / 'p.bin').read_bytes(), syms


def apply(rom: bytearray):
    blob, syms = build()
    assert set(rom[CODE:CODE + len(blob)]) <= {0, 0xff}, f'{CODE:#x} is not free'
    rom[CODE:CODE + len(blob)] = blob

    def patch(at, old, new):
        assert rom[at:at + len(old)] == old, f'{at:#x} is not the expected code'
        rom[at:at + len(new)] = new

    ptr = lambda name: struct.pack('<I', 0x08000000 + CODE + syms[name] | 1)
    h = bytes.fromhex
    def jump(at, orig, name, reg=0):
        """ldr rX, =name; bx rX. The literal must be 4-aligned, so an unaligned site gets a nop before it."""
        pad = at % 4
        code = bytes([1 if pad else 0, 0x48 + reg, reg << 3, 0x47]) + (h('c046') if pad else b'')
        patch(at, h(orig), code + ptr(name))

    g = game.PRINTER
    jump(g['reader'], '25780134281c00f0', 'reader')
    jump(g['lookup'], '00b5fff7', 'lookup', reg=1)
    jump(g['typed'], '3268117b', 'typed')
    if 'measure' in g:
        jump(g['measure'], 'f0b5051c0f1c0026', 'measure', reg=3)
    if 'price' in g:            # shop lists: name widths in px, not characters, and prices in a straight column
        c = g['price']
        patch(c['div'], h(c['div_was']), h('c046c046'))     # the widest name stays in px (was / 12)
        patch(c['mode'], h('0121'), h('0321'))              # each name's width in px (was its characters)
        jump(c['pad'], '002e00da0026013e01204042', 'price')
    if 'strcat' in g:
        jump(g['strcat'], g.get('strcat_old', '70b5041c0e1c0021'), 'strcat', reg=3)
        jump(g['strcpy'], '30b5051c0c1c201c', 'strcpy', reg=3)
    if 'plan' in g:             # the schedule's plans: "Burger Shop" + でバイト, a name + の / と / たちと are bytes in the code
        jump(g['plan']['at'], g['plan']['was'], 'plan')
    if INSTALL_DEFAULTS and 'defaults' in g:     # only where the name entry has been ported
        jump(g['defaults'], '6620187572205875181c', 'defaults')
    jump(g['instant'], '3168887a8a79', 'instant')
    d = getattr(game, 'DATE', {})
    if 'month_base' in d:
        jump(d['hook'], '35780136386b31780136', 'month', reg=3)
    if 'plans' in d:            # a date row built in code (itoa, 月, itoa, 週): call plans_week through a `bx r3` within bl range
        at, end, was, bx_r3 = d['plans']
        assert rom[bx_r3:bx_r3 + 2] == h('1847'), f'{bx_r3:#x} is not bx r3'
        off = bx_r3 - (at + 6 + 4)                      # adds r0,r5; ldr r1,[sp]; ldr r3,=plans_week; bl bx_r3; adds r5,r0; b end
        lit = (at + 14 + 3) & ~3
        code = h('281c0099') + struct.pack('<H', 0x4b00 | (lit - ((at + 4 + 4) & ~3)) >> 2)
        code += struct.pack('<HH', 0xf000 | off >> 12 & 0x7ff, 0xf800 | off >> 1 & 0x7ff) + h('051c')
        code += struct.pack('<H', 0xe000 | (end - (at + len(code) + 4)) >> 1 & 0x7ff)
        code += b'\0' * (-(at + len(code)) % 4) + ptr('plans_week')
        assert len(code) <= end - at
        patch(at, h(was), code + h('c046') * ((end - at - len(code)) // 2))
    jump(g['space'], '11480268117b937a', 'space')
    for k, at in enumerate(g.get('grid_masks', ())):   # name-entry pages: a u16 a row, a bit a cell the cursor may land on (the kana layout has blanks)
        n = 5 if k < 2 else 2                           # the symbol page fills only its first two rows
        patch(at, rom[at:at + 2 * n], struct.pack('<H', 0x0fdf) * n)
    if 'byte_table' in g:       # one-byte codes 0x61-0x7a are katakana in the game; typed lowercase letters (name entry) are drawn as Latin
        for n in range(26):
            at = g['byte_table'] + 2 * (0x61 + n)
            patch(at, rom[at:at + 2], struct.pack('<H', sjis(chr(0x61 + n))))
