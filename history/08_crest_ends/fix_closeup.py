# =====================================================================
# 育てるガチャ 植木鉢「武甲山」v7 — 3Dプリント用モデル生成スクリプト（一色）
#
# 実行（このフォルダで）:
#   blender -b --python gacha_pot_buko_v7.py                 # 出力先 = このファイルと同じフォルダ
#   blender -b --python gacha_pot_buko_v7.py -- <出力フォルダ>
#   NORENDER=1 を付けると画像と .blend を作らず、チェックと STL/3MF だけ
#
# 出力: gacha_pot_buko_v7.blend / .stl / .3mf / previews/*.png / check_report.json
# 単位: mm（STL・3MF とも mm）
#
# 形のしくみ（v6 = GitHub の v3 がベース。v7 で変えたのは山頂部の両端）:
#   - 山すそ（鉢の本体）: 6段の段々。正面（北, -Y）は採掘で切り立った壁と段
#   - 横と背面: 山頂のあたりから斜めに下りる尾根と谷。谷は下るほど横へずれ、裾ほど深い。
#               段の高さは尾根ごとに上下にずれ、段の奥行きも場所ごとにばらつく
#   - 正面の壁に「BUKO」を刻む（深さ 1mm。溝は奥ほど下げてあり、サポートなしで刷れる）
#   - 裾: 底のふちを片側 HEM_GROW だけ外へ広げ、高さ HEM_Z で元の形に戻す（実物で底に余裕があった）
#   - 植える穴: 口（縁）は円のまま。下へ行くほど、外形に沿って壁 INNER_WALL を残すところまで広げる
#               （内側の張り出しは 45° 以内）。底に水抜き穴＋十字の溝（底は平らのまま排水）
#   - 山頂部: 縁より上の後ろ半分。上側は武甲山の実際の稜線で切り取り（両端は縁までなめらかに下ろす）、
#             穴側は上に行くほど奥へ下がる円弧状のベンチ（石灰石採掘の段）
#   - 稜線: 国土地理院 DEM10B から、横瀬駅付近（山頂の北 約3.9km）から見た形を計算
#           （buko_silhouette.py → buko_profile_raw.json → 下の BUKO_SIL）。
#           横幅に対する高さは本物の比率 SIL_ASPECT に PEAK_EXAG 倍の強調をかける
# =====================================================================
import bpy, bmesh, math, os, sys, json
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

# ===================== 寸法パラメータ（mm） =====================
# --- カプセル ---
CAPSULE_OUTER_D = 75.0      # カプセル外径（固定）
CAPSULE_INNER_D = 70.0      # カプセル内径【要実測・仮】
CAPSULE_INNER_H = 70.0      # カプセル内高【要実測・仮】
CAPSULE_CLEARANCE_MIN = 1.0 # これ以上すき間があれば合格

# --- 土 ---
SOIL_EXPANSION = 3.0        # 圧縮土の膨張倍率（体積）。実測 2〜3倍 の上限側

# --- 山すそ（本体） ---
BASE_A = 27.0               # 山すそ楕円の半径 東西(X)
BASE_B = 25.0               # 山すそ楕円の半径 南北(Y)
BASE_YC = 1.5               # 楕円の中心を後ろ(+Y)へずらす量（山頂部の厚み用）
TIERS = 6                   # 段の数
TIER_H = 5.0                # 1段の高さ → 縁の高さ RIM_H = TIERS * TIER_H
FRONT_LEAN, BACK_LEAN = 0.15, 0.8   # 1段の中で壁が内側へ傾く量（正面は切り立つ）
FRONT_BENCH, BACK_BENCH = 0.45, 0.15  # 段の奥行き

# --- 植える穴 ---
HOLE_R = 16.3               # 穴の半径
HOLE_Y = -1.5               # 穴の中心（正面寄り）
FLOOR = 3.2                 # 底の厚さ
INNER_WALL = 2.0            # 穴を広げるとき、外側の面との間に残す壁（チェックの基準 WALL_MIN より余裕を持たせる）
INNER_DZ = 0.5              # 穴の形を計算する高さの刻み
INNER_SEG = 240             # 穴の形を計算する方向の数
INNER_SMOOTH = 3            # 穴の形をなめらかにする幅（刻みの数。方向・高さとも）

# --- 裾（v6） ---
HEM_GROW = 1.5              # 底のふちを片側この量だけ外へ。実物で「直径5mm（片側2.5mm）広げられる」→ すき間1mmを残す
HEM_Z = 15.0                # この高さで広げる量が 0 に戻る
HEM_POW = 1.5               # 戻り方（大きいほど底の近くだけ広がる）

# --- 山頂部 ---
PEAK_EXAG = 2.2             # 稜線の高さの強調倍率（横幅に対して。1.0 = 横瀬から見たままの比率）
PEAK_H = None               # 下で SIL_ASPECT から計算
PEAK_HALF_W = 21.0          # 稜線の横幅の半分
PEAK_BACK_SLOPE = 0.05      # 山頂部の背面の傾き（高さ1mmあたり内側へ）
PEAK_FRONT_Y = HOLE_Y + 1.0 # 山頂部の正面の切り口（これより手前は縁の高さで平ら）
QUARRY_BENCH_D = 0.5        # 採掘ベンチの奥行き
QUARRY_BENCH_H = 3.5        # 採掘ベンチの高さ
QUARRY_FIRST = 0.6          # 一番下のベンチと穴のふちの間
# --- 山頂部の両端（v7） ---
PEAK_FOOT = 0.38            # 稜線の両端を縁までなめらかに下ろす範囲（横幅の半分に対する割合。山頂付近は変えない）
CORNER_DEG = 25.0           # 山頂部の両端で、穴側の面を寝かせる傾き（水平から）。段々はここで斜面に溶けこむ
CORNER_SPREAD = 55.0        # 東西の端からこの角度（度、穴の中心のまわり）で斜面が垂直に戻り、段々だけになる
CORNER_SEG = 256            # 穴側の切り取り形の方向の数
CORNER_FLAT = 12.0          # 東西の端の真正面（0°）では縁の高さまで寝かせ、端からこの角度（度）で CORNER_DEG まで立ち上げる


# --- 文字（正面に刻む） ---
TEXT = "BUKO"
TEXT_SIZE = 9.0             # 文字の大きさ（フォントの大きさ。大文字の高さは約0.7倍）
TEXT_Z = 11.0               # 文字の中心の高さ
TEXT_DEPTH = 1.0            # 刻む深さ
TEXT_SLANT = 1.3            # 文字の溝を奥ほど下げる傾き（溝の天井が水平から52°→サポート不要）

# --- 排水 ---
DRAIN_R = 2.5               # 水抜き穴の半径
GROOVE_W = 3.0              # 底の十字溝の幅
GROOVE_D = 1.4              # 底の十字溝の深さ（ブリッジ）

# --- 印刷チェック ---
WALL_MIN = 1.5              # 最低の壁厚
OVERHANG_MAX = 45.0         # 許容オーバーハング角（垂直から）
PLA_DENSITY = 1.24          # g/cm3（重さの目安）

# --- メッシュ ---
SEG = 192
MAXLEN = 0.8

# 武甲山の稜線：国土地理院 DEM10B から、横瀬駅付近（山頂の北 約3.9km）から見た形（buko_silhouette.py）
# x: -1=左(東) 〜 1=右(西)。方位 -21.2°〜27.0°、仰角 5.46° より上。高さ 0〜1
SIL_ASPECT = 0.1931         # 本物の 高さ÷横幅（強調なし）
BUKO_SIL = [
    (-1.000, 0.000), (-0.967, 0.059), (-0.933, 0.117), (-0.900, 0.173), (-0.867, 0.228), (-0.833, 0.281),
    (-0.800, 0.337), (-0.767, 0.402), (-0.733, 0.475), (-0.700, 0.545), (-0.667, 0.602), (-0.633, 0.640),
    (-0.600, 0.665), (-0.567, 0.686), (-0.533, 0.704), (-0.500, 0.715), (-0.467, 0.721), (-0.433, 0.733),
    (-0.400, 0.757), (-0.367, 0.790), (-0.333, 0.823), (-0.300, 0.847), (-0.267, 0.864), (-0.233, 0.885),
    (-0.200, 0.915), (-0.167, 0.948), (-0.133, 0.970), (-0.100, 0.970), (-0.067, 0.952), (-0.033, 0.926),
    (0.000, 0.898), (0.033, 0.873), (0.067, 0.853), (0.100, 0.836), (0.133, 0.824), (0.167, 0.814),
    (0.200, 0.806), (0.233, 0.794), (0.267, 0.776), (0.300, 0.754), (0.333, 0.732), (0.367, 0.713),
    (0.400, 0.696), (0.433, 0.676), (0.467, 0.648), (0.500, 0.615), (0.533, 0.580), (0.567, 0.546),
    (0.600, 0.513), (0.633, 0.474), (0.667, 0.426), (0.700, 0.372), (0.733, 0.322), (0.767, 0.282),
    (0.800, 0.251), (0.833, 0.225), (0.867, 0.204), (0.900, 0.183), (0.933, 0.164), (0.967, 0.147),
    (1.000, 0.000)]
# =====================================================================
PEAK_H = PEAK_EXAG * SIL_ASPECT * 2 * PEAK_HALF_W

RIM_H = TIERS * TIER_H
C_ZTOP = RIM_H + PEAK_H   # 谷が集まる高さ（山頂）
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = os.path.abspath(argv[0]) if argv else os.path.dirname(os.path.abspath(__file__))
PREV = os.path.join(OUT, "previews")
os.makedirs(PREV, exist_ok=True)

for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 0.001
scene.unit_settings.length_unit = 'MILLIMETERS'


# ---------------------------------------------------------------- メッシュ生成
def smooth(me, ang=35):
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(ang))


def link(name, bm):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); scene.collection.objects.link(ob)
    return ob


def revolve(name, pts, rfun, seg=SEG, maxlen=MAXLEN):
    """断面 pts=[(r,z,tag)] を Z 軸まわりに回した閉じた立体。r=0 は極。
    rfun(r,z,tag,theta) が実際の半径。同じ tag の区間は細分点でも rfun を評価、違う tag は線形補間。"""
    thetas = [2 * math.pi * k / seg for k in range(seg)]

    def ring(r, z, tag):
        return None if r == 0 else [rfun(r, z, tag, t) for t in thetas]

    rows = [(pts[0][1], ring(*pts[0]))]
    for a, b in zip(pts, pts[1:]):
        n = max(1, math.ceil(math.hypot(b[0] - a[0], b[1] - a[1]) / maxlen))
        Ra, Rb = ring(*a), ring(*b)
        for k in range(1, n + 1):
            t = k / n
            r = a[0] + (b[0] - a[0]) * t
            z = a[1] + (b[1] - a[1]) * t
            if k == n:
                R = Rb
            elif a[2] == b[2] and r != 0:
                R = ring(r, z, a[2])
            else:
                R = [(Ra[i] if Ra else 0) * (1 - t) + (Rb[i] if Rb else 0) * t for i in range(seg)]
            rows.append((z, R))
    bm = bmesh.new()
    prev = None
    for z, R in rows:
        cur = bm.verts.new((0, 0, z)) if R is None else \
            [bm.verts.new((R[i] * math.cos(thetas[i]), R[i] * math.sin(thetas[i]), z)) for i in range(seg)]
        if prev is not None:
            if isinstance(prev, list) and isinstance(cur, list):
                for i in range(seg):
                    j = (i + 1) % seg
                    bm.faces.new((prev[i], prev[j], cur[j], cur[i]))
            elif isinstance(prev, list):
                for i in range(seg):
                    bm.faces.new((prev[i], prev[(i + 1) % seg], cur))
            else:
                for i in range(seg):
                    bm.faces.new((prev, cur[(i + 1) % seg], cur[i]))
        prev = cur
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = link(name, bm)
    smooth(ob.data)
    return ob


def cylinder(name, r, z0, z1, cx=0.0, cy=0.0, seg=128, rot_deg=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=z1 - z0)
    rot = math.radians(rot_deg)
    for v in bm.verts:
        x, y = v.co.x, v.co.y
        v.co.x = x * math.cos(rot) - y * math.sin(rot) + cx
        v.co.y = x * math.sin(rot) + y * math.cos(rot) + cy
        v.co.z += (z0 + z1) / 2
    return link(name, bm)


def box(name, x0, x1, y0, y1, z0, z1):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x = x0 if v.co.x < 0 else x1
        v.co.y = y0 if v.co.y < 0 else y1
        v.co.z = z0 if v.co.z < 0 else z1
    return link(name, bm)


def prism_xz(name, poly, y0, y1):
    bm = bmesh.new()
    f = [bm.verts.new((x, y0, z)) for x, z in poly]
    b = [bm.verts.new((x, y1, z)) for x, z in poly]
    bm.faces.new(f); bm.faces.new(list(reversed(b)))
    for i in range(len(poly)):
        j = (i + 1) % len(poly)
        bm.faces.new((f[i], f[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link(name, bm)


def prism_yz(name, poly, x0, x1):
    bm = bmesh.new()
    f = [bm.verts.new((x0, y, z)) for y, z in poly]
    b = [bm.verts.new((x1, y, z)) for y, z in poly]
    bm.faces.new(f); bm.faces.new(list(reversed(b)))
    for i in range(len(poly)):
        j = (i + 1) % len(poly)
        bm.faces.new((f[i], f[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link(name, bm)


def boolean(ob, cutters, op='DIFFERENCE'):
    for c in cutters:
        mod = ob.modifiers.new("b", 'BOOLEAN')
        mod.operation = op; mod.object = c; mod.solver = 'EXACT'
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        ob.modifiers.remove(mod)
        old = ob.data; ob.data = me; bpy.data.meshes.remove(old)
        bpy.data.objects.remove(c)
    smooth(ob.data)


def interp(pts, x):
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return pts[0][1] if x < pts[0][0] else pts[-1][1]


# ---------------------------------------------------------------- 鉢の形
def base_radius(t):
    """中心からの方向 t に対する山すそ楕円（中心 (0, BASE_YC)）までの距離"""
    c, s = math.cos(t), math.sin(t)
    A = c * c / BASE_A ** 2 + s * s / BASE_B ** 2
    B = s * BASE_YC / BASE_B ** 2
    C = BASE_YC ** 2 / BASE_B ** 2 - 1
    return (B + math.sqrt(B * B - A * C)) / A


def front_w(t):            # 正面(北, -Y)ほど 1
    return max(0.0, -math.sin(t)) ** 1.5


def lean(t):  return FRONT_LEAN * front_w(t) + BACK_LEAN * (1 - front_w(t))
def bench(t): return FRONT_BENCH * front_w(t) + BACK_BENCH * (1 - front_w(t))


# --- 尾根と谷（正面の採掘面と文字のところ以外） ---
FRONT_KEEP = 0.62           # 正面（北）から ±この角度(rad) は採掘の段のまま
FRONT_FADE = 0.35           # そこから尾根・谷が出てくるまでの角度
BENCH_WOBBLE = 0.55         # 段の奥行きを方向ごとにばらつかせる量


def angdiff(a, b):
    return (a - b + math.pi) % (2 * math.pi) - math.pi


def side_w(t):             # 正面の採掘面では 0、横と背面では 1
    d = abs(angdiff(t, -math.pi / 2))
    x = min(1.0, max(0.0, (d - FRONT_KEEP) / FRONT_FADE))
    return x * x * (3 - 2 * x)


def hole_r(t):             # 原点から方向 t に穴のふちまでの距離
    sn = math.sin(t); b = -2 * HOLE_Y * sn; c = HOLE_Y ** 2 - HOLE_R ** 2
    return (-b + math.sqrt(b * b - 4 * c)) / 2


def wobble(j, t):          # 段 j の奥行きのばらつき（-1〜1、なめらか）
    return (0.6 * math.sin(2 * t + 1.7 * j + 0.4) + 0.4 * math.sin(5 * t - 2.3 * j + 1.1))


# --- 斜めの尾根と谷 ---
# 谷: (山頂近くでの方向 rad, 下るにつれて横へずれる量 rad, 狭い側の幅, 広い側の幅, 深さ係数)
# ずれる量の符号: + は反時計回り。おおむね山頂（背面 +Y）から外へ広がる向きに、いくつかは逆向き
C_GULLIES = [(2.05, +0.75, 0.13, 0.30, 1.0), (1.20, -0.70, 0.12, 0.28, 0.9), (2.75, +0.55, 0.12, 0.26, 0.8),
             (0.55, -0.60, 0.13, 0.30, 1.0), (1.62, +0.35, 0.10, 0.22, 0.6), (3.30, +0.45, 0.12, 0.28, 0.9),
             (-0.05, -0.50, 0.12, 0.26, 0.8), (0.95, +0.30, 0.10, 0.20, 0.5)]
C_GULLY_MAX = 5.5           # 谷の最大の深さ
C_STEP_EPS = 0.6            # 段の角の丸み（この高さの間で段が切り替わる）
C_TIER_SHIFT = 1.5          # 尾根ごとに段の高さをずらす最大量
C_DZ = 0.3                  # 側面の高さ方向の刻み
C_GULLY_ON_CREST = False    # 谷を縁より上（山頂部の背面）にも刻むか（True にするとブーリアンが壊れた）


def c_gully_center(a0, sh, z):
    return a0 + sh * min(1.0, max(0.0, 1 - z / C_ZTOP))


def c_gully(z, t):
    """谷の深さ係数 0〜1（谷の中心で1）"""
    g = 0.0
    for a0, sh, wn, ww, k in C_GULLIES:
        d = angdiff(t, c_gully_center(a0, sh, z))
        # 下るほど sh の向きへずれる → 上へ行くと谷から抜ける側（sh と同じ向き）を広くゆるやかにする
        w = ww if d * sh > 0 else wn
        x = abs(d) / w
        if x < 1:
            g = max(g, k * (0.5 + 0.5 * math.cos(math.pi * x)))
    return g


def c_tier_shift(i, t):
    """段 i の境目の高さのずれ。谷をまたぐごとに不規則に上下する"""
    zb = i * TIER_H
    off = 0.0
    for n, (a0, sh, wn, ww, k) in enumerate(C_GULLIES):
        d = angdiff(t, c_gully_center(a0, sh, zb))
        jump = C_TIER_SHIFT * math.sin(2.3 * n + 1.9 * i + 0.7) * 0.6
        off += jump * (0.5 + 0.5 * math.tanh(d / 0.06))
    off = max(-C_TIER_SHIFT, min(C_TIER_SHIFT, off))
    return off * side_w(t)


def smoothstep(x):
    x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)


def outer_r(z, t, i=None):
    """高さ z、方向 t での外側の半径（i は使わない。昔の呼び方との互換用）"""
    w = side_w(t)
    zz = min(z, RIM_H)
    r = base_radius(t) - lean(t) * zz / TIER_H
    for i in range(1, TIERS):
        zb = i * TIER_H + c_tier_shift(i, t)
        b = max(0.05, bench(t) + BENCH_WOBBLE * w * wobble(i - 1, t))
        r -= b * smoothstep((z - zb) / C_STEP_EPS + 0.5)
    if z > RIM_H:
        r -= PEAK_BACK_SLOPE * (z - RIM_H)
    # 谷: 裾ほど深い。穴（縁より上は採掘ベンチ）との間に壁 WALL_MIN+0.4 を必ず残す
    if w > 0 and z < (C_ZTOP if C_GULLY_ON_CREST else RIM_H):
        zend = C_ZTOP if C_GULLY_ON_CREST else RIM_H     # 谷が消える高さ（ここで深さ 0 → 縁が谷の上に張り出さない）
        depth = C_GULLY_MAX * c_gully(z, t) * w * (1 - z / zend) ** 0.9
        if z <= RIM_H:
            inner = hole_r(t) if z > FLOOR - 1.5 else r - 12.0
        else:
            kb = int((z - RIM_H) // QUARRY_BENCH_H)
            rb = HOLE_R + QUARRY_FIRST + kb * QUARRY_BENCH_D
            sn = math.sin(t); bq = -2 * HOLE_Y * sn; cq = HOLE_Y ** 2 - rb ** 2
            inner = (-bq + math.sqrt(bq * bq - 4 * cq)) / 2
        r -= max(0.0, min(depth, r - inner - WALL_MIN - 0.4))
    if FLOOR - 1.5 < z <= RIM_H:
        r = max(r, hole_r(t) + WALL_MIN + 0.4)
    if z < HEM_Z:
        r += HEM_GROW * (1 - z / HEM_Z) ** HEM_POW
    return r


def text_band(z, t):
    """文字の溝のぶん外側の面が内側に来る量（穴を広げるときの見込み）"""
    d = abs(angdiff(t, -math.pi / 2))
    half_h = TEXT_SIZE * 0.5 + TEXT_DEPTH * TEXT_SLANT + 0.5
    return TEXT_DEPTH + 0.3 if d < 0.95 and abs(z - TEXT_Z) < half_h else 0.0


def inner_profile():
    """植える穴の形 R[z, phi]（穴の中心 (0, HOLE_Y) からの距離）。
    外側の面（谷・段・文字の溝を含む、上下 ±2.5mm の範囲）から立体の距離で INNER_WALL 以上離し、
    口（RIM_H）は HOLE_R のまま、下へ 1mm 下りるごとに最大 1mm 広げる（45°）。今の穴より狭くはしない"""
    zs = np.linspace(FLOOR, RIM_H, int(round((RIM_H - FLOOR) / INNER_DZ)) + 1)
    phis = np.linspace(-math.pi, math.pi, INNER_SEG, endpoint=False)
    NT = 540
    ts = np.linspace(-math.pi, math.pi, NT, endpoint=False)
    zall = np.arange(0.0, RIM_H + 3.01, 0.25)
    OR = np.array([[outer_r(z, t) - text_band(z, t) for t in ts] for z in zall])      # [z, t]
    OX, OY = OR * np.cos(ts)[None, :], OR * np.sin(ts)[None, :]
    u = np.stack([np.cos(phis), np.sin(phis)], 1)
    L = np.zeros((len(zs), len(phis)))
    for k, z in enumerate(zs):
        m = np.abs(zall - z) <= 2.5
        Px, Py, Pz = OX[m].ravel(), OY[m].ravel(), np.repeat(zall[m], NT)
        sl = int(np.argmin(np.abs(zall - z)))
        lo = np.full(len(phis), HOLE_R - 1.0); hi = np.full(len(phis), 45.0)
        for _ in range(26):
            mid = (lo + hi) / 2
            qx, qy = mid * u[:, 0], HOLE_Y + mid * u[:, 1]
            tq = np.arctan2(qy, qx); iq = np.round((tq + math.pi) / (2 * math.pi) * NT).astype(int) % NT
            inside = np.hypot(qx, qy) < OR[sl, iq]
            d2 = (qx[:, None] - Px[None, :]) ** 2 + (qy[:, None] - Py[None, :]) ** 2 + (z - Pz[None, :]) ** 2
            ok = inside & (d2.min(axis=1) >= INNER_WALL ** 2)
            lo = np.where(ok, mid, lo); hi = np.where(ok, hi, mid)
        L[k] = lo
    # なめらかに: 最小値フィルタ → 同じ幅の平均（結果は必ず L 以下）
    w = INNER_SMOOTH
    def shift_z(A, dz):     # 高さ方向にずらす（端はそのまま延ばす）
        if dz == 0:
            return A
        idx = np.clip(np.arange(len(A)) + dz, 0, len(A) - 1)
        return A[idx]

    def roll_min(A):
        B = A.copy()
        for dz in range(-w, w + 1):
            for dp in range(-w, w + 1):
                B = np.minimum(B, np.roll(shift_z(A, dz), dp, axis=1))
        return B

    def roll_mean(A):
        S = np.zeros_like(A); n = 0
        for dz in range(-w, w + 1):
            for dp in range(-w, w + 1):
                S += np.roll(shift_z(A, dz), dp, axis=1); n += 1
        return S / n
    R = np.minimum(roll_mean(roll_min(L)), L)
    # 口から下へ、45°まで広げられる
    out = np.zeros_like(R)
    out[-1] = HOLE_R
    for k in range(len(zs) - 2, -1, -1):
        out[k] = np.minimum(R[k], out[k + 1] + (zs[k + 1] - zs[k]))
    out = np.maximum(out, HOLE_R)
    return zs, phis, out


INNER = None


def cavity_mesh(name, z_top):
    """inner_profile の形の閉じた立体（底 FLOOR、上 z_top。RIM_H より上は HOLE_R の円柱）"""
    zs, phis, R = INNER
    rows = [(float(z), R[k]) for k, z in enumerate(zs)]
    if z_top > RIM_H + 1e-6:
        rows.append((z_top, np.full(len(phis), HOLE_R)))
    bm = bmesh.new()
    vb = bm.verts.new((0, HOLE_Y, FLOOR)); vt = bm.verts.new((0, HOLE_Y, rows[-1][0]))
    prev = None
    for z, Rr in rows:
        cur = [bm.verts.new((Rr[i] * math.cos(p), HOLE_Y + Rr[i] * math.sin(p), z)) for i, p in enumerate(phis)]
        n = len(cur)
        if prev is None:
            for i in range(n):
                bm.faces.new((vb, cur[(i + 1) % n], cur[i]))
        else:
            for i in range(n):
                j = (i + 1) % n
                bm.faces.new((prev[i], prev[j], cur[j], cur[i]))
        prev = cur
    for i in range(len(prev)):
        bm.faces.new((prev[i], prev[(i + 1) % len(prev)], vt))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link(name, bm)


def text_cutter():
    """TEXT を正面（北, -Y）の壁に沿って曲げた、刻むための立体"""
    cu = bpy.data.curves.new("txt", 'FONT'); cu.body = TEXT; cu.size = TEXT_SIZE
    cu.align_x = 'CENTER'; cu.align_y = 'CENTER'; cu.fill_mode = 'BOTH'
    to = bpy.data.objects.new("txt", cu); scene.collection.objects.link(to)
    me = bpy.data.meshes.new_from_object(to.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(to); bpy.data.curves.remove(cu)
    bm = bmesh.new(); bm.from_mesh(me); bpy.data.meshes.remove(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    for v in bm.verts:
        v.co.z = 0.0
    # 曲げたときに角ばらないよう、縦の線で細かく切る。段の境目も横の線で切る
    xs = [v.co.x for v in bm.verts]
    x = min(xs) + 0.4
    while x < max(xs):
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(x, 0, 0), plane_no=(1, 0, 0))
        x += 0.4
    for i in range(1, TIERS):
        for dy in (-C_STEP_EPS / 2, 0.0, C_STEP_EPS / 2):
            y = i * TIER_H - TEXT_Z + dy
            bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, y, 0), plane_no=(0, 1, 0))
    bmesh.ops.triangulate(bm, faces=bm.faces)
    ext = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])
    for v in ext["geom"]:
        if isinstance(v, bmesh.types.BMVert):
            v.co.z = 1.0
    r_ref = outer_r(TEXT_Z, -math.pi / 2)
    for v in bm.verts:
        u, h, w = v.co.x, v.co.y, v.co.z
        t = -math.pi / 2 + u / r_ref
        z = TEXT_Z + h
        r0 = outer_r(z, t)
        r = r0 - TEXT_DEPTH + w * (TEXT_DEPTH + 2.0)
        # 奥（r が小さい）ほど低くする → 溝の天井が下向きの斜面になり、宙に浮いた天井ができない
        v.co = (r * math.cos(t), r * math.sin(t), z + TEXT_SLANT * (r - r0))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link("cut_text", bm)

def quarry_cutter(z_top):
    """山頂部の穴側と正面を切る形（縁より上）。穴の中心のまわりの方向 phi ごとに、高さ z での半径 = max(段々, 斜面)。
    穴の中心より手前（正面側の半分）は縁より上をすべて切る。
    段々: 高さ QUARRY_BENCH_H ごとに QUARRY_BENCH_D ずつ奥へ下がる採掘ベンチ。
    斜面: 山頂部の両端（東西の端）ほど寝た斜面（端で CORNER_DEG）。端から CORNER_SPREAD 離れると垂直になり、段々だけが残る。
    段々も端に近いほど浅くし（端では段のない一定の傾き）、斜面に切られて細い刃のような縁が残らないようにする。
    下から上へ半径が広がるだけなので、張り出し（下向きの面）はできない"""
    nb = math.ceil(PEAK_H / QUARRY_BENCH_H)              # ベンチの数（これより上は一番奥の半径のまま）
    r0 = HOLE_R + QUARRY_FIRST
    H, D, eps = QUARRY_BENCH_H, QUARRY_BENCH_D, 0.05     # 段の壁は高さ eps の間で奥へ下がる（ほぼ垂直）
    phis = [2 * math.pi * i / CORNER_SEG for i in range(CORNER_SEG)]
    def weight(phi):        # 東西の端で 0、端から CORNER_SPREAD 離れると 1
        psi = min(abs(angdiff(phi, 0.0)), abs(angdiff(phi, math.pi)))
        u = min(1.0, psi / math.radians(CORNER_SPREAD))
        return u * u * (3 - 2 * u)
    ws = [weight(p) for p in phis]
    def slope_deg(phi):     # 穴側の面の傾き（水平から）。東西の端の真正面で 0（縁の高さ）→ CORNER_FLAT で CORNER_DEG → CORNER_SPREAD で垂直
        psi = math.degrees(min(abs(angdiff(phi, 0.0)), abs(angdiff(phi, math.pi))))
        if psi <= CORNER_FLAT:
            return CORNER_DEG * psi / CORNER_FLAT
        v = min(1.0, (psi - CORNER_FLAT) / (CORNER_SPREAD - CORNER_FLAT))
        return CORNER_DEG + (90.0 - CORNER_DEG) * v * v * (3 - 2 * v)
    cots = []
    for p in phis:
        c = slope_deg(p)
        cots.append(1e9 if c < 1e-6 else (0.0 if c >= 89.999 else 1.0 / math.tan(math.radians(c))))
    front = [math.sin(p) < 0 for p in phis]   # 正面側の半分（穴の中心より手前）は縁より上をすべて切る
    def ring(dz):
        steps = sum(min(1.0, max(0.0, (dz - k * H) / eps)) for k in range(1, nb + 1))   # 段々（何段奥へ下がったか）
        ramp = min(dz / H, nb)                                                           # 段をならした一定の傾き
        out = []
        for u, ct, fr in zip(ws, cots, front):
            if fr or ct > 1e8:
                out.append(40.0); continue
            rb = r0 + D * (u * steps + (1 - u) * ramp)     # 端ほど段が浅くなり、なめらかな面に溶けこむ
            out.append(min(40.0, max(rb, r0 - 0.15 + dz * ct)))
        return out
    zt = z_top - RIM_H
    dzs = sorted(set([round(i * 0.25, 4) for i in range(int(zt / 0.25) + 1)] +
                     [round(k * H, 4) for k in range(1, nb + 1)] + [round(k * H + eps, 4) for k in range(1, nb + 1)] + [round(zt, 4)]))
    dzs = [d for d in dzs if not any(k * H < d < k * H + eps for k in range(1, nb + 1)) and d <= zt + 1e-9]
    rows = [(dz, ring(dz)) for dz in dzs]
    bm = bmesh.new()
    vb = bm.verts.new((0, HOLE_Y, RIM_H)); vt = bm.verts.new((0, HOLE_Y, RIM_H + rows[-1][0]))
    prev = None; n = len(phis)
    for dz, R in rows:
        cur = [bm.verts.new((R[i] * math.cos(p), HOLE_Y + R[i] * math.sin(p), RIM_H + dz)) for i, p in enumerate(phis)]
        if prev is None:
            for i in range(n):
                bm.faces.new((vb, cur[(i + 1) % n], cur[i]))
        else:
            for i in range(n):
                j = (i + 1) % n
                bm.faces.new((prev[i], prev[j], cur[j], cur[i]))
        prev = cur
    for i in range(n):
        bm.faces.new((prev[i], prev[(i + 1) % n], vt))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link("cut_quarry", bm)


def build_pot():
    top = RIM_H + PEAK_H + 10
    # 段の高さが方向ごとにずれるので、側面は高さ C_DZ ごとの輪切りで作る
    zs = list(np.arange(0.0, RIM_H + PEAK_H + 0.01, C_DZ)) + list(np.arange(RIM_H + PEAK_H + 1.0, top, 1.0)) + [top]
    pts = [(0, 0, 'c')] + [(1.0, float(z), 0) for z in zs] + [(0, top, 'c')]
    pot = revolve("Buko_pot", pts, lambda r, z, tag, t: outer_r(z, t), maxlen=100.0)

    peak = max(h for _, h in BUKO_SIL)
    # 両端は垂直に落とさず、端から PEAK_FOOT（横幅の割合）の範囲で縁の高さまでなめらかに下ろす（山頂の形は変えない）
    sil = []
    for i in range(241):
        x = -1 + 2 * i / 240
        h = interp(BUKO_SIL, x) / peak * PEAK_H
        u = min(1.0, (1 - abs(x)) / PEAK_FOOT)
        sil.append((x * PEAK_HALF_W, RIM_H + h * u * u * (3 - 2 * u)))
    sil = [p for p in sil if p[1] > RIM_H + 0.15]
    sil = [(sil[0][0] - 0.3, RIM_H)] + sil + [(sil[-1][0] + 0.3, RIM_H)]
    sky = [(-60, RIM_H)] + sil + [(60, RIM_H), (60, top + 5), (-60, top + 5)]
    cutters = [prism_xz("cut_sky", sky, -60, 60),
]
    # 採掘ベンチ（穴側の段）と、両端の斜面をまとめた1つの切り取り形
    cutters.append(quarry_cutter(top + 5))
    cutters.append(cavity_mesh("cut_hole", RIM_H + 1))
    # 水抜き穴（本体の頂点と重ならないよう少し回す）と底の十字溝
    cutters.append(cylinder("cut_drain", DRAIN_R, -1, FLOOR + 1, cy=HOLE_Y, seg=40, rot_deg=2.3))
    cutters.append(box("cut_groove_x", -60, 60, HOLE_Y - GROOVE_W / 2, HOLE_Y + GROOVE_W / 2, -1, GROOVE_D))
    cutters.append(box("cut_groove_y", -GROOVE_W / 2, GROOVE_W / 2, -60, 60, -1, GROOVE_D))
    cutters.append(text_cutter())
    boolean(pot, cutters)
    # ブーリアンで残った長さほぼ0の辺・つぶれた面を掃除（10µm 未満の誤差だけを直す）
    bm = bmesh.new(); bm.from_mesh(pot.data)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=0.01)
    # ブーリアンが残した、面のない辺・点（はぐれた線）を消す
    bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces], context='EDGES')
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_edges], context='VERTS')
    bm.to_mesh(pot.data); bm.free(); smooth(pot.data)
    return pot


def build_cavity():
    return cavity_mesh("Buko_cavity", RIM_H)


# ---------------------------------------------------------------- チェック
def verts_np(ob):
    co = np.empty(len(ob.data.vertices) * 3); ob.data.vertices.foreach_get("co", co)
    return co.reshape(-1, 3) + np.array(ob.location)


def mesh_volume(ob):
    bm = bmesh.new(); bm.from_mesh(ob.data)
    v = bm.calc_volume(signed=False); bm.free()
    return v


def fit_capsule(ob, undo_hem=False):
    """カプセル内側（回転楕円体）に対して、いちばん余裕が出る置き方とすき間を探す。
    undo_hem=True: 裾を広げた分を戻した形（v5 と同じ外形）で計算する"""
    P = verts_np(ob)
    if undo_hem:
        r = np.hypot(P[:, 0], P[:, 1]); z = P[:, 2]
        g = np.where(z < HEM_Z, HEM_GROW * np.clip(1 - z / HEM_Z, 0, 1) ** HEM_POW, 0.0)
        s = np.where(r > 1e-6, np.maximum(r - g, 0) / np.maximum(r, 1e-6), 1.0)
        P = P.copy(); P[:, 0] *= s; P[:, 1] *= s
    a, b = CAPSULE_INNER_D / 2, CAPSULE_INNER_H / 2

    def search(Q, oxs, oys, zs):
        best = (1e9, 0, 0, 0)
        for ox in oxs:
            for oy in oys:
                rr = ((Q[:, 0] - ox) ** 2 + (Q[:, 1] - oy) ** 2) / a ** 2
                m = (rr[None, :] + (Q[None, :, 2] - zs[:, None]) ** 2 / b ** 2).max(axis=1)
                i = int(m.argmin())
                if m[i] < best[0]:
                    best = (m[i], ox, oy, zs[i])
        return best

    Q = P[np.random.default_rng(0).choice(len(P), min(4000, len(P)), replace=False)]
    _, ox, oy, cz = search(Q, np.arange(-6, 6.01, 1.0), np.arange(-6, 6.01, 1.0),
                           np.linspace(P[:, 2].min(), P[:, 2].max(), 120))
    m, ox, oy, cz = search(P, np.arange(ox - 1, ox + 1.01, 0.25), np.arange(oy - 1, oy + 1.01, 0.25),
                           np.linspace(cz - 1.5, cz + 1.5, 31))
    # 最も近い頂点
    d = np.sqrt(((P[:, 0] - ox) ** 2 + (P[:, 1] - oy) ** 2) / a ** 2 + (P[:, 2] - cz) ** 2 / b ** 2)
    near = P[int(d.argmax())]
    return dict(center=[float(ox), float(oy), float(cz)], clearance_mm=float(a * (1 - math.sqrt(m))),
                closest_point=[round(float(c), 2) for c in near])


def wall_thickness(ob):
    """各面から内向きにレイを飛ばし、反対側の面までの距離＝その場所の肉厚"""
    me = ob.data
    n = len(me.polygons)
    nor = np.empty(n * 3); me.polygons.foreach_get("normal", nor); nor = nor.reshape(-1, 3)
    cen = np.empty(n * 3); me.polygons.foreach_get("center", cen); cen = cen.reshape(-1, 3)
    bvh = BVHTree.FromObject(ob, bpy.context.evaluated_depsgraph_get())
    res = []
    for c, nn in zip(cen, nor):
        nv = Vector(nn); o = Vector(c) - nv * 0.05; acc = 0.05
        for _ in range(4):
            hit = bvh.ray_cast(o, -nv, 80.0)
            if hit[0] is None:
                break
            if hit[3] < 0.1:   # 非平面の面での自己ヒットを読み飛ばす
                acc += hit[3] + 0.02; o = hit[0] - nv * 0.02; continue
            res.append((acc + hit[3], tuple(c))); break
    res.sort()
    th = np.array([r[0] for r in res])
    # 鋭い角（面どうしの角度が大きい辺）の近くの面は、角の形のせいで細く測れてしまう。
    # 角から SHARP_NEAR 以内の面は「角」、それ以外を「壁」として分けて判定する。
    SHARP_NEAR = WALL_MIN   # 角からこの距離以内は、形の上で壁厚より薄く測れてしまう
    bm = bmesh.new(); bm.from_mesh(me)
    samples = []
    for e in bm.edges:
        if e.is_manifold and e.calc_face_angle(0.0) > math.radians(40):
            a, b = e.verts[0].co, e.verts[1].co
            k = max(1, int((b - a).length / 0.25))
            samples += [a.lerp(b, i / k) for i in range(k + 1)]
    bm.free()
    from mathutils.kdtree import KDTree
    kd = KDTree(len(samples))
    for i, p in enumerate(samples):
        kd.insert(p, i)
    kd.balance()
    thin = [(t, p) for t, p in res if t < WALL_MIN]
    walls = [(t, p) for t, p in thin if kd.find(Vector(p))[2] > SHARP_NEAR]
    corners = [(t, p) for t, p in thin if kd.find(Vector(p))[2] <= SHARP_NEAR]
    th_wall = np.array([t for t, p in res if kd.find(Vector(p))[2] > SHARP_NEAR])
    fmt = lambda L: [(round(t, 2), [round(v, 1) for v in p]) for t, p in L[:6]]
    return dict(min_wall_mm=float(th_wall.min()), p1_mm=float(np.percentile(th, 1)),
                faces_checked=len(th), thin_wall_faces=len(walls), thin_corner_faces=len(corners),
                thin_walls=fmt(walls), thin_corners_examples=fmt(corners),
                corner_min_mm=float(min([t for t, _ in corners], default=0.0)),
                faces_below_min=len(walls))


def print_checks(ob):
    me = ob.data
    n = len(me.polygons)
    nor = np.empty(n * 3); me.polygons.foreach_get("normal", nor); nor = nor.reshape(-1, 3)
    cen = np.empty(n * 3); me.polygons.foreach_get("center", cen); cen = cen.reshape(-1, 3)
    area = np.empty(n); me.polygons.foreach_get("area", area)
    zmin = float(verts_np(ob)[:, 2].min())
    down = -nor[:, 2]
    notbed = cen[:, 2] > zmin + 0.05
    bridge = notbed & (down > 0.999)
    ang = np.degrees(np.arcsin(np.clip(down[notbed & ~bridge], -1, 1)))
    lim = math.sin(math.radians(90 - OVERHANG_MAX))
    bed = (~notbed) & (down > 0.999)
    bm = bmesh.new(); bm.from_mesh(me)
    nonman = sum(1 for e in bm.edges if not e.is_manifold)
    # 島（つながっていない部品）の数
    seen, shells = set(), 0
    for f in bm.faces:
        if f.index in seen: continue
        shells += 1
        stack = [f]
        while stack:
            g = stack.pop()
            if g.index in seen: continue
            seen.add(g.index)
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen: stack.append(h)
    bm.free()
    return dict(
        non_manifold_edges=nonman, shells=shells,
        max_overhang_deg=float(ang.max()), overhang_over_limit_mm2=float(area[notbed & ~bridge & (down > lim)].sum()),
        bridge_area_mm2=float(area[bridge].sum()),
        bed_contact_mm2=float(area[bed].sum()), bottom_z=zmin,
        material_ml=mesh_volume(ob) / 1000.0)


# ---------------------------------------------------------------- 見た目
def make_mat(name, color, rough=0.5, alpha=1.0):
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    nt.nodes.clear()
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(b.outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs[0])
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
    return m


def setup_render():
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 64
    scene.cycles.use_denoising = True
    scene.render.resolution_x = scene.render.resolution_y = 900
    w = bpy.data.worlds.new("W")
    nt = w.node_tree; nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")       # 照明用
    bg.inputs[0].default_value = (0.93, 0.93, 0.95, 1); bg.inputs[1].default_value = 0.45
    bgc = nt.nodes.new("ShaderNodeBackground")      # カメラに直接写る背景（明るめ）
    bgc.inputs[0].default_value = (0.78, 0.78, 0.79, 1); bgc.inputs[1].default_value = 1.0
    lp = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0])
    nt.links.new(bg.outputs[0], mix.inputs[1]); nt.links.new(bgc.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], nt.nodes.new("ShaderNodeOutputWorld").inputs[0])
    scene.world = w
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", 'SUN'))
    sun.data.energy = 4.5; sun.data.angle = math.radians(6)
    sun.rotation_euler = (math.radians(45), 0, math.radians(-50))
    scene.collection.objects.link(sun)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.data.lens = 50; cam.data.clip_start = 1; cam.data.clip_end = 10000
    scene.collection.objects.link(cam); scene.camera = cam
    bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=4000)
    ground = link("ground", bm)
    ground.data.materials.append(make_mat("ground", (0.62, 0.62, 0.63), 0.8))
    return cam, ground


def aim(cam, target, dist, elev, azim):
    e, a = math.radians(elev), math.radians(azim)
    cam.location = Vector(target) + Vector((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e))) * dist
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat('-Z', 'Y').to_euler()


def render(path):
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


# ================================================================ 実行
INNER = inner_profile()
print("INNER R floor %.2f-%.2f, mid %.2f-%.2f" % (INNER[2][0].min(), INNER[2][0].max(),
      INNER[2][len(INNER[0]) // 2].min(), INNER[2][len(INNER[0]) // 2].max()), flush=True)
pot = build_pot()
cav = build_cavity()
capacity_ml = mesh_volume(cav) / 1000.0
bpy.data.objects.remove(cav)

fit = fit_capsule(pot, undo_hem=True)
fit_raw = fit_capsule(pot)
wall = wall_thickness(pot)
chk = print_checks(pot)
soil_max_ml = capacity_ml / SOIL_EXPANSION
soil_d = 2 * HOLE_R - 3.0
soil_h = soil_max_ml * 1000 / (math.pi * (soil_d / 2) ** 2)
P = verts_np(pot)
size = [round(float(P[:, i].max() - P[:, i].min()), 1) for i in range(3)]

report = dict(
    size_mm=dict(x_east_west=size[0], y_north_south=size[1], z_height=size[2]),
    capacity_ml=round(capacity_ml, 1),
    soil=dict(expansion=SOIL_EXPANSION, max_compressed_ml=round(soil_max_ml, 1),
              example_puck=f"φ{soil_d:.0f}mm × 高さ{soil_h:.0f}mm 以下"),
    capsule=dict(inner_d=CAPSULE_INNER_D, inner_h=CAPSULE_INNER_H, **fit,
                 note="裾を広げる前の外形（v5 と同じ）で計算。裾は実物で底に片側2.5mmの余裕を確認し、そのうち HEM_GROW だけ使う",
                 hem_grow_mm=HEM_GROW, measured_bottom_room_mm_per_side=2.5,
                 clearance_with_hem_assumed_capsule_mm=round(fit_raw["clearance_mm"], 2),
                 ok=fit["clearance_mm"] >= CAPSULE_CLEARANCE_MIN and HEM_GROW <= 2.5 - CAPSULE_CLEARANCE_MIN),
    wall=dict(**wall, required=WALL_MIN, ok=wall["faces_below_min"] == 0),
    manifold=dict(non_manifold_edges=chk["non_manifold_edges"], shells=chk["shells"],
                  ok=chk["non_manifold_edges"] == 0 and chk["shells"] == 1),
    overhang=dict(max_deg=round(chk["max_overhang_deg"], 2), over_limit_mm2=round(chk["overhang_over_limit_mm2"], 2),
                  bridge_mm2=round(chk["bridge_area_mm2"], 1), limit_deg=OVERHANG_MAX,
                  ok=chk["overhang_over_limit_mm2"] < 1.0),
    bottom=dict(z=round(chk["bottom_z"], 4), bed_contact_mm2=round(chk["bed_contact_mm2"], 1),
                ok=abs(chk["bottom_z"]) < 1e-3 and chk["bed_contact_mm2"] > 500),
    material=dict(solid_ml=round(chk["material_ml"], 1),
                  weight_g_if_100pct_PLA=round(chk["material_ml"] * PLA_DENSITY, 1)),
)
report["all_ok"] = all(report[k]["ok"] for k in ("capsule", "wall", "manifold", "overhang", "bottom"))
print("REPORT", json.dumps(report, ensure_ascii=False))
with open(os.path.join(OUT, "check_report.json"), "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)

# ---------------- STL / 3MF 書き出し
# 多角形の面は、書き出す前にこちらで三角形に分ける（STL 書き出しの自動分割だと、
# 文字のまわりの細長い面で同じ辺を2組の三角形が共有してしまうことがあるため）
tri = pot.copy(); tri.data = pot.data.copy(); tri.name = "Buko_pot_tri"; scene.collection.objects.link(tri)
bm = bmesh.new(); bm.from_mesh(tri.data)
bmesh.ops.triangulate(bm, faces=bm.faces, quad_method='BEAUTY', ngon_method='BEAUTY')
# 三角形に分けたあとに残る 10µm 未満の細い三角形をつぶす（印刷には関係しない大きさ）
bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=0.01)
bmesh.ops.triangulate(bm, faces=bm.faces, quad_method='BEAUTY', ngon_method='BEAUTY')
# つぶれた面どうしが同じ3頂点で重なって残ることがある（向きが逆の2枚＝厚み0の膜）→ 両方消す
seen = {}
for f in list(bm.faces):
    seen.setdefault(frozenset(v.index for v in f.verts), []).append(f)
dup = [fs for fs in seen.values() if len(fs) > 1]
for fs in dup:
    bmesh.ops.delete(bm, geom=fs if len(fs) % 2 == 0 else fs[1:], context='FACES_ONLY')
bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces], context='EDGES')
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_edges], context='VERTS')
print("TRI duplicate face groups removed", len(dup))
print("TRI nonmanifold", sum(1 for e in bm.edges if not e.is_manifold))
bm.to_mesh(tri.data); bm.free()
for o in scene.objects: o.select_set(False)
tri.select_set(True); bpy.context.view_layer.objects.active = tri
bpy.ops.wm.stl_export(filepath=os.path.join(OUT, "gacha_pot_buko_v7.stl"), export_selected_objects=True,
                      global_scale=1.0, use_scene_unit=False, ascii_format=False, apply_modifiers=True)

# 書き出した STL を読み込み直して確認
bpy.ops.wm.stl_import(filepath=os.path.join(OUT, "gacha_pot_buko_v7.stl"))
stl_ob = bpy.context.selected_objects[0]
bm = bmesh.new(); bm.from_mesh(stl_ob.data)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
Ps = np.array([v.co[:] for v in bm.verts])
report["stl_check"] = dict(
    triangles=len(bm.faces),
    non_manifold_edges=sum(1 for e in bm.edges if not e.is_manifold),
    size_mm=[round(float(Ps[:, i].max() - Ps[:, i].min()), 1) for i in range(3)],
    volume_ml=round(bm.calc_volume(signed=False) / 1000.0, 1))
report["stl_check"]["ok"] = (report["stl_check"]["non_manifold_edges"] == 0
                             and report["stl_check"]["size_mm"] == size)
report["all_ok"] = report["all_ok"] and report["stl_check"]["ok"]
bm.free(); bpy.data.objects.remove(stl_ob)
print("STL", json.dumps(report["stl_check"]))


def write_3mf(fn, ob, name, color):
    """三角形メッシュ1つを 3MF（単位 mm）で書き出し、読み直して三角形の数を確かめる"""
    import zipfile, xml.etree.ElementTree as ET
    me = ob.data
    vs = "".join(f'<vertex x="{v.co.x:.4f}" y="{v.co.y:.4f}" z="{v.co.z:.4f}"/>' for v in me.vertices)
    ts = "".join(f'<triangle v1="{p.vertices[0]}" v2="{p.vertices[1]}" v3="{p.vertices[2]}"/>' for p in me.polygons)
    model = ('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="ja-JP" '
             'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><resources>'
             f'<basematerials id="1"><base name="{name}" displaycolor="{color}"/></basematerials>'
             f'<object id="2" type="model" name="{name}" pid="1" pindex="0"><mesh><vertices>{vs}</vertices>'
             f'<triangles>{ts}</triangles></mesh></object></resources><build><item objectid="2"/></build></model>')
    with zipfile.ZipFile(os.path.join(OUT, fn), "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        z.writestr("3D/3dmodel.model", model)
    with zipfile.ZipFile(os.path.join(OUT, fn)) as z:
        root = ET.fromstring(z.read("3D/3dmodel.model"))
    ns = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"
    got = len(root.findall(f".//{ns}triangle"))
    return dict(file=fn, triangles=got, ok=got == len(me.polygons) and all(len(p.vertices) == 3 for p in me.polygons))


report["3mf_check"] = write_3mf("gacha_pot_buko_v7.3mf", tri, "buko_v7", "#E4E2DA")
report["all_ok"] = report["all_ok"] and report["3mf_check"]["ok"]
print("3MF", json.dumps(report["3mf_check"]))
bpy.data.objects.remove(tri)
with open(os.path.join(OUT, "check_report.json"), "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)
with open(os.path.join(OUT, "check_report.json"), "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)

if os.environ.get("CLOSEUP"):
    print("ALL_OK" if report["all_ok"] else "CHECK_FAILED", flush=True)
    cam, ground = setup_render()
    pot.data.materials.append(make_mat("limestone", (0.86, 0.86, 0.82), 0.45))
    scene.render.resolution_x, scene.render.resolution_y = 800, 700
    for nm, tg, d, el, az in [("c1_front_up", (0, 2, RIM_H + 4), 120, 30, -95),
                              ("c5_end_e", (-19, 1, RIM_H + 1.5), 48, 28, -115),
                              ("c6_end_w", (19, 1, RIM_H + 1.5), 48, 28, -65),
                              ("c7_e_inside", (-16, 4, RIM_H + 2), 50, 40, -40),
                              ("c8_w_inside", (16, 4, RIM_H + 2), 50, 40, -140),
                              ("d1_w_corner", (17, 0, RIM_H + 0.5), 22, 30, -110),
                              ("d2_w_corner_top", (17.5, 1, RIM_H), 22, 70, -100),
                              ("d3_e_corner", (-17, 0, RIM_H + 0.5), 22, 30, -70)]:
        aim(cam, tg, d, el, az); render(os.path.join(PREV, f"{os.environ.get('TAG', 'x')}_{nm}.png"))
    sys.exit(0)
if os.environ.get("NORENDER"):
    print("ALL_OK" if report["all_ok"] else "CHECK_FAILED"); sys.exit(0)
# ---------------- プレビュー
cam, ground = setup_render()
potmat = make_mat("limestone", (0.86, 0.86, 0.82), 0.45)
pot.data.materials.append(potmat)
soilmat = make_mat("soil", (0.30, 0.18, 0.10), 0.9)
soil = cylinder("soil_example", soil_d / 2, FLOOR, FLOOR + soil_h, cy=HOLE_Y, seg=64)
soil.data.materials.append(soilmat)
soil.hide_render = True
cz = size[2] * 0.45

aim(cam, (0, 0, cz), 150, 22, -78); render(os.path.join(PREV, "01_oblique.png"))
aim(cam, (0, 0, cz), 160, 6, -90);  render(os.path.join(PREV, "02_front_north.png"))
aim(cam, (0, 0, cz), 150, 28, 115); render(os.path.join(PREV, "03_back.png"))
aim(cam, (0, 0, 0), 150, 89.9, -90); render(os.path.join(PREV, "04_top.png"))

# 断面（X>0 を切り落として、中の土の入り方を見る）
sec = pot.copy(); sec.data = pot.data.copy(); scene.collection.objects.link(sec)
soil_sec = soil.copy(); soil_sec.data = soil.data.copy(); scene.collection.objects.link(soil_sec)
boolean(sec, [box("cut_sec", 0, 80, -80, 80, -5, 80)])
boolean(soil_sec, [box("cut_sec2", 0, 80, -80, 80, -5, 80)])
pot.hide_render = True; sec.hide_render = False; soil_sec.hide_render = False
aim(cam, (0, 0, cz), 150, 15, 0); render(os.path.join(PREV, "05_section.png"))
sec.hide_render = True; soil_sec.hide_render = True; pot.hide_render = False

# カプセル（透明な球）に入れた状態
c = fit["center"]
bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=96, v_segments=48, radius=CAPSULE_OUTER_D / 2)
capsule = link("capsule", bm)
for f in capsule.data.polygons: f.use_smooth = True
capsule.location = c
capsule.data.materials.append(make_mat("capsule", (1, 1, 1), 0.05, alpha=0.13))
bm = bmesh.new()
bmesh.ops.create_cone(bm, cap_ends=False, segments=96, radius1=CAPSULE_OUTER_D / 2 + 0.3,
                      radius2=CAPSULE_OUTER_D / 2 + 0.3, depth=1.2)
seam = link("capsule_seam", bm); seam.location = c
seam.data.materials.append(make_mat("seam", (0.35, 0.35, 0.38), 0.4))
soil.hide_render = False
ground.location.z = c[2] - CAPSULE_OUTER_D / 2
aim(cam, c, 190, 22, -78); render(os.path.join(PREV, "06_in_capsule.png"))
ground.location.z = 0

# まとめ画像（3×2）
names = ["01_oblique", "02_front_north", "03_back", "04_top", "05_section", "06_in_capsule"]
tiles = []
for nm in names:
    im = bpy.data.images.load(os.path.join(PREV, nm + ".png"))
    w, h = im.size
    tiles.append(np.array(im.pixels[:]).reshape(h, w, 4))
rows = [np.concatenate(tiles[i:i + 3], axis=1) for i in (0, 3)]
sheet = np.concatenate(rows[::-1], axis=0)
out = bpy.data.images.new("sheet", sheet.shape[1], sheet.shape[0])
out.pixels = sheet.ravel()
out.filepath_raw = os.path.join(PREV, "00_overview.png"); out.file_format = 'PNG'; out.save()

# ---------------- .blend 保存（カプセル・断面用の物は非表示で残す）
for o in (capsule, seam, soil):
    o.hide_set(True)
bpy.data.objects.remove(sec); bpy.data.objects.remove(soil_sec)
scene.render.filepath = "//"   # PC のフォルダ名を .blend に残さない
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "gacha_pot_buko_v7.blend"))
if os.path.exists(os.path.join(OUT, "gacha_pot_buko_v7.blend1")):
    os.remove(os.path.join(OUT, "gacha_pot_buko_v7.blend1"))
print("ALL_OK" if report["all_ok"] else "CHECK_FAILED")
print("DONE")
