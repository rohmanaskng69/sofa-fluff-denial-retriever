#!/usr/bin/env python3
"""Sofa Fluff Denial — one editorial-cartoon frame, drawn by a program.

A golden retriever sits in passport pose in the crater of a sofa cushion
that has clearly exploded around him: two torn coral halves gape open with
pale lining and stuffing teeth, one connected spill of fluff runs from the
crater down the sofa front to a pile on the floor, and a wig of fluff sits
on his head. One paw is raised palm-out — "never touched it" — while his
half-lidded side glance and crooked smirk deny everything. A tilted formal
portrait of the same dog in a bow tie hangs on the wall behind him.

Pure standard library: a tiny scanline rasteriser renders at 2x and box
downsamples to a deterministic 1024x1024 PNG at $OUTPUT_DIR/entry.png
(default /output/entry.png). No text anywhere in the picture.
"""

import math
import os
import struct
import zlib

SS = 2                      # supersample factor
W = H = 1024 * SS           # internal canvas

# Palette: warm cream room, teal sofa, coral cushion, golden dog, white fluff.
INK = (58, 36, 24)
WALL_TOP = (246, 231, 205)
WALL_BOT = (233, 211, 172)
FLOOR = (176, 122, 79)
FLOOR_DK = (152, 102, 64)
RUG = (196, 90, 74)
RUG_RING = (222, 158, 110)
TEAL = (23, 126, 122)
TEAL_DK = (15, 95, 99)
TEAL_LT = (45, 150, 143)
CORAL = (232, 93, 79)
CORAL_DK = (196, 68, 58)
LINING = (250, 226, 196)
GOLD = (233, 168, 58)
GOLD_DK = (199, 130, 38)
EAR = (176, 108, 42)
CREAM = (255, 243, 214)
FLUFF = (255, 250, 240)
FLUFF_SH = (232, 220, 200)
FLUFF_OL = (150, 118, 88)
NOSE = (46, 30, 26)
PAD = (146, 84, 70)
RED = (178, 44, 44)
SAGE = (168, 184, 150)
WOOD = (110, 72, 44)


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def set_row(self, y, x0, x1, color):
        y = int(y)
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0))
        x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        self.px[i:i + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)

    def poly(self, pts, color):
        """Scanline polygon fill; pts in 1024-space."""
        p = [(x * SS, y * SS) for x, y in pts]
        ys = [q[1] for q in p]
        y0, y1 = int(min(ys)), int(max(ys))
        n = len(p)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            nodes = []
            for i in range(n):
                x1, yy1 = p[i]
                x2, yy2 = p[(i + 1) % n]
                if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                    nodes.append(x1 + (yc - yy1) / (yy2 - yy1) * (x2 - x1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.set_row(y, nodes[i], nodes[i + 1], color)

    def ellipse_pts(self, cx, cy, rx, ry, rot=0.0, seg=56):
        a = math.radians(rot)
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for i in range(seg):
            t = 2 * math.pi * i / seg
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        return pts

    def ellipse(self, cx, cy, rx, ry, color, rot=0.0):
        self.poly(self.ellipse_pts(cx, cy, rx, ry, rot), color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def line(self, p1, p2, width, color):
        """Thick segment with round caps."""
        steps = max(2, int(math.hypot(p2[0] - p1[0], p2[1] - p1[1]) / 3))
        for i in range(steps + 1):
            t = i / steps
            self.circle(p1[0] + (p2[0] - p1[0]) * t,
                        p1[1] + (p2[1] - p1[1]) * t, width / 2, color)

    def path(self, pts, width, color):
        for i in range(len(pts) - 1):
            self.line(pts[i], pts[i + 1], width, color)

    def outline(self, pts, width, color=INK, close=True):
        q = list(pts) + ([pts[0]] if close else [])
        self.path(q, width, color)

    def shape(self, pts, fill, width=7, color=INK):
        self.poly(pts, fill)
        if width:
            self.outline(pts, width, color)

    def ell_o(self, cx, cy, rx, ry, fill, width=7, rot=0.0, color=INK):
        pts = self.ellipse_pts(cx, cy, rx, ry, rot)
        self.poly(pts, fill)
        if width:
            self.outline(pts, width, color)

    def rrect_pts(self, x, y, w, h, r):
        pts = []
        for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                           (x + r, y + h - r, 90), (x + r, y + r, 180)):
            for i in range(9):
                t = math.radians(a0 + 90 * i / 8)
                pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
        return pts

    def rrect(self, x, y, w, h, r, fill, width=7, color=INK):
        self.shape(self.rrect_pts(x, y, w, h, r), fill, width, color)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color):
        pts = []
        seg = max(8, int(abs(a1 - a0) / 6))
        for i in range(seg + 1):
            t = math.radians(a0 + (a1 - a0) * i / seg)
            pts.append((cx + rx * math.cos(t), cy + ry * math.sin(t)))
        self.path(pts, width, color)

    def cloud(self, cx, cy, scale, puffs, fill=FLUFF, ol=FLUFF_OL, width=4):
        """Union-of-circles fluff: outline pass first, then fill pass, so
        the silhouette is one blob with no internal seams."""
        for dx, dy, r in puffs:
            self.circle(cx + dx * scale, cy + dy * scale, r * scale + width, ol)
        for dx, dy, r in puffs:
            self.circle(cx + dx * scale, cy + dy * scale, r * scale, fill)


PUFF = [(-46, 8, 30), (-18, -14, 38), (16, -18, 40), (48, 4, 30), (0, 14, 36)]
PUFF_SM = [(-24, 4, 17), (0, -9, 21), (25, 3, 16), (2, 9, 19)]


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def rotate(pts, cx, cy, deg):
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    return [(cx + (x - cx) * ca - (y - cy) * sa,
             cy + (x - cx) * sa + (y - cy) * ca) for x, y in pts]


def draw_room(c):
    for y in range(0, 806, 4):
        c.poly([(0, y), (1024, y), (1024, y + 4), (0, y + 4)],
               lerp(WALL_TOP, WALL_BOT, y / 806))
    c.poly([(0, 800), (1024, 800), (1024, 1024), (0, 1024)], FLOOR)
    for x in range(-200, 1200, 170):          # floor planks, slight perspective
        c.line((x, 800), (x - 90, 1024), 5, FLOOR_DK)
    c.line((0, 800), (1024, 800), 8, WOOD)    # skirting
    c.ellipse(512, 945, 430, 86, RUG_RING)    # rug
    c.ellipse(512, 945, 392, 70, RUG)
    c.ellipse(512, 945, 300, 50, RUG_RING)


def draw_portrait(c):
    """Tilted formal portrait: the same dog, bow tie, innocent era."""
    cx, cy = 205, 205
    frame = rotate([(95, 75), (315, 75), (315, 335), (95, 335)], cx, cy, -7)
    inner = rotate([(118, 98), (292, 98), (292, 312), (118, 312)], cx, cy, -7)
    c.shape(frame, WOOD, 7)
    c.shape(inner, SAGE, 4)
    head = rotate(c.ellipse_pts(cx, cy - 18, 62, 56), cx, cy, -7)
    c.shape(head, GOLD, 6)
    for sx in (-1, 1):                        # ears
        ear = rotate(c.ellipse_pts(cx + sx * 58, cy - 2, 20, 44, sx * 14), cx, cy, -7)
        c.shape(ear, EAR, 5)
    muzzle = rotate(c.ellipse_pts(cx, cy + 12, 32, 24), cx, cy, -7)
    c.shape(muzzle, CREAM, 5)
    nose = rotate(c.ellipse_pts(cx, cy + 2, 13, 9), cx, cy, -7)
    c.shape(nose, NOSE, 0)
    for sx in (-1, 1):                        # calm portrait eyes
        eye = rotate([(cx + sx * 26, cy - 30)], cx, cy, -7)[0]
        c.circle(eye[0], eye[1], 6, INK)
    shoulders = rotate([(cx - 66, cy + 107), (cx - 40, cy + 52),
                        (cx + 40, cy + 52), (cx + 66, cy + 107)], cx, cy, -7)
    c.shape(shoulders, GOLD_DK, 6)
    for sx in (-1, 1):                        # bow tie
        wing = rotate([(cx, cy + 66), (cx + sx * 34, cy + 50),
                       (cx + sx * 34, cy + 82)], cx, cy, -7)
        c.shape(wing, RED, 5)
    knot = rotate([(cx, cy + 66)], cx, cy, -7)[0]
    c.circle(knot[0], knot[1], 9, RED)
    c.outline(c.ellipse_pts(knot[0], knot[1], 9, 9), 4, INK)


def draw_sofa(c):
    c.ellipse(512, 880, 420, 52, (140, 92, 58))          # ground shadow
    c.rrect(118, 292, 788, 452, 64, TEAL_DK, 8)          # back
    c.rrect(150, 322, 340, 300, 44, TEAL, 6)             # back cushions
    c.rrect(534, 322, 340, 300, 44, TEAL, 6)
    c.rrect(168, 340, 304, 120, 36, TEAL_LT, 0)          # light on cushions
    c.rrect(552, 340, 304, 120, 36, TEAL_LT, 0)
    for x in (320, 704):                                 # buttons
        for y in (430, 540):
            c.circle(x, y, 9, TEAL_DK)
    c.rrect(140, 636, 744, 196, 40, TEAL_DK, 8)          # seat base
    c.rrect(72, 462, 158, 356, 58, TEAL, 8)              # arms
    c.rrect(794, 462, 158, 356, 58, TEAL, 8)
    c.rrect(92, 482, 118, 90, 40, TEAL_LT, 0)
    c.rrect(814, 482, 118, 90, 40, TEAL_LT, 0)
    for x in (180, 844):                                 # legs
        c.shape([(x - 16, 828), (x + 16, 828), (x + 10, 884), (x - 10, 884)], WOOD, 6)


def cushion_half(c, side):
    """One torn half of the exploded cushion; side=-1 left, +1 right.
    The torn edge is a big zigzag built into the silhouette."""
    cx = 512
    outer = cx + side * 316
    # irregular hand-torn edge: (offset from centre, y) down the tear
    tear = [(168, 492), (206, 534), (172, 576), (228, 622), (186, 668),
            (220, 712), (182, 764)]
    pts = [(outer, 552), (cx + side * 262, 502)]
    pts += [(cx + side * dx, y) for dx, y in tear]
    pts += [(cx + side * 244, 784), (outer, 770)]
    c.shape(pts, CORAL, 8)
    # narrow pale lining strip hugging the torn edge
    lining = [(cx + side * dx, y) for dx, y in tear]
    inner = [(x + side * 17, y) for x, y in reversed(lining)]
    c.poly(lining + inner, (244, 178, 148))
    c.outline(lining, 6, CORAL_DK, close=False)
    # stuffing puffs bulging out of the tear, toward the dog
    for dx, y, s in ((182, 548, 0.72), (198, 640, 0.8), (190, 726, 0.72)):
        c.cloud(cx + side * dx, y, s, PUFF_SM)
    # seam stitching + button on the intact outer part
    for i in range(7):
        y = 566 + i * 27
        c.line((outer - side * 24, y), (outer - side * 24, y + 14), 5, CORAL_DK)
    c.circle(cx + side * 262, 640, 11, CORAL_DK)
    c.circle(cx + side * 262, 640, 5, CORAL)


def draw_dog(c):
    # sitting body, passport pose
    c.ell_o(512, 652, 178, 208, GOLD, 8)
    c.ell_o(382, 742, 92, 118, GOLD, 8, rot=18)          # haunches
    c.ell_o(642, 742, 92, 118, GOLD, 8, rot=-18)
    c.ellipse(512, 668, 104, 158, CREAM)                 # chest
    c.arc(512, 668, 104, 158, 30, 150, 6, GOLD_DK)
    c.arc(512, 640, 46, 30, 25, 155, 6, GOLD_DK)         # chest fur curve
    # grounded front leg (viewer left)
    c.path([(448, 640), (438, 762)], 62, GOLD)
    c.outline([(418, 640), (408, 762)], 7, INK, close=False)
    c.outline([(478, 640), (468, 762)], 7, INK, close=False)
    c.ell_o(438, 796, 56, 34, GOLD, 7)                   # paw
    for dx in (-24, 0, 24):
        c.line((438 + dx, 776), (438 + dx, 800), 5, GOLD_DK)
    # hind paws splayed at the base
    c.ell_o(356, 824, 62, 32, GOLD, 7, rot=-12)
    c.ell_o(668, 824, 62, 32, GOLD, 7, rot=12)
    # ears first, then head (raised paw is drawn last, in front of the ear)
    c.ell_o(368, 438, 58, 106, EAR, 8, rot=18)
    c.ell_o(656, 438, 58, 106, EAR, 8, rot=-18)
    c.ellipse(380, 452, 30, 76, GOLD_DK, rot=18)
    c.ellipse(644, 452, 30, 76, GOLD_DK, rot=-18)
    c.ell_o(512, 408, 168, 150, GOLD, 8)                 # head
    c.ellipse(512, 330, 120, 62, (240, 184, 84))         # forehead light
    # muzzle
    c.ell_o(512, 478, 96, 66, CREAM, 7)
    c.ell_o(512, 446, 40, 28, NOSE, 0)
    c.ellipse(498, 436, 13, 8, (120, 96, 88))            # nose shine
    c.line((512, 472), (512, 492), 7, INK)
    c.arc(484, 490, 30, 20, 20, 145, 8, INK)             # mouth, left half
    c.arc(538, 486, 28, 20, 35, 160, 8, INK)             # right corner higher
    # half-lidded side glance, away from the raised paw: deadpan, not cute
    for sx in (-1, 1):
        ex = 512 + sx * 72
        c.ell_o(ex, 400, 31, 20, (255, 252, 246), 6)
        c.circle(ex - 13, 404, 11, INK)                  # iris glancing left
        c.circle(ex - 17, 399, 3, (255, 255, 255))
        lid = [(ex - 32, 396), (ex - 14, 382), (ex + 16, 382), (ex + 32, 394),
               (ex + 18, 400), (ex - 18, 400)]
        c.poly(lid, GOLD)                                # heavy upper lid
        c.path([(ex - 32, 396), (ex - 12, 386), (ex + 18, 386), (ex + 32, 394)],
               8, INK)
        c.path([(ex - 34, 362), (ex - 6, 352), (ex + 30, 360)], 9, EAR)
    # collar + tag (no text)
    c.arc(512, 512, 118, 62, 25, 155, 26, RED)
    c.circle(512, 578, 17, (232, 190, 80))
    c.outline(c.ellipse_pts(512, 578, 17, 17), 5, INK)
    # raised paw, palm out: "never touched it" — in front of ear and sofa
    c.path([(612, 618), (700, 530), (736, 446)], 62, INK)
    c.path([(612, 618), (700, 530), (736, 446)], 48, GOLD)
    c.ell_o(748, 398, 60, 68, GOLD, 8)                   # paw facing viewer
    c.ellipse(748, 424, 31, 25, PAD)                     # main pad
    for dx, dy in ((-40, -36), (-14, -52), (15, -52), (41, -34)):
        c.ellipse(748 + dx, 398 + dy, 13, 18, PAD)       # toe beans
    # the evidence: fluff wig, cheek tuft, one puff on the nose
    c.cloud(478, 272, 1.05, PUFF)
    c.cloud(632, 506, 0.66, PUFF_SM)
    c.cloud(556, 452, 0.4, PUFF_SM)


def draw_fluff(c):
    # crater ring around the dog's base, over both cushion halves
    for cx, cy, s in ((322, 792, 1.0), (452, 816, 1.1), (580, 816, 1.1),
                      (708, 792, 1.0), (386, 756, 0.78), (642, 756, 0.78)):
        c.cloud(cx, cy, s, PUFF)
    # one connected spill: crater -> sofa front -> floor pile
    for cx, cy, s in ((512, 848, 1.05), (496, 902, 1.2), (530, 946, 1.45),
                      (402, 958, 1.25), (648, 958, 1.25), (300, 940, 0.95),
                      (736, 940, 0.95)):
        c.cloud(cx, cy, s, PUFF)
    for cx, cy in ((238, 884), (792, 884), (512, 986)):
        c.cloud(cx, cy, 0.8, PUFF_SM)
    # a few airborne puffs, still settling
    for cx, cy, s in ((268, 392, 0.62), (856, 300, 0.66), (822, 520, 0.55),
                      (196, 560, 0.55), (612, 196, 0.6)):
        c.cloud(cx, cy, s, PUFF_SM)
    # shading flecks inside the big piles
    for cx, cy in ((452, 820), (580, 820), (512, 916), (402, 972), (648, 972)):
        c.arc(cx, cy, 34, 16, 15, 165, 5, FLUFF_SH)


def render():
    c = Canvas()
    draw_room(c)
    draw_portrait(c)
    draw_sofa(c)
    cushion_half(c, -1)
    cushion_half(c, 1)
    draw_dog(c)
    draw_fluff(c)
    # box downsample 2x -> 1024x1024
    out = bytearray(1024 * 1024 * 3)
    src = c.px
    for y in range(1024):
        r0 = (2 * y) * W * 3
        r1 = (2 * y + 1) * W * 3
        o = y * 1024 * 3
        for x in range(1024):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
            out[j + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4]) >> 2
            out[j + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5]) >> 2
    return bytes(out)


def png_bytes(rgb):
    raw = b"".join(b"\x00" + rgb[y * 3072:(y + 1) * 3072] for y in range(1024))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    out_dir = os.environ.get("OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as f:
        f.write(png_bytes(render()))
    os.chmod(path, 0o644)


if __name__ == "__main__":
    main()
