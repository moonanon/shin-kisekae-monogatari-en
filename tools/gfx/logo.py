#!/usr/bin/python3
"""Draw the English title logo into reference/gfx/en/logo.png (then `sprites.py take logo` commits the changed pixels).

The series title is "Dress-Up Story" (Mari-chan's README), so 新きせかえ物語 is "New Dress-Up Story". Like the original:
"New" in gold (新), "Dress-Up" in white (きせかえ), "Story" in gold (物語) in one line, a green leaf, a gold swoosh,
each letter with a dark edge on its lower right and a thick pink halo. The letters are our own round-pen strokes
(letter.pen), so no font is involved. Only the logo's own 16 colours
are used, inside the original sprite area."""
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / 'text')]
import game  # noqa: E402
import sprites  # noqa: E402
from letter import pen, shift, spline  # noqa: E402

CLEAR, WHITE, GREEN, GREY, ROSE, BROWN, OLIVE, RED, ORANGE, GOLD, YELLOW = range(11)
WINE, DEEP, PINK, LIGHT, MAGENTA = 11, 12, 13, 14, 15
UX, UY, WIDTH, GAP, SPACE, X0 = 1.45, 2.5, 4.0, 0.75, 5, 22     # letter.pen: px a unit, pen, air; first stem
BOUNCE = (0, 1, -1)
LEAF = (148, 5)
SWOOSH = [(34, 41), (18, 40), (7, 42), (6, 45), (16, 47), (40, 45), (70, 44), (120, 45.5), (170, 45), (200, 42), (222, 36)]


def main():
    rom = game.ROM.read_bytes()
    d = sprites.stream(rom, sprites.where(rom, 'logo')[2])
    img = sprites.decode(d)
    W, H = img.size
    body, y0 = {}, 9                        # pixel -> fill colour; row of the cap line
    # one line, as 新 | きせかえ | 物語: gold, white, gold
    x = X0
    for word, colour in (('New', YELLOW), ('Dress-Up', WHITE), ('Story', YELLOW)):
        pts, _ = pen(word, UX, UY, WIDTH, GAP, bounce=BOUNCE)
        body.update(dict.fromkeys(shift(pts, x, y0), colour))
        x = max(p[0] for p in shift(pts, x, y0)) + SPACE + 2
    # the swoosh: a loop at the lower left, then a line under the words that rises at the right end
    ss = 8
    sw = Image.new('L', (W * ss, H * ss), 0)
    sd = ImageDraw.Draw(sw)
    path = spline(SWOOSH, 16)
    for i, (px_, py_) in enumerate(path):
        r = ss * (0.75 + 0.75 * math.sin(math.pi * i / (len(path) - 1)))
        for j in range(8):
            q = path[min(i + 1, len(path) - 1)]
            a, b = px_ + (q[0] - px_) * j / 8, py_ + (q[1] - py_) * j / 8
            sd.ellipse((a * ss - r, b * ss - r, a * ss + r, b * ss + r), fill=255)
    sw = sw.resize((W, H), Image.BOX)
    for yy in range(H):
        for xx in range(W):
            if sw.getpixel((xx, yy)) >= 110 and not any((xx + i, yy + j) in body and body[xx + i, yy + j] != -1
                                                        for i in (-1, 0, 1) for j in (-1, 0, 1)):
                body[(xx, yy)] = -1
    body = {p: YELLOW if c == -1 else c for p, c in body.items()}
    # a leaf on the U, as on the original's か
    for j, row in enumerate(['...##.', '..####', '.#####', '.#####', '#####.', '#####.', '.###..', '.#....']):
        for i, ch in enumerate(row):
            if ch == '#':
                body[(LEAF[0] + i, LEAF[1] + j)] = GREEN

    out = Image.new('P', (W, H), CLEAR)
    out.putpalette(img.getpalette())
    op = out.load()

    def grow(pts, r):
        s = set()
        for (a, b) in pts:
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    if dx * dx + dy * dy <= r * r + r:
                        s.add((a + dx, b + dy))
        return s
    inside = lambda p: 0 <= p[0] < W and 0 <= p[1] < H  # noqa: E731
    for p in grow(body, 4):
        if inside(p):
            op[p] = LIGHT
    for p in grow(body, 3):
        if inside(p):
            op[p] = PINK
    for p in grow(body, 1):
        if inside(p):
            op[p] = MAGENTA
    edge = {YELLOW: ORANGE, WHITE: ROSE, GREEN: OLIVE}
    shade = {YELLOW: GOLD, WHITE: GREY, GREEN: GREEN}
    for (a, b), c in body.items():
        if not inside((a, b)):
            continue
        right, down = body.get((a + 1, b)), body.get((a, b + 1))
        if down != c or right != c:
            v = edge[c]                       # the dark rim on the lower right
            if body.get((a - 1, b)) != c and down == c and c != GREEN:
                v = c                         # left edge stays light
        elif body.get((a + 1, b + 1)) != c or body.get((a, b + 2)) != c:
            v = shade[c]
        else:
            v = c
        op[a, b] = v
    # deep shadow one pixel below/right of the letters, on the halo
    for (a, b), c in body.items():
        for p in ((a + 1, b + 1), (a, b + 1)):
            if inside(p) and p not in body and op[p] == MAGENTA:
                op[p] = DEEP
    # close the pinholes the halo leaves between the words and the swoosh
    seen, todo = set(), [(i, j) for i in range(W) for j in (0, H - 1)] + [(i, j) for i in (0, W - 1) for j in range(H)]
    while todo:
        p = todo.pop()
        if p in seen or not inside(p) or op[p] != CLEAR:
            continue
        seen.add(p)
        todo += [(p[0] + i, p[1] + j) for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1))]
    for yy in range(H):
        for xx in range(W):
            if op[xx, yy] == CLEAR and (xx, yy) not in seen:
                op[xx, yy] = LIGHT
    # keep only what the sprites can show
    spr, _, (x0, y0, _, _) = sprites.layout(d)
    shown = Image.new('1', (W, H), 0)
    for t, w, h, sx, sy in spr:
        shown.paste(1, (sx - x0, sy - y0, sx - x0 + w, sy - y0 + h))
    sh = shown.load()
    lost = sum(1 for yy in range(H) for xx in range(W) if op[xx, yy] and not sh[xx, yy])
    for yy in range(H):
        for xx in range(W):
            if not sh[xx, yy]:
                op[xx, yy] = CLEAR
    sprites.EN.mkdir(parents=True, exist_ok=True)
    out.save(sprites.EN / 'logo.png')
    out.convert('RGB').resize((W * 6, H * 6), Image.NEAREST).save(sprites.EN / 'logo-x6.png')
    print('logo ->', (sprites.EN / 'logo.png').relative_to(game.REPO), f'({lost} pixels outside the sprites dropped)')


if __name__ == '__main__':
    main()
