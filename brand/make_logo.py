#!/usr/bin/env python3
"""The management group's picture: the Shokogi badge, in police blue.

    python3 brand/make_logo.py --fonts DIR

The school's badge (app/logo.png) is a 256-pixel raster. This redraws the
same badge as vector -- the same seven-sided frame, the same band across its
widest point, the wave over EST 2009 -- turns it white on a deep blue, and
puts MANAGEMENT (or הנהלה) where the public badge names the beach. It is made
to be a WhatsApp group's photo: square, and laid out to survive the circle
WhatsApp crops it to.

The geometry is measured off app/logo.png row by row, not a regular heptagon:
the badge's bottom edge is wider than a regular one's, and redrawing it
"correctly" would make a different badge.

Lettering is converted to outlines, so the files draw the same everywhere
with no font installed. That needs, in the folder passed as --fonts (all from
Google Fonts, under the OFL):
    Montserrat-800.ttf   the badge's own lettering, ExtraBold
    Heebo-800.ttf        for the Hebrew version

Writes, beside this script:
    shokogi-management.svg / .png      MANAGEMENT
    shokogi-management-he.svg / .png   הנהלה
The PNGs are 1024 x 1024 and need node with Playwright to render; without it
only the SVGs are written.
"""
import argparse
import math
import os
import subprocess

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

HERE = os.path.dirname(os.path.abspath(__file__))

# Police blue: deep at the edge, a shade lighter behind the badge so it does
# not sit on a flat slab. White for everything drawn on it.
BLUE_EDGE = "#0A2253"
BLUE_MID = "#163E8C"
WHITE = "#FFFFFF"

# The badge's outer outline, in the 256 x 250 space of app/logo.png,
# clockwise from the apex. Symmetric about x = 128.
OUTER = [(128, 9), (221.5, 55), (245.5, 153), (191, 240),
         (65, 240), (10.5, 153), (34.5, 55)]
FRAME = 12.5         # measured: 12 to 13.6 across the seven sides
BAND = (105, 153)    # the band's top, and its bottom on the widest point


def fmt(v):
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def poly(points):
    return "M" + "L".join(f"{fmt(x)} {fmt(y)}" for x, y in points) + "Z"


def inset(points, d):
    """The same convex outline moved inward by d on every side. Each side is
    shifted along its inward normal and neighbours are re-intersected, so a
    frame drawn between the two is one even thickness with sharp corners."""
    n = len(points)
    cx = sum(p[0] for p in points) / n
    cy = sum(p[1] for p in points) / n
    lines = []
    for i in range(n):
        (x1, y1), (x2, y2) = points[i], points[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        ln = math.hypot(dx, dy)
        nx, ny = -dy / ln, dx / ln
        if (cx - (x1 + x2) / 2) * nx + (cy - (y1 + y2) / 2) * ny < 0:
            nx, ny = -nx, -ny
        lines.append(((x1 + nx * d, y1 + ny * d), (dx, dy)))
    out = []
    for i in range(n):
        (p, r), (q, s) = lines[i - 1], lines[i]
        den = r[0] * s[1] - r[1] * s[0]
        t = ((q[0] - p[0]) * s[1] - (q[1] - p[1]) * s[0]) / den
        out.append((p[0] + t * r[0], p[1] + t * r[1]))
    return out


def strip(points, top, bottom):
    """The part of a convex outline between two horizontal lines."""
    def clip(pts, keep, y):
        res = []
        for i in range(len(pts)):
            a, b = pts[i - 1], pts[i]
            if keep(b) != keep(a):
                t = (y - a[1]) / (b[1] - a[1])
                res.append((a[0] + t * (b[0] - a[0]), y))
            if keep(b):
                res.append(b)
        return res

    pts = clip(points, lambda p: p[1] >= top, top)
    return clip(pts, lambda p: p[1] <= bottom, bottom)


def half_width(points, y):
    """Half the outline's width at height y (it is symmetric about 128)."""
    xs = []
    for i in range(len(points)):
        (x1, y1), (x2, y2) = points[i - 1], points[i]
        if min(y1, y2) <= y <= max(y1, y2) and y1 != y2:
            xs.append(x1 + (y - y1) / (y2 - y1) * (x2 - x1))
    return (max(xs) - min(xs)) / 2


class Lettering:
    def __init__(self, path, ref):
        self.font = TTFont(path)
        self.glyphs = self.font.getGlyphSet()
        self.cmap = self.font.getBestCmap()
        self.upm = self.font["head"].unitsPerEm
        # sizes are given as the height of `ref` -- H for capitals, ה for
        # Hebrew -- so a letter with an ascender (ל) cannot shrink the line
        bp = BoundsPen(self.glyphs)
        self.glyphs[self.cmap[ord(ref)]].draw(bp)
        self.ref = bp.bounds[1], bp.bounds[3]

    def path(self, text, height, track, cx, cy, max_width=None, rtl=False):
        """Outlines for one line: `height` tall (as `ref` is), `track` em of
        extra space between letters, centred at (cx, cy) on its ink -- not on
        advance widths, which carry each letter's side bearings. Shrinks to
        `max_width` when given and the line would be wider."""
        chars = text[::-1] if rtl else text
        size = height / (self.ref[1] - self.ref[0]) * self.upm
        for _ in range(2):
            k = size / self.upm
            placed, x = [], 0.0
            for ch in chars:
                name = self.cmap[ord(ch)]
                placed.append((name, x))
                x += self.font["hmtx"][name][0] * k + track * size
            bp = BoundsPen(self.glyphs)
            for name, gx in placed:
                self.glyphs[name].draw(TransformPen(bp, (k, 0, 0, -k, gx, 0)))
            x0, _, x1, _ = bp.bounds
            if not max_width or x1 - x0 <= max_width:
                break
            size *= max_width / (x1 - x0)
        dx = cx - (x0 + x1) / 2
        dy = cy + (self.ref[0] + self.ref[1]) / 2 * k
        pen = SVGPathPen(self.glyphs, ntos=fmt)
        for name, gx in placed:
            self.glyphs[name].draw(TransformPen(pen, (k, 0, 0, -k, gx + dx, dy)))
        return pen.getCommands()


def wave(cx, top, w, colour, ground):
    """The small mark above EST 2009: a peak whose lower half is water, the
    wave breaking to the right. The barrel is an open spiral, never a closed
    ring: a ring inside a triangle reads as an eye in a pyramid."""
    h = w * 0.88
    l, r, b = cx - w / 2, cx + w / 2, top + h

    def lx(y):
        return cx - (y - top) / h * w / 2

    def rx(y):
        return cx + (y - top) / h * w / 2

    tri = [(cx, top), (r, b), (l, b)]
    # starts on the surface and winds inward, clockwise: over to the right,
    # down, back under, up
    ccx, ccy, r0 = cx + w * 0.11, top + h * 0.67, h * 0.17
    turns = []
    for i in range(41):
        f = i / 40
        a = -math.pi / 2 + f * 1.65 * math.pi
        rr = r0 * (1 - 0.62 * f)
        turns.append((ccx + rr * math.cos(a), ccy + rr * math.sin(a)))
    crest = turns[0]
    ys = top + h * 0.70
    water = (
        f"M{fmt(lx(b))} {fmt(b)}L{fmt(lx(ys))} {fmt(ys)}"
        f"C{fmt(cx - w * 0.14)} {fmt(ys - h * 0.12)} "
        f"{fmt(crest[0] - w * 0.14)} {fmt(crest[1])} {fmt(crest[0])} {fmt(crest[1])}"
        f"C{fmt(crest[0] + w * 0.07)} {fmt(crest[1])} "
        f"{fmt(rx(crest[1] + h * 0.05) - w * 0.03)} {fmt(crest[1] + h * 0.03)} "
        f"{fmt(rx(crest[1] + h * 0.06))} {fmt(crest[1] + h * 0.06)}"
        f"L{fmt(rx(b))} {fmt(b)}Z"
    )
    curl = "M" + "L".join(f"{fmt(x)} {fmt(y)}" for x, y in turns)
    return (
        f'<path d="{poly(tri)}" fill="none" stroke="{colour}" '
        f'stroke-width="{fmt(w * 0.085)}" stroke-linejoin="round"/>'
        f'<path d="{water}" fill="{colour}"/>'
        f'<path d="{curl}" fill="none" stroke="{ground}" '
        f'stroke-width="{fmt(w * 0.07)}" stroke-linecap="round" '
        f'stroke-linejoin="round"/>'
    )


def badge(latin, bottom):
    """The badge in white on blue, in the 256 x 250 space. The inside is left
    empty so the blue shows through; the band is white and carries SHOKOGI in
    the blue. `bottom` draws the line under the band."""
    inner = inset(OUTER, FRAME)
    parts = [
        # the frame: the outline less its inset, one even-odd shape
        f'<path d="{poly(OUTER)}{poly(inner[::-1])}" fill="{WHITE}" '
        f'fill-rule="evenodd"/>',
        # a hairline inside it, the second rule of a seal
        f'<path d="{poly(inset(OUTER, FRAME + 4.2))}" fill="none" '
        f'stroke="{WHITE}" stroke-width="1.3" stroke-opacity=".55"/>',
        f'<path d="{poly(strip(OUTER, *BAND))}" fill="{WHITE}"/>',
        wave(128, 33, 19, WHITE, "url(#ground)"),
        f'<path d="{latin.path("EST 2009", 7.2, 0.12, 128, 71.5)}" fill="{WHITE}"/>',
        f'<path d="{latin.path("SHOKOGI", 17.5, 0.30, 128, sum(BAND) / 2)}" '
        f'fill="{BLUE_EDGE}"/>',
        bottom,
    ]
    return "".join(parts)


def avatar(latin, bottom, title, size=1024):
    """Square, for a group photo. WhatsApp shows it as a circle, so the badge
    is scaled to sit inside the circle the square is cropped to, with room to
    spare: nothing that matters may live in the corners."""
    # centred on its own height, then lifted a touch: the badge is wider at
    # the bottom than at the apex, and true centre reads as sitting low
    ys = [y for _, y in OUTER]
    cy = (min(ys) + max(ys)) / 2 + 3
    rad = max(math.hypot(x - 128, y - cy) for x, y in OUTER)
    k = size * 0.43 / rad          # its farthest corner at 86% of the circle
    tx, ty = size / 2 - 128 * k, size / 2 - cy * k
    # the wave's spiral is drawn in the ground colour; on a gradient that is a
    # gradient too, in the badge's own coordinates, so it matches what is
    # behind it wherever it falls
    g_cx, g_cy, g_r = (size / 2 - tx) / k, (size / 2 - ty) / k, size * 0.72 / k
    defs = (
        "<defs>"
        f'<radialGradient id="bg" cx="50%" cy="46%" r="72%">'
        f'<stop offset="0" stop-color="{BLUE_MID}"/>'
        f'<stop offset="1" stop-color="{BLUE_EDGE}"/></radialGradient>'
        f'<radialGradient id="ground" gradientUnits="userSpaceOnUse" '
        f'cx="{fmt(g_cx)}" cy="{fmt(g_cy - 0.04 * size / k)}" r="{fmt(g_r)}">'
        f'<stop offset="0" stop-color="{BLUE_MID}"/>'
        f'<stop offset="1" stop-color="{BLUE_EDGE}"/></radialGradient>'
        "</defs>"
    )
    body = (
        f'<rect width="{size}" height="{size}" fill="url(#bg)"/>'
        f'<g transform="translate({fmt(tx)} {fmt(ty)}) scale({fmt(k)})">'
        f"{badge(latin, bottom)}</g>"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
        f'width="{size}" height="{size}" role="img" aria-label="{title}">'
        f"<title>{title}</title>{defs}{body}</svg>\n"
    )


def render_png(svg_path, png_path, size):
    """Rasterise with Chromium, which draws SVG the way a phone will."""
    js = """
const {chromium} = require('playwright');
(async () => {
  const [svg, png, size] = process.argv.slice(1);
  const b = await chromium.launch();
  const p = await b.newPage({viewport: {width: +size, height: +size}});
  await p.goto('file://' + svg);
  await p.screenshot({path: png, clip: {x: 0, y: 0, width: +size, height: +size}});
  await b.close();
})().catch(e => { console.error(e.message); process.exit(1); });
"""
    try:
        r = subprocess.run(["node", "-e", js, svg_path, png_path, str(size)],
                           capture_output=True, text=True)
    except FileNotFoundError:
        return False
    return r.returncode == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fonts", required=True,
                    help="folder holding Montserrat-800.ttf and Heebo-800.ttf")
    a = ap.parse_args()
    latin = Lettering(os.path.join(a.fonts, "Montserrat-800.ttf"), "H")
    hebrew = Lettering(os.path.join(a.fonts, "Heebo-800.ttf"), "ה")
    # the white space under the band, inside the frame, less a margin
    room = 2 * (half_width(OUTER, 196) - FRAME - 13)
    versions = {
        "shokogi-management": (
            latin.path("MANAGEMENT", 12, 0.16, 128, 186, max_width=room),
            "Shokogi Management"),
        "shokogi-management-he": (
            hebrew.path("הנהלה", 17, 0.04, 128, 187, max_width=room, rtl=True),
            "שוקוגי הנהלה"),
    }
    for name, (d, title) in versions.items():
        p = os.path.join(HERE, name + ".svg")
        with open(p, "w", encoding="utf-8") as f:
            f.write(avatar(latin, f'<path d="{d}" fill="{WHITE}"/>', title))
        made = [p]
        png = os.path.join(HERE, name + ".png")
        if render_png(p, png, 1024):
            made.append(png)
        for m in made:
            print(f"wrote {os.path.relpath(m)} ({os.path.getsize(m):,} bytes)")


if __name__ == "__main__":
    main()
