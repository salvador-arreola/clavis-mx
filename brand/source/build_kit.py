import math, re, sys
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

FONT = sys.argv[1]
NAVY, DEEP = "#1e3a5f", "#14294a"

def pt(cx, cy, r, a):
    a = math.radians(a); return (cx + r*math.cos(a), cy - r*math.sin(a))
f = lambda p: f"{p[0]:.2f} {p[1]:.2f}"

def symbol_d(cx=128, cy=128, R=104, hx=106, hr=32, w=14, s=1.0, ox=0, oy=0):
    """Disc with a keyhole lying on its side: round hole left of centre, straight slot to the right rim."""
    T = lambda p: (ox + p[0]*s, oy + p[1]*s)
    a = math.degrees(math.asin(w/R)); p1, p2 = pt(cx, cy, R, a), pt(cx, cy, R, -a)
    ah = math.degrees(math.asin(w/hr)); h1, h2 = pt(hx, cy, hr, ah), pt(hx, cy, hr, -ah)
    return (f"M{f(T(p1))} A{R*s:.2f} {R*s:.2f} 0 1 0 {f(T(p2))} L{f(T(h2))} "
            f"A{hr*s:.2f} {hr*s:.2f} 0 1 1 {f(T(h1))} Z")

font = TTFont(FONT); gs = font.getGlyphSet(); cmap = font.getBestCmap(); upm = font["head"].unitsPerEm
CAP = font["OS/2"].sCapHeight or 698
def word_d(text, size, x0, baseline, tracking=-0.02):
    pen = SVGPathPen(gs); x = 0; k = size/upm
    for ch in text:
        g = cmap[ord(ch)]
        gs[g].draw(TransformPen(pen, (k, 0, 0, -k, x0 + x*k, baseline)))
        x += gs[g].width + tracking*upm
    return pen.getCommands(), (x - tracking*upm)*k

def svg(w, h, paths, title):
    tidy = lambda d: re.sub(r"-?\d+\.\d+", lambda m: f"{float(m.group()):.2f}".rstrip("0").rstrip("."), d)
    body = "".join(f'<path fill="{c}" d="{tidy(d)}"/>' for d, c in paths)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.0f} {h:.0f}" role="img">'
            f'<title>{title}</title>{body}</svg>\n')

def write(name, w, h, paths, title="Clavis"):
    open(name, "w").write(svg(w, h, paths, title))

SYM = symbol_d()
SMALL = symbol_d(hx=104, hr=38, w=20)       # opened up for 16-32 px
REVERSED = symbol_d(hx=106, hr=33.5, w=15)  # thinner ink for light-on-dark
for col, tag in (("#000", "black"), (NAVY, "navy")):
    write(f"clavis-symbol-{tag}.svg", 256, 256, [(SYM, col)])
    write(f"clavis-symbol-small-{tag}.svg", 256, 256, [(SMALL, col)])
write("clavis-symbol-white.svg", 256, 256, [(REVERSED, "#fff")])

# Horizontal lockup: disc diameter D=208; cap height = 0.56 D; gap = 0.25 D; caps centred on the disc.
D = 208; size = 0.56*D/(CAP/upm); gap = 0.25*D
wd, ww = word_d("Clavis", size, 0, 0)
def horizontal(sym_col, txt_col, sym=SYM):
    x_text = 24 + D + gap; base = 128 + 0.56*D/2
    wd, ww = word_d("Clavis", size, x_text, base)
    return x_text + ww + 24, [(sym, sym_col), (wd, txt_col)]
for (sc, tc, tag, sym) in (("#000", "#000", "black", SYM), (NAVY, NAVY, "navy", SYM), ("#fff", "#fff", "white", REVERSED)):
    W, paths = horizontal(sc, tc, sym); write(f"clavis-horizontal-{tag}.svg", W, 256, paths)

# Stacked lockup: disc on top, word centred below, gap = 0.2 D.
def stacked(sc, tc, sym=SYM):
    W = max(ww, D) + 48; sx = (W - 256)/2
    sd = symbol_d(**({} if sym is SYM else {"hr": 33.5, "w": 15}), ox=sx, oy=0)
    base = 24 + D + 0.2*D + 0.56*D
    wd2, _ = word_d("Clavis", size, (W - ww)/2, base)
    return W, base + 24 + 8, [(sd, sc), (wd2, tc)]
for (sc, tc, tag, sym) in (("#000", "#000", "black", SYM), (NAVY, NAVY, "navy", SYM), ("#fff", "#fff", "white", REVERSED)):
    W, H, paths = stacked(sc, tc, sym); write(f"clavis-stacked-{tag}.svg", W, H, paths)

# Wordmark only
bp = BoundsPen(gs); x = 0; k = size/upm
for ch in "Clavis":
    g = cmap[ord(ch)]; gs[g].draw(TransformPen(bp, (k, 0, 0, k, x*k, 0))); x += gs[g].width - 0.02*upm
x0, y0, x1, y1 = bp.bounds  # y up, baseline at 0
wd3, _ = word_d("Clavis", size, 24 - x0, 24 + y1)
for col, tag in (("#000", "black"), (NAVY, "navy"), ("#fff", "white")):
    write(f"clavis-wordmark-{tag}.svg", x1 - x0 + 48, y1 - y0 + 48, [(wd3, col)])
print("ascender over cap height:", round(y1 - 0.56*D, 1))
print("ok", round(size, 1), round(ww, 1))
