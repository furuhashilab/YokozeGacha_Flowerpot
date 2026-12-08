# 断面のくらべ図（SVG）: 今の穴 / A 円のまま下ほど広げる / B 外形に沿って広げる。外形は裾を片側2.5mm広げた形
import math, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "data_v5", "gacha_pot_buko_v5.py")
src = open(SRC, encoding="utf-8").read(); src = src[:src.index("def text_cutter")]
sys.argv = ["x", "--", os.path.join(os.environ.get("TEMP", "."), "v6_dummy")]
g = {"__file__": SRC}; exec(compile(src, SRC, "exec"), g)
HEM_GROW, HEM_Z = 2.5, 15.0
def outer(z, t, hem=True):
    r = g["outer_r"](z, t)
    if hem and z < HEM_Z: r += HEM_GROW * (1 - z / HEM_Z) ** 1.5
    return r
HOLE_R, HOLE_Y, FLOOR, RIM_H, PEAK_H = g["HOLE_R"], g["HOLE_Y"], g["FLOOR"], g["RIM_H"], g["PEAK_H"]
zs = np.load(os.path.join(HERE, "prof_zs.npy")); phis = np.load(os.path.join(HERE, "prof_phis.npy"))
A = np.load(os.path.join(HERE, "prof_A_circle_h2.5.npy")); B = np.load(os.path.join(HERE, "prof_B_follow_keepgully_h2.5.npy"))
iW, iE, iN, iS = 0, 90, 45, 135     # phi = -pi(西), 0(東), -pi/2(北=正面), +pi/2(南=背面)
ZT = np.arange(0, RIM_H + 1e-6, 0.3)

def cross_x(z, hem):   # 穴の中心を通る東西の線（y = HOLE_Y）と外形の交点 x（東, 西）
    out = []
    for sgn in (1, -1):
        lo, hi = 0.0, 40.0
        for _ in range(40):
            m = (lo + hi) / 2; t = math.atan2(HOLE_Y, sgn * m)
            if math.hypot(m, HOLE_Y) < outer(z, t, hem): lo = m
            else: hi = m
        out.append(sgn * lo)
    return out

S = 7.0                                   # 1mm = 7px
def panel(ox, oy, title, kind, inner, hem):
    """kind 'ew': 東西断面（左=西）、'ns': 南北断面（左=北=正面）"""
    el = [f'<text x="{ox}" y="{oy - 330}" class="t">{title}</text>']
    P = lambda u, z: f"{ox + u * S:.1f},{oy - z * S:.1f}"
    if kind == "ew":
        L = [cross_x(z, hem) for z in ZT]
        right = [(x[0], z) for x, z in zip(L, ZT)]; left = [(x[1], z) for x, z in zip(L, ZT)]
    else:
        right = [(outer(z, math.pi / 2, hem), z) for z in ZT]; left = [(-outer(z, -math.pi / 2, hem), z) for z in ZT]
    # 鉢の本体（外形）
    poly = left[::-1] + right
    el.append('<polygon class="pot" points="' + " ".join(P(u, z) for u, z in [(left[0][0], 0)] + left + right[::-1] + [(right[0][0], 0)]) + '"/>')
    if kind == "ns":   # 山頂部（背面側）: 採掘ベンチの面から背面まで
        zt = RIM_H + 0.898 * PEAK_H
        pk = []; z = RIM_H
        k = 0
        while RIM_H + k * 3.5 < zt:
            rb = HOLE_R + 0.6 + k * 0.5; y = HOLE_Y + rb
            pk += [(y, RIM_H + k * 3.5), (y, min(zt, RIM_H + (k + 1) * 3.5))]; k += 1
        pk += [(outer(RIM_H, math.pi / 2) - 0.05 * (zt - RIM_H), zt), (outer(RIM_H, math.pi / 2), RIM_H)]
        el.append('<polygon class="pot" points="' + " ".join(P(u, z) for u, z in pk) + '"/>')
    # 穴
    if inner is None:
        hl = [(HOLE_Y * (kind == "ns") - HOLE_R, z) for z in (FLOOR, RIM_H)]; hr = [(HOLE_Y * (kind == "ns") + HOLE_R, z) for z in (RIM_H, FLOOR)]
    else:
        a, b = (iW, iE) if kind == "ew" else (iN, iS)
        c = 0.0 if kind == "ew" else HOLE_Y
        hl = [(c - inner[k, a], z) for k, z in enumerate(zs)][::-1]; hr = [(c + inner[k, b], z) for k, z in enumerate(zs)]
        hl = hl[::-1]; hl = [(hl[0][0], FLOOR)] + hl if False else hl
        hl = sorted(hl, key=lambda p: p[1]); hr = sorted(hr, key=lambda p: -p[1])
    hole = hl + hr
    el.append('<polygon class="hole" points="' + " ".join(P(u, z) for u, z in hole) + f' {P(hl[0][0], FLOOR)}"/>')
    # 今の穴の線（比較用）
    if inner is not None:
        c = 0.0 if kind == "ew" else HOLE_Y
        el.append(f'<polyline class="old" points="{P(c - HOLE_R, RIM_H)} {P(c - HOLE_R, FLOOR)} {P(c + HOLE_R, FLOOR)} {P(c + HOLE_R, RIM_H)}"/>')
    # 今の外形（裾を広げる前）
    if hem:
        if kind == "ew":
            L0 = [cross_x(z, False) for z in ZT if z < HEM_Z + 0.5]
            for side in (0, 1):
                el.append('<polyline class="old" points="' + " ".join(P(x[side], z) for x, z in zip(L0, ZT)) + '"/>')
        else:
            for sg, t in ((1, math.pi / 2), (-1, -math.pi / 2)):
                el.append('<polyline class="old" points="' + " ".join(P(sg * outer(z, t, False), z) for z in ZT if z < HEM_Z + 0.5) + '"/>')
    lab = ("西", "東") if kind == "ew" else ("正面（北・BUKO）", "背面（南）")
    el.append(f'<text x="{ox - 27 * S}" y="{oy + 22}" class="s">{lab[0]}</text><text x="{ox + 27 * S}" y="{oy + 22}" class="s" text-anchor="end">{lab[1]}</text>')
    el.append(f'<line x1="{ox - 32 * S}" y1="{oy}" x2="{ox + 32 * S}" y2="{oy}" class="gnd"/>')
    return el

def plan(ox, oy, title, inner, z):
    k = int(np.argmin(np.abs(zs - z)))
    el = [f'<text x="{ox}" y="{oy - 220}" class="t">{title}</text>']
    ts = np.linspace(-math.pi, math.pi, 360, endpoint=False)
    Q = lambda x, y: f"{ox + x * S:.1f},{oy + y * S:.1f}"     # 画面の下 = 正面（北, -Y）にしたいので y を反転
    el.append('<polygon class="pot" points="' + " ".join(Q(outer(z, t) * math.cos(t), -outer(z, t) * math.sin(t)) for t in ts) + '"/>')
    if inner is None:
        el.append('<polygon class="hole" points="' + " ".join(Q(HOLE_R * math.cos(p), -(HOLE_Y + HOLE_R * math.sin(p))) for p in phis) + '"/>')
    else:
        el.append('<polygon class="hole" points="' + " ".join(Q(inner[k, j] * math.cos(p), -(HOLE_Y + inner[k, j] * math.sin(p))) for j, p in enumerate(phis)) + '"/>')
        el.append('<polygon class="old" points="' + " ".join(Q(HOLE_R * math.cos(p), -(HOLE_Y + HOLE_R * math.sin(p))) for p in phis) + '"/>')
    el.append(f'<text x="{ox}" y="{oy + 205}" class="s" text-anchor="middle">正面（北・BUKO）</text>')
    return el

W, H = 1500, 1500
cols = [(250, "今（v2）", None, False, "22.4 ml"), (750, "A：円のまま下ほど広げる", A, True, "25.6 ml（+14%）"),
        (1250, "B：外形に沿って下ほど広げる", B, True, "34.7 ml（+55%）")]
el = []
for x, name, inn, hem, ml in cols:
    el.append(f'<text x="{x}" y="45" class="h" text-anchor="middle">{name}</text>')
    el.append(f'<text x="{x}" y="80" class="m" text-anchor="middle">土の入る量 {ml}</text>')
    el += panel(x, 470, "東西の断面", "ew", inn, hem)
    el += panel(x, 900, "南北の断面", "ns", inn, hem)
    el += plan(x, 1230, "高さ6mmの水平断面（上から）", inn, 6.0)
note = ("灰色＝鉢、茶色＝土の入るところ、細い線＝今の形。外形の変化は裾だけ（底のふちを片側2.5mm外へ、高さ15mmで元に戻す）。"
        "穴の口（縁）は今と同じ大きさ。壁は2mm以上、内側の張り出しは45°以内（サポート不要）。")
el.append('<text x="750" y="1455" class="s" text-anchor="middle">灰色＝鉢、茶色＝土の入るところ、青い点線＝今の形。外形の変化は裾だけ（底のふちを片側2.5mm外へ、高さ15mmで元に戻す）。</text>')
el.append('<text x="750" y="1482" class="s" text-anchor="middle">穴の口（縁）は今と同じ大きさ。壁は2mm以上、内側の張り出しは45°以内（サポート不要）。Aは正面の BUKO の文字のところで壁が一番薄く、そこで広げられなくなる。</text>')
css = """<style>.h{font:bold 30px sans-serif;fill:#222}.m{font:bold 26px sans-serif;fill:#8a4b16}.t{font:20px sans-serif;fill:#444;text-anchor:middle}
.s{font:17px sans-serif;fill:#555}.pot{fill:#d9d6cf;stroke:#555;stroke-width:1.5}.hole{fill:#9a6a3c;stroke:#5a3a1c;stroke-width:1.5}
.old{fill:none;stroke:#1a5fb4;stroke-width:2;stroke-dasharray:6 4}.gnd{stroke:#999;stroke-width:1}</style>"""
svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}"><rect width="{W}" height="{H}" fill="#fff"/>{css}' + "".join(el) + "</svg>"
open(os.path.join(HERE, "compare_sections.svg"), "w", encoding="utf-8").write(svg)
print("ok")
