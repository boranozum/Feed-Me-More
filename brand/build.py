"""Feed Me More logo kit üreticisi.

Tüm geometri burada tanımlı; SVG'leri yazar:
  brand/logo/          master'lar ve lockup'lar
  brand/logo/expressions/  çip ifadeleri (hungry, chomp, sad, sleep, dead)
  brand/stickers/      Telegram sticker kaynakları (beyaz kontur)
  brand/alerts/        admin uyarı görselleri
  brand/social/        GitHub social preview
  src/feedmemore/assets/  paketin kullandığı dosyalar (favicon, header logosu, uyarı PNG'leri)

Çalıştırma: python3 brand/build.py
PNG/ICO çıktıları için: brand/render.sh (önce bu scripti çalıştırır, sonra logo-design
skill'inin render/export scriptleriyle PNG, ICO, sticker, uyarı ve sunum çıktılarını üretir).
"""

import math
from pathlib import Path

OUT = Path(__file__).parent / "logo"
INK = "#14110F"
VERMILION = "#FF4A1C"
PAPER = "#F7F3EE"


# ---------------------------------------------------------------- geometri


class T:
    """Uniform affine dönüşüm: önce rotate (deg, merkez), sonra scale, sonra translate."""

    def __init__(self, tx=0.0, ty=0.0, s=1.0, rot=0.0, cx=0.0, cy=0.0):
        self.tx, self.ty, self.s = tx, ty, s
        self.rot, self.cx, self.cy = math.radians(rot), cx, cy

    def __call__(self, x, y):
        if self.rot:
            c, sn = math.cos(self.rot), math.sin(self.rot)
            dx, dy = x - self.cx, y - self.cy
            x, y = self.cx + dx * c - dy * sn, self.cy + dx * sn + dy * c
        return x * self.s + self.tx, y * self.s + self.ty

    def then(self, outer):
        inner = self

        class _C(T):
            def __init__(self):
                self.s = inner.s * outer.s

            def __call__(self, x, y):
                return outer(*inner(x, y))

        return _C()


ID = T()


def f(v):
    return f"{v:.2f}".rstrip("0").rstrip(".")


def P(t, x, y):
    a, b = t(x, y)
    return f"{f(a)} {f(b)}"


def poly(pts, t=ID):
    return "M" + "L".join(P(t, x, y) for x, y in pts) + "Z"


def rrect(x, y, w, h, r, t=ID, corners=(1, 1, 1, 1), ccw=False):
    """Yuvarlatılmış dikdörtgen; corners = (sol-üst, sağ-üst, sağ-alt, sol-alt)."""
    tl, tr, br, bl = (r * c for c in corners)
    segs = [
        ("M", (x + tl, y)),
        ("L", (x + w - tr, y)),
        ("A", tr, (x + w, y + tr)),
        ("L", (x + w, y + h - br)),
        ("A", br, (x + w - br, y + h)),
        ("L", (x + bl, y + h)),
        ("A", bl, (x, y + h - bl)),
        ("L", (x, y + tl)),
        ("A", tl, (x + tl, y)),
    ]
    if ccw:
        pts = [
            (x + tl, y),
            (x, y + tl),
            (x, y + h - bl),
            (x + bl, y + h),
            (x + w - br, y + h),
            (x + w, y + h - br),
            (x + w, y + tr),
            (x + w - tr, y),
        ]
        rads = [tl, None, bl, None, br, None, tr, None]
        d = "M" + P(t, *pts[0])
        for i in range(1, 8):
            prev_r = rads[i - 1]
            d += (f"A{f(prev_r * t.s)} {f(prev_r * t.s)} 0 0 0 " if prev_r else "L") + P(t, *pts[i])
        return d + "L" + P(t, *pts[0]) + "Z"
    d = ""
    for seg in segs:
        if seg[0] == "A":
            if seg[1]:
                d += f"A{f(seg[1] * t.s)} {f(seg[1] * t.s)} 0 0 1 " + P(t, *seg[2])
            else:
                d += "L" + P(t, *seg[2])
        else:
            d += seg[0] + P(t, *seg[1])
    return d + "Z"


def circle(cx, cy, r, t=ID, ccw=False):
    sw = 0 if ccw else 1
    rr = f(r * t.s)
    return (
        f"M{P(t, cx - r, cy)}A{rr} {rr} 0 0 {sw} {P(t, cx + r, cy)}"
        f"A{rr} {rr} 0 0 {sw} {P(t, cx - r, cy)}Z"
    )


# ---------------------------------------------------------------- rakamlar / harfler
# Tek bir çizgi kalınlığı: s = 0.2 × yükseklik. Rakamlar ve harfler aynı aileden.


def g_zero(x, y, h, t=ID):
    w, s = h * 0.62, h * 0.2
    return rrect(x, y, w, h, w / 2, t) + rrect(
        x + s, y + s, w - 2 * s, h - 2 * s, w / 2 - s, t, ccw=True
    )


def g_one(x, y, h, t=ID):
    s = h * 0.2
    sx = x + h * 0.22
    return poly(
        [
            (sx, y),
            (sx + s, y),
            (sx + s, y + h),
            (sx, y + h),
            (sx, y + h * 0.32),
            (x, y + h * 0.42),
            (x, y + h * 0.2),
        ],
        t,
    )


def l_F(x, y, h):
    s, w = h * 0.2, h * 0.62
    return poly(
        [
            (x, y),
            (x + w, y),
            (x + w, y + s),
            (x + s, y + s),
            (x + s, y + h * 0.42),
            (x + w * 0.84, y + h * 0.42),
            (x + w * 0.84, y + h * 0.42 + s),
            (x + s, y + h * 0.42 + s),
            (x + s, y + h),
            (x, y + h),
        ]
    ), w


def l_E(x, y, h):
    s, w = h * 0.2, h * 0.62
    m = y + h * 0.42
    return poly(
        [
            (x, y),
            (x + w, y),
            (x + w, y + s),
            (x + s, y + s),
            (x + s, m),
            (x + w * 0.84, m),
            (x + w * 0.84, m + s),
            (x + s, m + s),
            (x + s, y + h - s),
            (x + w, y + h - s),
            (x + w, y + h),
            (x, y + h),
        ]
    ), w


def l_D(x, y, h):
    s, w, r = h * 0.2, h * 0.7, h * 0.32
    return (
        rrect(x, y, w, h, r, corners=(0, 1, 1, 0))
        + rrect(x + s, y + s, w - 2 * s, h - 2 * s, r - s, corners=(0, 1, 1, 0), ccw=True)
    ), w


def l_O(x, y, h):
    s, w = h * 0.2, h * 0.72
    r = h * 0.32
    return rrect(x, y, w, h, r) + rrect(x + s, y + s, w - 2 * s, h - 2 * s, r - s, ccw=True), w


def l_M(x, y, h):
    s, w = h * 0.2, h * 0.86
    mid = x + w / 2
    v = y + h * 0.5
    return poly(
        [
            (x, y),
            (x + s * 1.05, y),
            (mid, v),
            (x + w - s * 1.05, y),
            (x + w, y),
            (x + w, y + h),
            (x + w - s, y + h),
            (x + w - s, y + h * 0.36),
            (mid, v + s * 1.15),
            (x + s, y + h * 0.36),
            (x + s, y + h),
            (x, y + h),
        ]
    ), w


def l_R(x, y, h):
    s, w, r = h * 0.2, h * 0.68, h * 0.3
    hb = h * 0.6
    bowl = rrect(x, y, w, hb, r, corners=(0, 1, 1, 0)) + rrect(
        x + s, y + s, w - 2 * s, hb - 2 * s, r - s, corners=(0, 1, 1, 0), ccw=True
    )
    stem = poly([(x, y), (x + s, y), (x + s, y + h), (x, y + h)])
    a = s * 1.15
    yt = y + hb - s
    lx = x + w - a - (y + h - yt) / math.tan(math.radians(75))  # 75° bacak
    leg = poly([(lx, yt), (lx + a, yt), (x + w, y + h), (x + w - a, y + h)])
    return bowl + stem + leg, w


LETTERS = {"F": l_F, "E": l_E, "D": l_D, "O": l_O, "M": l_M, "R": l_R}


def wordmark(text, x, y, h, track=0.16, space=0.4):
    """Harf başına path listesi döner: [(kelime_index, d)], ve toplam genişlik."""
    out, cx, wi = [], x, 0
    for ch in text:
        if ch == " ":
            cx += h * space
            wi += 1
            continue
        d, w = LETTERS[ch](cx, y, h)
        out.append((wi, d))
        cx += w + h * track
    return out, cx - h * track - x


# ---------------------------------------------------------------- çip

HINGE = (224, 128)


EYES = ("angry", "sad", "closed", "x")


def eye_shape(kind, up_t):
    """Göz, üst çenenin koordinatlarında. Delik olarak (evenodd) çizilir."""
    if kind == "angry":
        # üst kenar sonuçta yatay (22° çene açısını dengeler); alt kenar çene çizgisinden ≥ 24
        # birim yukarıda, yoksa ağızla birleşip "Z" gibi okunuyor
        return poly(
            [(142, 99), (184, 99 - 42 * math.tan(math.radians(22))), (184, 104), (142, 104)], up_t
        )
    if kind == "sad":
        return poly([(142, 86), (184, 98), (184, 104), (142, 104)], up_t)
    if kind == "closed":
        return poly([(140, 97), (186, 97), (186, 104), (140, 104)], up_t)
    if kind == "x":
        cx, cy, r, w = 163, 92, 15, 4.5
        bars = []
        for a in (45, -45):
            bt = T(rot=a, cx=cx, cy=cy).then(up_t)
            bars.append(
                poly([(cx - r, cy - w), (cx + r, cy - w), (cx + r, cy + w), (cx - r, cy + w)], bt)
            )
        return "".join(bars)
    raise ValueError(kind)


def chip(t, small=False, jaw=22, eye="angry", clench=False):
    """Çenesi açık çip. `t` dış dönüşüm, `jaw` üst çenenin açılma açısı (derece).

    Ayrı path'ler döner (hepsi aynı renk); evenodd gereken parça ("evenodd", d) tuple'ıdır.
    """
    up_t = T(rot=jaw, cx=HINGE[0], cy=HINGE[1]).then(t)
    tw = 22 if small else 18  # diş genişliği
    th = tw / 2 * math.tan(math.radians(60))  # 60° dişler
    teeth_x = (102, 130) if small else (104, 130)
    parts = []
    # alt çene + dişler
    lower = rrect(96, 128, 128, 64, 16, t, corners=(0, 0, 1, 1))
    if clench:
        # kapalı ağızda sıkılmış dişler: alt çenede zikzak bir delik
        xs = [104, 120, 136, 152, 168, 184]
        up = [(x, 134 if i % 2 == 0 else 146) for i, x in enumerate(xs)]
        lo = [(x, y + 9) for x, y in reversed(up)]
        lower = ("evenodd", lower + poly(up + lo, t))
    parts.append(lower)
    if jaw > 0:
        for x0 in teeth_x:
            parts.append(poly([(x0, 128.5), (x0 + tw / 2, 128.5 - th), (x0 + tw, 128.5)], t))
    parts.append(circle(218, 128, 16, t))  # menteşe
    if jaw > 0:
        # gırtlak: ağzın arka ucunu doldurur, böylece ağız kısa bir kama olur ve gözle "Z"
        # oluşturmaz
        a = math.radians(jaw)
        back = 52
        # alt kenar alt çeneye 2 birim taşar: bitişik kenarlarda antialias çizgisi oluşmasın
        parts.append(
            poly(
                [
                    (HINGE[0] - back, 128),
                    (HINGE[0] - back + 4, 130),
                    (HINGE[0], 130),
                    HINGE,
                    (HINGE[0] - back * math.cos(a), 128 - back * math.sin(a)),
                ],
                t,
            )
        )
    pins_lo = [rrect(c - 8, 191, 16, 23, 3, t) for c in (128, 160, 192)]
    pins_lo += [rrect(223, y0, 21, 16, 3, t) for y0 in (140, 164)]
    parts += pins_lo
    # üst çene (döndürülmüş) + göz deliği
    parts.append(
        ("evenodd", rrect(96, 64, 128, 64.5, 16, up_t, corners=(1, 1, 0, 0)) + eye_shape(eye, up_t))
    )
    if jaw > 0:
        for x0 in teeth_x:
            x1 = x0 + 6
            parts.append(poly([(x1, 127.5), (x1 + tw / 2, 127.5 + th), (x1 + tw, 127.5)], up_t))
    parts += [rrect(c - 8, 42, 16, 23, 3, up_t) for c in (128, 160, 192)]
    parts += [rrect(223, y0, 21, 16, 3, up_t) for y0 in (84, 106)]
    return parts


def bez(tt, p0, p1, p2):
    return tuple(
        (1 - tt) ** 2 * a + 2 * (1 - tt) * tt * b + tt * tt * c
        for a, b, c in zip(p0, p1, p2, strict=True)
    )


def bez_tan(tt, p0, p1, p2):
    return tuple(
        2 * (1 - tt) * (b - a) + 2 * tt * (c - b) for a, b, c in zip(p0, p1, p2, strict=True)
    )


STREAM = [
    (0.0, "sq", 6),
    (0.1, "sq", 8),
    (0.21, "1", 15),
    (0.37, "0", 18),
    (0.54, "1", 21),
    (0.71, "1", 24),
    (0.89, "0", 27),
]


def stream(p0, p1, p2, t=ID):
    parts = []
    for tt, kind, h in STREAM:
        x, y = bez(tt, p0, p1, p2)
        dx, dy = bez_tan(tt, p0, p1, p2)
        # rakamlar yola göre yarı yarıya döner: akış hissi, ama okunur kalır
        ang = math.degrees(math.atan2(dy, dx)) * 0.5
        gt = T(rot=ang, cx=x, cy=y).then(t)
        if kind == "0":
            w = h * 0.62
            parts.append(g_zero(x - w / 2, y - h / 2, h, gt))
        elif kind == "1":
            w = h * 0.5
            parts.append(g_one(x - w / 2, y - h / 2, h, gt))
        else:
            parts.append(rrect(x - h / 2, y - h / 2, h, h, 0, gt))
    return parts


def full_mark(t=ID):
    """Çip + bit akışı, 256×256 tasarım alanında."""
    ct = T(tx=26, ty=48, s=0.84).then(t)
    mx, my = 26 + 100 * 0.84, 48 + 104 * 0.84
    return chip(ct) + stream((12, 22), (30, 118), (mx, my), t)


def g_z(x, y, h, t=ID):
    s, w = h * 0.2, h * 0.7
    return poly(
        [
            (x, y),
            (x + w, y),
            (x + w, y + s),
            (x + s * 1.4, y + h - s),
            (x + w, y + h - s),
            (x + w, y + h),
            (x, y + h),
            (x, y + h - s),
            (x + w - s * 1.4, y + s),
            (x, y + s),
        ],
        t,
    )


def expression(name, t=ID):
    """Çipin ruh halleri. Hepsi 256×256 tasarım alanında, fit() ile yerleştirilir."""
    ct = T(tx=26, ty=48, s=0.84).then(t)
    if name == "hungry":
        return full_mark(t)
    if name == "chomp":
        # ağız neredeyse kapalı, gözler mutlu kısık; ağızdan bit kırıntıları dökülüyor
        crumbs = [
            rrect(98, 178, 9, 9, 0, t),
            rrect(84, 196, 7, 7, 0, t),
            g_zero(70, 150, 18, T(rot=-20, cx=76, cy=159).then(t)),
            g_one(98, 140, 15, T(rot=15, cx=102, cy=147).then(t)),
        ]
        return chip(ct, jaw=0, eye="closed", clench=True) + crumbs
    if name == "sad":
        return chip(ct, jaw=0, eye="sad") + [g_zero(60, 196, 16, T(rot=90, cx=65, cy=204).then(t))]
    if name == "sleep":
        return chip(ct, jaw=0, eye="closed") + [g_z(70, 70, 22, t), g_z(40, 30, 30, t)]
    if name == "dead":
        return chip(ct, jaw=14, eye="x") + [rrect(82, 200, 8, 8, 0, t), rrect(64, 210, 6, 6, 0, t)]
    raise ValueError(name)


EXPRESSIONS = {"hungry": "😤", "chomp": "😋", "sad": "😢", "sleep": "😴", "dead": "💀"}


def small_mark(t=ID):
    """Yalnız çip, küçük boyutlar için (favicon, sohbet listesi)."""
    # çipin kutusu yaklaşık x 96–246, y 28–214 → 256 alana ortala
    return chip(T(tx=-46, ty=10, s=1.0).then(T(tx=0, ty=0, s=1.0)).then(t), small=True)


# ---------------------------------------------------------------- SVG yazımı


def paths_svg(parts, fill):
    out = []
    for p in parts:
        if isinstance(p, tuple):
            out.append(f'<path fill="{fill}" fill-rule="evenodd" d="{p[1]}"/>')
        else:
            out.append(f'<path fill="{fill}" d="{p}"/>')
    return "\n  ".join(out)


def svg(w, h, body, title="Feed Me More logo", bg=None, bg_shape="rect"):
    back = ""
    if bg:
        back = (
            f'<rect width="{w}" height="{h}" fill="{bg}"/>'
            if bg_shape == "rect"
            else f'<circle cx="{w / 2}" cy="{h / 2}" r="{w / 2}" fill="{bg}"/>'
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {f(w)} {f(h)}" role="img">\n'
        f"  <title>{title}</title>\n  {back}\n  {body}\n</svg>\n"
    )


def sticker_body(parts, stroke=18):
    """Beyaz konturlu sticker: koyu temada da görünür. Kontur katmanı delikleri doldurur."""
    outline = []
    for p in parts:
        d = p[1] if isinstance(p, tuple) else p
        outline.append(f'<path d="{d}"/>')
    return (
        f'<g fill="{PAPER}" stroke="{PAPER}" stroke-width="{stroke}" stroke-linejoin="round">'
        + "".join(outline)
        + "</g>\n  "
        + paths_svg(parts, INK)
    )


def write(name, content, base=None):
    target = (base or OUT) / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content)
    print("wrote", target)


def bbox_of(parts):
    import re

    xs, ys = [], []
    for p in parts:
        d = p[1] if isinstance(p, tuple) else p
        nums = [
            float(n)
            for n in re.findall(r"-?\d+(?:\.\d+)?", re.sub(r"A[\d. ]+? [\d.]+ 0 0 [01] ", " ", d))
        ]
        xs += nums[0::2]
        ys += nums[1::2]
    return min(xs), min(ys), max(xs), max(ys)


def fit(build, box, pad=0.0, optical=0.0):
    """`build(t)` çizimini verilen kutuya (x, y, w, h) ortalayarak sığdırır."""
    x0, y0, x1, y1 = bbox_of(build(ID))
    bw, bh = x1 - x0, y1 - y0
    bx, by, w, h = box
    s = min((w - 2 * pad) / bw, (h - 2 * pad) / bh)
    tx = bx + (w - bw * s) / 2 - x0 * s
    ty = by + (h - bh * s) / 2 - y0 * s + optical * h
    return build(T(tx=tx, ty=ty, s=s))


def main():
    OUT.mkdir(exist_ok=True)

    # --- semboller (tek renk, mürekkep)
    sym = fit(full_mark, (0, 0, 256, 256), pad=8)
    write("fmm-symbol.svg", svg(256, 256, paths_svg(sym, INK)))
    sml = fit(small_mark, (0, 0, 256, 256), pad=10, optical=-0.01)
    write("fmm-symbol-small.svg", svg(256, 256, paths_svg(sml, INK)))

    # --- Telegram avatarı: kare görsel, Telegram daireye kırpar → içerik daire içi güvenli alanda
    av = fit(full_mark, (0, 0, 256, 256), pad=34, optical=-0.01)
    write("fmm-avatar.svg", svg(256, 256, paths_svg(av, INK), bg=VERMILION))
    av_s = fit(small_mark, (0, 0, 256, 256), pad=44, optical=-0.01)
    write("fmm-avatar-small.svg", svg(256, 256, paths_svg(av_s, INK), bg=VERMILION))
    write("fmm-avatar-dark.svg", svg(256, 256, paths_svg(av, VERMILION), bg=INK))

    # --- wordmark
    cap = 40
    letters, ww = wordmark("FEED ME MORE", 0, 0, cap)

    def wm_body(x, y, colors):
        out = []
        for wi, d in letters:
            # harfleri (x, y)'ye kaydır
            import re

            nums = iter(re.split(r"(-?\d+(?:\.\d+)?)", d))
            res, k = "", 0
            arc_left = 0
            for tok in nums:
                if re.fullmatch(r"-?\d+(?:\.\d+)?", tok or "x"):
                    v = float(tok)
                    if arc_left > 2:  # A rx ry rot large sweep → 5 sayı dönüşümsüz
                        res += tok
                    else:
                        res += f(v + (x if k % 2 == 0 else y))
                        k += 1
                    if arc_left:
                        arc_left -= 1
                else:
                    if "A" in tok:
                        arc_left = 5
                    if "M" in tok or "L" in tok or "Z" in tok:
                        pass
                    res += tok
            out.append(f'<path fill="{colors[wi]}" d="{res}"/>')
        return "\n  ".join(out)

    write("fmm-wordmark.svg", svg(ww, cap, wm_body(0, 0, [INK, INK, VERMILION])))
    write("fmm-wordmark-ink.svg", svg(ww, cap, wm_body(0, 0, [INK] * 3)))

    # --- yatay lockup: sembol yüksekliği 256 tuvalinde 3.2 × cap
    H = 256
    s_cap = H / 3.4  # yüksekliğe göre ölçek: wordmark cap = 256/3.4
    gap = s_cap * 0.7
    wscale = s_cap / cap
    lw = H + gap + ww * wscale

    def lockup_h(fill_sym, colors):
        sp = fit(full_mark, (0, 0, H, H), pad=4)
        wy = (H - s_cap) / 2 + 6
        body = paths_svg(sp, fill_sym)
        tr = f"translate({f(H + gap)} {f(wy)}) scale({f(wscale)})"
        g = f'<g transform="{tr}">{wm_body(0, 0, colors)}</g>'
        return body + "\n  " + g

    write("fmm-horizontal.svg", svg(lw, H, lockup_h(INK, [INK, INK, VERMILION])))
    write("fmm-horizontal-ink.svg", svg(lw, H, lockup_h(INK, [INK] * 3)))
    write(
        "fmm-horizontal-on-dark.svg",
        svg(lw, H, lockup_h(VERMILION, [PAPER, PAPER, VERMILION]), bg=INK),
    )
    write("fmm-horizontal-reversed.svg", svg(lw, H, lockup_h(VERMILION, [PAPER, PAPER, VERMILION])))
    write("fmm-horizontal-on-vermilion.svg", svg(lw, H, lockup_h(INK, [INK] * 3), bg=VERMILION))

    # --- dikey (stacked) lockup
    SW = max(256, ww * 1.0) + 32
    sh = 256 + 36 + cap * (SW - 32) / ww + 24

    def lockup_v(fill_sym, colors):
        sp = fit(full_mark, ((SW - 256) / 2, 0, 256, 256), pad=4)
        sc = (SW - 32) / ww
        g = f'<g transform="translate(16 {f(256 + 36)}) scale({f(sc)})">{wm_body(0, 0, colors)}</g>'
        return paths_svg(sp, fill_sym) + "\n  " + g

    write("fmm-stacked.svg", svg(SW, sh, lockup_v(INK, [INK, INK, VERMILION])))
    write(
        "fmm-stacked-on-dark.svg",
        svg(SW, sh, lockup_v(VERMILION, [PAPER, PAPER, VERMILION]), bg=INK),
    )
    write("fmm-stacked-reversed.svg", svg(SW, sh, lockup_v(VERMILION, [PAPER, PAPER, VERMILION])))
    write("fmm-stacked-on-vermilion.svg", svg(SW, sh, lockup_v(INK, [INK] * 3), bg=VERMILION))

    # --- ifadeler
    for name in EXPRESSIONS:
        ex = fit(lambda t, n=name: expression(n, t), (0, 0, 256, 256), pad=10)
        write(
            f"expressions/fmm-{name}.svg",
            svg(256, 256, paths_svg(ex, INK), title=f"Feed Me More: {name}"),
        )

    # --- Telegram sticker kaynakları: 512 kenar, şeffaf zemin, beyaz kontur
    root = Path(__file__).parent
    for name in EXPRESSIONS:
        ex = fit(lambda t, n=name: expression(n, t), (0, 0, 256, 256), pad=16)
        write(
            f"fmm-{name}.svg",
            svg(256, 256, sticker_body(ex), title=f"Feed Me More: {name}"),
            base=root / "stickers",
        )

    # --- admin uyarı görselleri: vermilion zemin, mürekkep çip
    for name, expr in (("alert-failure", "dead"), ("alert-missing", "sad")):
        ex = fit(lambda t, n=expr: expression(n, t), (0, 0, 256, 256), pad=40, optical=-0.01)
        write(f"{name}.svg", svg(256, 256, paths_svg(ex, INK), bg=VERMILION), base=root / "alerts")

    # --- GitHub social preview (1280×640). Metin raster çıktıya render edilir.
    lock_w, lock_h = 900, 900 * H / lw
    sx = lock_w / lw
    lx, ly = (1280 - lock_w) / 2, 210
    social = (
        f'<g transform="translate({f(lx)} {f(ly)}) scale({f(sx)})">'
        + lockup_h(VERMILION, [PAPER, PAPER, VERMILION])
        + "</g>\n  "
        f'<text x="640" y="{f(ly + lock_h + 70)}" text-anchor="middle" fill="{PAPER}" '
        'fill-opacity="0.72" font-family="SF Mono, Menlo, Consolas, monospace" font-size="30">'
        "Her sabah 07:30 · kısa teknoloji bülteni · Telegram</text>\n  "
        f'<rect x="0" y="628" width="1280" height="12" fill="{VERMILION}"/>'
    )
    write("github-social-preview.svg", svg(1280, 640, social, bg=INK), base=root / "social")

    # --- paketin kullandığı dosyalar
    assets = root.parent / "src" / "feedmemore" / "assets"
    write("fmm-favicon.svg", svg(256, 256, paths_svg(sml, INK), bg=VERMILION), base=assets)
    write("fmm-horizontal.svg", svg(lw, H, lockup_h(INK, [INK, INK, VERMILION])), base=assets)

    # --- sunum için: renkli sembol karoları
    write("fmm-symbol-vermilion.svg", svg(256, 256, paths_svg(sym, VERMILION)))
    write("fmm-symbol-paper.svg", svg(256, 256, paths_svg(sym, PAPER)))


if __name__ == "__main__":
    main()
