"""This game's picture redraws: SPEC (picture id -> lettering to draw, see redraw.py) and the free ROM range they are packed
into. The only game-specific file of the redraw tool."""
from letter import chunky, notches, paint, shift

FREE, END = 0x7b0000, 0x7e0000            # redrawn pictures and town sheets go here (printer code starts at 0x7e0000)
# sprite sets (tools/gfx/sprites.py): id -> (u16 word-offset table, index); the stream is table + 4 * table[index]
SETS = {
    'logo': (0x774664, 2),            # title logo 新きせかえ物語, table inside raw resource b05-0164
}
# speaker name plates (tools/gfx/plates.py): u16 word-offset table of sprite sets, `end` = where the original sets end,
# `colours` = {entry to take as the blank plate: entries of that colour}, `blank` = its column with no lettering, `top` = the row of the cap line on the plate
PLATES = dict(table=0x73e72c, count=21, end=0x73fdc6, blank=8, top=4,
    colours={0: (0, 1, 2, 16, 17, 18), 8: (3, 4, 5, 7, 8, 9), 20: (13, 14, 15, 19, 20)}, names={
    0: 'Ichijo', 1: 'Tsujii', 2: 'Sakuragi', 3: 'Kanako', 4: 'Ayaka', 5: 'Akemi', 7: 'Sakuragi', 8: 'Mari', 9: 'Mimi',
    13: 'Teacher', 14: 'Teacher', 15: 'Teacher', 16: 'Hanamori', 17: 'Nishida', 18: 'Hayakawa', 19: 'Everyone', 20: 'Clerk'})
WHITE, YELLOW = (255, 255, 255), (255, 247, 0)



def status_panel(img):
    """The Status panel with the crystal ball: title bar and the five stat pills, in the chunky letters with the soft
    darker shadow the original has."""
    px, pal = img.load(), img.getpalette()
    near = lambda c: min(range(len(pal) // 3), key=lambda i: sum((pal[3 * i + k] - c[k]) ** 2 for k in range(3)))  # noqa: E731

    def write(text, box, x, y, fill, ink):
        x0, y0, x1, y1 = box
        paint(img, {(i, j) for i in range(x0, x1) for j in range(y0, y1)}, fill)
        pts, w = chunky(text, 'big')
        pts = shift(pts, x if x is not None else (x0 + x1 - w) // 2, y)
        base = pal[3 * fill:3 * fill + 3]
        paint(img, shift(pts, 1, 1), near([v * 78 // 100 for v in base]))
        paint(img, notches(pts), near([(v + 2 * i) // 3 for v, i in zip(base, ink)]))
        paint(img, pts, near(ink))

    write('Status', (134, 4, 218, 18), None, 6, near((255, 33, 66)), YELLOW)
    for y, text in STATUS_PILLS:
        write(text, (126, y + 1, 220, y + 14), 129, y + 2, px[217, y + 7], WHITE)


def credit(text):
    """A staff credit's role line (rows 0-15): small letters low in the line like the original; the name stays."""
    def draw(img):
        pal = img.getpalette()
        near = lambda v: min(range(len(pal) // 3), key=lambda i: sum((pal[3 * i + k] - v) ** 2 for k in range(3)))  # noqa: E731
        paint(img, {(x, y) for x in range(img.width) for y in range(16)}, near(0))
        pts, w = chunky(text)
        assert w <= img.width, f'{text!r} is {w} px wide'
        pts = shift(pts, (img.width - w) // 2, 5)
        paint(img, notches(pts), near(115))
        paint(img, pts, near(235))
    return draw


def banner(img):
    """b02-0250, the 祝レギュラー banner behind the new regular: the red brush letters are painted out with the cloth
    and "Go," / "starter!" written in red, 2x the dialogue font, either side of his head as the Japanese is."""
    import json
    from pathlib import Path
    from PIL import Image
    repo = Path(__file__).resolve().parents[2]
    font = json.loads((repo / 'src/font/en-vwf.json').read_text())
    sheet = Image.open(repo / 'src/font/en-vwf.png').convert('L')
    px, pal = img.load(), img.getpalette()
    rgb = lambda i: pal[3 * i:3 * i + 3]  # noqa: E731
    near = lambda c: min(range(len(pal) // 3), key=lambda i: sum((pal[3 * i + k] - c[k]) ** 2 for k in range(3)))  # noqa: E731
    red = lambda i: (lambda c: c[0] > 150 and (c[1] < 110 or (c[0] - c[1] > 35 and c[2] >= c[1] - 8)))(rgb(i))  # noqa: E731   brush, pink fringe (not skin)
    cloth = near((250, 250, 250))
    for y in range(0, 50):
        for x in range(40, 222):
            if red(px[x, y]) and not (106 <= x < 125 and y >= 14):      # his face (mouth, cheeks) is not lettering
                px[x, y] = cloth
    ink = near((220, 20, 50))
    for (x0, x1), text in (((44, 100), 'Go,'), ((134, 218), 'starter!')):
        w = 2 * sum(font['widths'][c] for c in text)
        pen, top = x0 + (x1 - x0 - w) // 2, 14 - 2 * 3
        for c in text:
            n = ord(c) - font['first']
            gx, gy = n % 16 * 8, n // 16 * 16
            for yy in range(16):
                for xx in range(8):
                    if sheet.getpixel((gx + xx, gy + yy)) < 128:
                        for dy in range(2):
                            for dx in range(2):
                                X, Y = pen + 2 * xx + dx, top + 2 * yy + dy
                                assert px[X, Y] == cloth or not red(px[X, Y]), (text, X, Y)
                                px[X, Y] = ink
            pen += 2 * font['widths'][c]


STATUS_PILLS = [(22, 'Stamina'), (38, 'Smarts'), (54, 'Cheer'), (70, 'Kindness'), (86, 'Beauty')]
SPEC = {
    'b05-0159': [status_panel],
    'b02-0250': [banner],
    # staff credits: the role line is redrawn, the names stay as they are
    **{f'b02-{i:04d}': [credit(t)] for i, t in (
        (259, 'Program'), (260, 'Program'), (261, 'Graphics'), (262, 'Graphics'), (263, 'Script'), (264, 'Scenario'),
        (265, 'Sound'), (266, 'Graphics Support'), (267, 'Concept/Production'), (268, 'Producer'),
        (269, 'Produced & Published by'))},
}

# Town-map shop bubbles (tools/gfx/tiles.py). Sheet 5 of the town tile sheets (bank-0 table TILE_TABLE, entry 5) is
# 256 4bpp tiles, 16 per row. A bubble is drawn from OBJ cells (32x16, 16x16, 8x16) set side by side; each cell is a
# grid of sheet tiles, read from the map's cell table (EWRAM 0x02007ff0, tile list 0x02008068 on the town map).
# '|' splits a label into parts, each centred in its own span of top-row tile columns (third item): tiles that are
# identical in the original (ショップ, 店) may be swapped between bubbles by another area, so they must get the same pixels. Cells are given here as rows of sheet tile numbers, left to right; the English replaces the white text (index 1).
TILE_TABLE = 0x155344
def _c(top, bottom):
    return [list(top), list(bottom)]
_G = 0x4f   # blank tile
TOWN_LABELS = [
    ('FLOWERS', [_c((0, 1, 2, 3), (0x10, 0x13, 0x13, 0x13)), _c((4, 5, 6, _G), (0x14, 0x13, 0x16, _G))]),
    ('PET|SHOP', [_c((0x40, 0x41, 0x42, 0x43), (0x10, 0x15, 0x13, 0x13)), _c((0x44, 0x45, 0x46, _G), (0x13, 0x13, 0x16, _G))], [(0, 4), (4, 7)]),
    ('TERRACE CAFE', [_c((0x30, 0x31, 0x32, 0x33), (0x10, 0x14, 0x13, 0x13)), _c((0x34, 0x35, 0x36, _G), (0x13, 0x13, 0x16, _G))]),
    ('SWIM|CLUB', [_c((0x60, 0x61, 0x62, 0x63), (0x10, 0x14, 0x13, 0x13)), _c((0x64, 0x65, 0x66, 0x67), (0x13, 0x13, 0x13, 0x16))], [(0, 3), (4, 8)]),
    ('BOOKS', [_c((0xc0, 0xc1, 0xc2, 0xc3), (0xd0, 0xd1, 0xd2, 0xd3))]),
    ('CD|SHOP', [_c((0x50, 0x51, 0x52, 0x53), (0x10, 0x13, 0x13, 0x13)), _c((0x54, 0x55), (0x15, 0x16))], [(0, 3), (3, 6)]),
    ('DINER', [_c((0x80, 0x81, 0x82, 0x83), (0x10, 0x13, 0x14, 0x13)), _c((0x84,), (0x16,))], [(1, 5)]),
    ('KARAOKE', [_c((0x70, 0x71, 0x72, 0x73), (0x10, 0x13, 0x13, 0x15)), _c((0x74,), (0x16,))]),
    ('BOUTIQUE', [_c((0xa0, 0xa1, 0xa2, 0xa3), (0x10, 0x15, 0x13, 0x13)), _c((0xa4,), (0x16,))], [(1, 5)]),
    ('JOBS', [_c((0xb0, 0xb1, 0xb2, 0xb3), (0x10, 0x15, 0x13, 0x13)), _c((0xb4,), (0x16,))]),
    ('GIFTS', [_c((0x85, 0x86, 0x87, 0x88), (0x95, 0x96, 0x97, 0x98)), _c((0x89,), (0x99,))], [(0, 3)]),
    ('CAFE', [_c((0xa5, 0xa6, 0xa7, 0xa8), (0xb5, 0xb6, 0xb7, 0xb8)), _c((0xa9,), (0xb9,))], [(0, 3)]),
    ('CLASS', [_c((7, 8, 9, _G), (0x17, 0x18, 0x19, _G))]),
    ('KIMONO', [_c((0x68, 0x69, 0x6a, 0x6b), (0x78, 0x79, 0x7a, 0x7b))]),
    ('LIBRARY', [_c((0x27, 0x28, 0x29, 0x2a), (0x37, 0x38, 0x39, 0x3a)), _c((0x2b,), (0x3b,))]),
    ('SWEETS', [_c((0x47, 0x48, 0x49, 0x4a), (0x57, 0x58, 0x59, 0x5a)), _c((0x4b,), (0x5b,))]),
    ('CLOTHES', [_c((0xc4, 0xc5, 0xc6, 0xc7), (0xd4, 0xd5, 0xd6, 0xd7)), _c((0xc8,), (0xd8,))]),
    ('PARK', [_c((0xc9, 0xca, 0xcb, 0xcc), (0xd9, 0xda, 0xdb, 0xdc))]),
    ('ITALIAN FOOD', [_c((0xe0, 0xe1, 0xe2, 0xe3), (0x10, 0x13, 0x13, 0x13)), _c((0xe4, 0xe5, 0xe6, 0xe7), (0x13, 0x13, 0x13, 0x15)),
                 _c((0xe8,), (0x16,))]),
    ('BURGERS', [_c((0xf0, 0xf1, 0xf2, 0xf3), (0x10, 0x13, 0x14, 0x13)), _c((0xf4, 0xf5, 0xf6, 0xf7), (0x13, 0x13, 0x13, 0x13)),
                 _c((0xf8,), (0x16,))], [(1, 9)]),
    ('GLAM', [_c((_G, 0xcd, 0xce, 0xcf), (_G, 0xdd, 0xde, 0xdf))]),
    ('CRAFT', [_c((_G, 0xea, 0xeb, 0xec), (_G, 0xfa, 0xfb, 0xfc))]),
    ('COOK', [_c((_G, 0xed, 0xee, 0xef), (_G, 0xfd, 0xfe, 0xff))]),
    ('TRAIN', [_c((0x8a, 0x8b, 0x8c, _G), (0x9a, 0x9b, 0x9c, _G))]),
    ('CAKES', [_c((0x20, 0x21, 0x22, 0x23), (0x11, 0x12, 0x25, 0x26)), _c((0x24,), (0xbe,))]),
    ('RAMEN', [_c((0x90, 0x91, 0x92, 0x93), (0x75, 0x76, 0x77, 0xbf)), _c((0x94, 0xe9), (0x6c, 0x6d))]),
]

# Town-map BG signs and name plates: grid = rows of tile numbers within town sheet `sheet` (as laid out by the map's
# tilemap, screenblock 6), ink/fill palette indices, rect = the area to paint out (default: every ink pixel).
# A grid number past 0xff runs on into the next sheets (the map's own tile numbering from sheet 2).
# The town map (compressed resource `res`): a building hides the left third of 桜木's plate, too little room left for the
# name, so the one 16x16 map block there shows the plate's own left tiles (unused by the original map) instead.
TOWN_BLOCKS = [dict(res=(1, 1), at=0x36d8, was=(0xa13a, 0x5131, 0xa14a, 0x52aa), new=(0x5130, 0x5131, 0x52a9, 0x52aa))]
# The shop bubbles on the town map "breathe" (routine at ROM `0x2098`): 8 words say how much each step shrinks them,
# 8 signed bytes how far their pieces slide apart. Scaled or slid lettering loses pixels, so English is held still.
TOWN_PULSE = dict(at=0x152d34, was=(7, 15, 23, 30, 23, 15, 7, 0))
TOWN_BREATHE = False      # the game breathes its bubbles by scaling them, which drops whole pixel rows of the lettering
TOWN_SLIDE = dict(at=0x152d54, was=bytes.fromhex('ffffffff01010101'))
TOWN_SIGNS = [
    dict(text='HOME', sheet=2, grid=[[0x2c, 0x2d, 0x2e], [0x3c, 0x3d, 0x3e]], ink=1, fill=4),        # 自宅
    dict(text='AYAKA', sheet=2, grid=[[0xd0, 0xd1, 0xd2, 0xd3], [0xd4, 0xd5, 0xd6, 0xd7]], ink=1, fill=4),   # 文香
    dict(text='ICHIJO', sheet=4, grid=[[0xa1, 0xa2, 0xa3, 0xa4], [0xa5, 0xa6, 0xa7, 0xa8]], ink=1, fill=4),  # 一条
    dict(text='CAFE', sheet=3, grid=[[0xad, 0xae, 0xaf], [0xbd, 0xbe, 0xbf]], ink=0xb, fill=0xa, rect=(2, 2, 20, 11)),  # COFEE
    dict(text='TEA', sheet=3, grid=[[0x7d, 0x7e, 0x7f], [0x8d, 0x8e, 0x8f]], ink=0xb, fill=9, rect=(3, 3, 21, 9),     # 甘味
         pixels=['#####..####...##.', '..#....#.....#..#', '..#....###...#..#', '..#....#.....####', '..#....#.....#..#', '..#....####..#..#']),
    dict(text='KING', sheet=3, grid=[[0x79, 0x7a, 0x7b], [0x89, 0x8a, 0x8b]], ink=0xb, fill=9, rect=(4, 2, 19, 9)),    # 太王 (the ramen shop)
    dict(text='AKEMI', sheet=2, grid=[[0x281, 0x282, 0x2b6, 0x2b7], [0x291, 0x292, 0x2c6, 0x2c7]], ink=1, fill=4),     # 明美
    dict(text='TSUJII', sheet=2, grid=[[0x2f8, 0x2f9, 0x2fa, 0x2fb], [0x2fc, 0x2fd, 0x2fe, 0x2ff]], ink=1, fill=4),    # 辻井
    dict(text='KANAKO', sheet=2, grid=[[0x2e0, 0x1e0, 0x1e1, 0xe5, 0xe6], [0x2f0, 0x1f0, 0x1f1, 0xf5, 0xf6]], ink=1, fill=4),   # 加奈子
    dict(text='SAKURAGI', sheet=2, grid=[[0x130, 0x131, 0x133, 0x2de], [0x2a9, 0x2aa, 0x2ab, 0x2ee]], ink=1, fill=4,
         stretch=True),     # 桜木
]
# OBJ tiles drawn over a sign (the building in front of 桜木): obj = (sheet, rows of tiles, sheet 5 is 16 tiles wide), bg = the
# sign tiles under them (grid numbering as above). Where an OBJ pixel copies the old sign, it takes the new sign's pixel.
TOWN_OVERLAYS = [dict(obj=(5, [[0xaa, 0xab], [0xba, 0xbb]]), bg=(2, [[0x130, 0x131], [0x2a9, 0x2aa]]))]
# Town map resource b01-0001 (decoded): OBJ records (u32 length, then records), the cell table (u16 shape/size << 10 | first
# piece), the piece list (sheet-5 tile per OBJ VRAM tile). tools/gfx/bubbles.py cuts each bubble to BUBBLE_PAD px either side.
TOWN_RES, TOWN_OBJ, TOWN_CELLS, TOWN_PIECES, TOWN_PIECES_N = (1, 1), 0x98, 0x3f98, 0x4010, 367
TOWN_SHEET_KEEP = (0xaa, 0xab, 0xba, 0xbb)    # sheet-5 tiles TOWN_OVERLAYS writes into: never merged or reused
BUBBLE_PAD = 4
