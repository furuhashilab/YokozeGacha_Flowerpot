# =====================================================================
# 育てるガチャ 植木鉢「武甲山」第二案 — 等高線模型＋白い採掘面
#
# 実行:
#   blender -b --python gacha_pot_buko_v2.py                 # 出力先 = このファイルと同じフォルダ
#   blender -b --python gacha_pot_buko_v2.py -- <出力フォルダ>
#   blender -b --python gacha_pot_buko_v2.py -- <出力フォルダ> --plan   # 計画（寸法・穴・容量）だけ表示
#   blender -b --python gacha_pot_buko_v2.py -- <出力フォルダ> --norender  # 画像を作らない
#
# 形のしくみ:
#   - 山の本体（緑）: 国土地理院の標高データ(buko_terrain.json)を 100m ごとの等高線で段にした等高線模型。
#                     縮尺 1/7.5万、高さ方向は EXAG 倍に強調。下に「町の地面」の台座。
#   - 採掘面（白）: 山頂のすぐ北の斜面に、まっすぐなベンチ（段）を刻んだ三角形の部分。
#                   別パーツとして本体の上からはめ込む（1色で出すときは一体版の STL を使う）。
#   - 植える穴: 山頂の南（小持山へ続く尾根の上）に口を開け、山の中を 42° 以下で下に広げた「つぼ」にする。
#               町（北）から見ると山頂の後ろから植物が育つ。底に水抜き穴＋十字の溝。
# 座標: X=東, Y=北, Z=上, 単位 mm。山頂の真上が X=Y=0。
# =====================================================================
import bpy, bmesh, math, os, sys, json, zipfile
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

# ===================== パラメータ =====================
# --- カプセル ---
CAPSULE_OUTER_D = 75.0
CAPSULE_INNER_D = 70.0       # 【要実測・仮】
CAPSULE_INNER_H = 70.0       # 【要実測・仮】
CAPSULE_CLEARANCE_MIN = 1.0
SOIL_EXPANSION = 3.0         # 圧縮土の膨張倍率（体積）

# --- 縮尺 ---
M_PER_MM = 75.0              # 水平: 1mm = 75m（1/7.5万）
EXAG = 2.25                  # 高さの強調倍率（100m の等高線 = 3mm の段）
BASE_ELEV = 300.0            # この標高を台座の上面にする（横瀬の町 ≒ 300m）
PLINTH = 14.0                # 台座（町の地面）の厚さ。厚いほど土が入るが背が高くなる
CONTOUR_M = 100.0            # 等高線の間隔 (m)
SMOOTH_CELLS = 3.0           # 標高データをならす（格子20mの何個分）。大きいほど等高線がなめらか

# --- 切り出す範囲（楕円。外側に向けて台座の高さへなだらかに下げる） ---
CROP_A_MM = 25.0             # 東西の半径
CROP_B_MM = 29.0             # 南北の半径
CROP_CY_MM = -9.0            # 楕円の中心（山頂から南へ）
CROP_FLAT = 0.70             # この割合より内側は地形そのまま
OPEN_R = 0.9                 # これより細い（幅 2×OPEN_R 未満の）尾根・すき間は消す
CUT_OVERLAP = 0.3            # 穴・採掘面の切り口で、段をこれだけ食い込ませてから正確に切る
MIN_ISLAND_MM2 = 4.0         # これより小さい等高線の島は捨てる
SIMPLIFY_MM = 0.03           # 等高線の簡略化の許容誤差

# --- 採掘面（北面・白） ---
Q_APEX_MM = 0.8              # 三角形の頂点（山頂から北へ）
Q_HALF_DEG = 40.0            # 三角形の開き（片側）
Q_TOP_ELEV = 1250.0          # 一番上のベンチの標高
Q_FLOOR_ELEV = 600.0         # 白パーツはこの等高線の段の上に乗る
BENCH_M = 50.0               # ベンチ1段の高さ（m）→ 1.5mm
BENCH_W = 1.2                # ベンチの奥行き (mm)
Q_MIN_T = 1.6                # 白パーツのいちばん薄いところ
INLAY_GAP = 0.2              # はめ込みのすき間（片側）

# --- 植える穴 ---
HOLE_R = 11.0                # 口の半径（φ22）
WALL = 2.0                   # 穴・つぼと外側の間の最低の厚み
WALL_MARGIN = 0.25           # 上の厚みの計算の余裕
FLOOR = 3.5                  # 底の厚み
SUMMIT_KEEP_MM = 3.0         # 穴の外壁と山頂の間に最低これだけ残す
CAVE_SLOPE = 0.9             # つぼを下へ広げる割合（0.9 → 壁の傾き 42°、サポート不要）
CAVE_DZ = 0.25
DRAIN_R = 2.5
GROOVE_W, GROOVE_D = 3.0, 1.4

# --- 印刷チェック ---
WALL_MIN = 1.5
OVERHANG_MAX = 45.0
PLA_DENSITY = 1.24
# =====================================================

HERE = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
PLAN_ONLY = "--plan" in argv
NO_RENDER = "--norender" in argv
argv = [a for a in argv if not a.startswith("--")]
OUT = os.path.abspath(argv[0]) if argv else HERE
PREV = os.path.join(OUT, "previews")
os.makedirs(PREV, exist_ok=True)
ZPM = EXAG / M_PER_MM                     # mm / m（高さ）


def z_of(elev):
    return PLINTH + (elev - BASE_ELEV) * ZPM


def quit_():
    bpy.ops.wm.quit_blender()
    sys.exit(0)


# ================================================================ 地形（ラスタ）
T = json.load(open(os.path.join(HERE, "buko_terrain.json"), encoding="utf-8"))
G = np.array(T["grid"], dtype=float)
STEP = T["step_m"]; HALF = T["half_m"]
n = G.shape[0]
CELL = STEP / M_PER_MM                                   # 1マスの大きさ (mm)
coords = np.arange(n) * STEP - HALF                      # m


def blur(A, s):
    k = np.arange(-3, 4); ker = np.exp(-0.5 * (k / s) ** 2); ker /= ker.sum()
    A = np.apply_along_axis(lambda v: np.convolve(np.pad(v, 3, mode='edge'), ker, 'valid'), 0, A)
    return np.apply_along_axis(lambda v: np.convolve(np.pad(v, 3, mode='edge'), ker, 'valid'), 1, A)


if SMOOTH_CELLS > 0:
    G = blur(G, SMOOTH_CELLS)
XM, YM = np.meshgrid(coords / M_PER_MM, coords / M_PER_MM)   # mm。G[j, i] ↔ (XM[j,i], YM[j,i])
q = np.sqrt((XM / CROP_A_MM) ** 2 + ((YM - CROP_CY_MM) / CROP_B_MM) ** 2)
t = np.clip((q - CROP_FLAT) / (1 - CROP_FLAT), 0, 1)
w = 1 - t * t * (3 - 2 * t)
H = BASE_ELEV + np.maximum(0.0, G - BASE_ELEV) * w      # 切り出した地形（m）
INSIDE = q < 1
LEVELS = [BASE_ELEV + CONTOUR_M * k for k in range(1, 30) if BASE_ELEV + CONTOUR_M * k <= H[INSIDE].max()]
RAW = {L: (H >= L) & INSIDE for L in LEVELS}


def disk_offsets(rmm):
    r = int(math.ceil(rmm / CELL))
    return [(dj, di) for dj in range(-r, r + 1) for di in range(-r, r + 1) if (di * di + dj * dj) * CELL * CELL <= rmm * rmm]


_OPEN = disk_offsets(OPEN_R)


def morph(m, offs, op):
    out = m.copy(); pad = 12
    P = np.pad(m, pad, constant_values=False)
    for dj, di in offs:
        s = P[pad + dj:pad + dj + m.shape[0], pad + di:pad + di + m.shape[1]]
        out = (out & s) if op == 'erode' else (out | s)
    return out


def opening(m):
    return morph(morph(m, _OPEN, 'erode'), _OPEN, 'dilate')


def zmap(masks):
    Z = np.where(INSIDE, PLINTH, 0.0)
    for L in LEVELS:
        if L in masks:
            Z = np.where(masks[L], z_of(L), Z)
    return Z


def sample(Z, x, y):
    i = np.clip(np.rint((np.asarray(x) * M_PER_MM + HALF) / STEP).astype(int), 0, n - 1)
    j = np.clip(np.rint((np.asarray(y) * M_PER_MM + HALF) / STEP).astype(int), 0, n - 1)
    return Z[j, i]


# ---------------------------------------------------------------- 植える穴の位置（縁がいちばん高い所）
Z0 = zmap({L: opening(m) for L, m in RAW.items()})
cxs, cys = np.meshgrid(np.arange(-14, 14.01, 0.5), np.arange(-28, 0.01, 0.5))
cxs, cys = cxs.ravel(), cys.ravel()
keep = np.hypot(cxs, cys) >= HOLE_R + WALL + SUMMIT_KEEP_MM
cxs, cys = cxs[keep], cys[keep]
ang = np.linspace(0, 2 * math.pi, 120, endpoint=False)
rr = np.repeat([HOLE_R + 0.3, HOLE_R + WALL / 2, HOLE_R + WALL], len(ang))
aa = np.tile(ang, 3)
rim = sample(Z0, cxs[:, None] + rr * np.cos(aa), cys[:, None] + rr * np.sin(aa)).min(axis=1)
order = np.lexsort((np.hypot(cxs, cys), -rim))
SOIL_Z = float(rim[order[0]]); HOLE_X = float(cxs[order[0]]); HOLE_Y = float(cys[order[0]])

# ---------------------------------------------------------------- 採掘面（三角形とベンチ）
Q_FLOOR = z_of(Q_FLOOR_ELEV)
Q_TOP = z_of(Q_TOP_ELEV)
BENCH_H = BENCH_M * ZPM
BENCH_N = int((Q_TOP - Q_FLOOR - Q_MIN_T) // BENCH_H) + 1
Q_Y0 = Q_APEX_MM
Q_Y1 = Q_Y0 + BENCH_N * BENCH_W
Q_HW = (Q_Y1 - Q_Y0) * math.tan(math.radians(Q_HALF_DEG))
TRI = [(0.0, Q_Y0), (Q_HW, Q_Y1), (-Q_HW, Q_Y1)]       # 反時計回り


def tri_inset(d):
    """三角形を d だけ内側へ（d<0 で外側へ）ずらした三角形"""
    (x0, y0), (x1, y1), (x2, y2) = TRI
    lines = []
    for (ax, ay), (bx, by) in ((TRI[0], TRI[1]), (TRI[1], TRI[2]), (TRI[2], TRI[0])):
        ex, ey = bx - ax, by - ay; L = math.hypot(ex, ey)
        nx, ny = -ey / L, ex / L                         # 内向き
        lines.append((ax + nx * d, ay + ny * d, ex, ey))
    pts = []
    for k in range(3):
        a = lines[k - 1]; b = lines[k]
        det = a[2] * (-b[3]) - a[3] * (-b[2])
        s = ((b[0] - a[0]) * (-b[3]) - (b[1] - a[1]) * (-b[2])) / det
        pts.append((a[0] + a[2] * s, a[1] + a[3] * s))
    return pts


def tri_mask(d):
    m = np.ones_like(INSIDE)
    for (ax, ay), (bx, by) in ((TRI[0], TRI[1]), (TRI[1], TRI[2]), (TRI[2], TRI[0])):
        ex, ey = bx - ax, by - ay; L = math.hypot(ex, ey)
        m &= ((ex * (YM - ay) - ey * (XM - ax)) / L) >= d
    return m


DISK = np.hypot(XM - HOLE_X, YM - HOLE_Y) <= HOLE_R
DISK_E = np.hypot(XM - HOLE_X, YM - HOLE_Y) <= HOLE_R - CUT_OVERLAP
TRI_E = tri_mask(CUT_OVERLAP)
TRI_G = tri_mask(-CUT_OVERLAP)

GREEN = {}
WHITE = {}
for L in LEVELS:
    cut = DISK_E | (TRI_E if L > Q_FLOOR_ELEV else False)
    GREEN[L] = opening(RAW[L] & ~cut)
    if L > Q_FLOOR_ELEV:
        WHITE[L] = opening(RAW[L] & TRI_G)
ZG = zmap(GREEN)                                         # 緑の本体の上面（採掘面のくぼみ込み）

# ---------------------------------------------------------------- つぼ（山の中を下へ広げた穴）
_bcache = {}


def allowed_boundary(z):
    """高さ z で、外側から WALL 以上離せる場所の境目のマス（の座標）"""
    vals = sorted(set(np.unique(ZG).tolist()))
    thr = next((v for v in vals if v >= z + WALL + WALL_MARGIN), 1e9)
    if thr not in _bcache:
        ok = (ZG >= thr) | DISK
        P = np.pad(ok, 1, constant_values=False)
        inner = P[:-2, 1:-1] & P[2:, 1:-1] & P[1:-1, :-2] & P[1:-1, 2:]
        b = ok & ~inner
        _bcache[thr] = np.stack([XM[b], YM[b]], 1)
    return _bcache[thr]


def cave_profile():
    prof = [(SOIL_Z, HOLE_X, HOLE_Y, HOLE_R)]
    c = np.array([HOLE_X, HOLE_Y]); r = HOLE_R; z = SOIL_Z
    moves = [np.zeros(2)] + [np.array([math.cos(a), math.sin(a)]) * s
                             for s in (0.08, 0.16) for a in np.linspace(0, 2 * math.pi, 16, endpoint=False)]
    while z > FLOOR + 1e-6:
        z2 = max(FLOOR, z - CAVE_DZ)
        B = allowed_boundary(z)                          # 上側の高さで判定（厳しい側）
        best = None
        for mv in moves:
            c2 = c + mv
            rmax = r + CAVE_SLOPE * (z - z2) - np.hypot(*mv)
            d = np.sqrt(((B - c2) ** 2).sum(1)).min() - CELL / 2 - WALL - WALL_MARGIN
            r2 = min(rmax, d)
            if r2 + 1e-9 < HOLE_R + math.hypot(c2[0] - HOLE_X, c2[1] - HOLE_Y):
                continue                                 # 口の真下は必ず含む
            if best is None or r2 > best[0] + 1e-9:
                best = (r2, c2)
        if best is not None:
            r, c = best
        z = z2
        prof.append((z, float(c[0]), float(c[1]), float(r)))
    return prof[::-1]                                    # 下から上へ


CAVE = cave_profile()
cap_plan = sum(math.pi * ((a[3] + b[3]) / 2) ** 2 * (b[0] - a[0]) for a, b in zip(CAVE, CAVE[1:])) / 1000
print("PLAN", json.dumps(dict(
    scale=f"1/{int(M_PER_MM * 1000)}", exag=EXAG, levels=len(LEVELS), top_z=round(float(ZG.max()), 2),
    hole=dict(x=HOLE_X, y=HOLE_Y, r=HOLE_R, soil_level_z=round(SOIL_Z, 2),
              straight_ml=round(math.pi * HOLE_R ** 2 * (SOIL_Z - FLOOR) / 1000, 1),
              cave_ml=round(cap_plan, 1), cave_bottom=[round(v, 2) for v in CAVE[0]]),
    quarry=dict(floor_z=round(Q_FLOOR, 2), top_z=round(Q_TOP, 2), benches=BENCH_N,
                y=[Q_Y0, round(Q_Y1, 2)], half_w=round(Q_HW, 2)))))
if PLAN_ONLY:
    quit_()


# ================================================================ メッシュ
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 0.001
scene.unit_settings.length_unit = 'MILLIMETERS'


def link(name, bm):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); scene.collection.objects.link(ob)
    return ob


def flat(ob):
    for p in ob.data.polygons:
        p.use_smooth = False


def marching_squares(F, level):
    """格子 F の等高線を閉じたループ（mm 座標）のリストで返す"""
    P = np.full((F.shape[0] + 2, F.shape[1] + 2), level - 1e3)
    P[1:-1, 1:-1] = F
    nj, ni = P.shape
    up = P >= level

    def pt(key):
        kind, i, j = key
        if kind == 'h':
            a, b = P[j, i], P[j, i + 1]; s = (level - a) / (b - a)
            return ((i + s - 1) * STEP - HALF, (j - 1) * STEP - HALF)
        a, b = P[j, i], P[j + 1, i]; s = (level - a) / (b - a)
        return ((i - 1) * STEP - HALF, (j + s - 1) * STEP - HALF)
    adj = {}

    def lk(a, b):
        adj.setdefault(a, []).append(b); adj.setdefault(b, []).append(a)
    cases = np.zeros((nj - 1, ni - 1), dtype=int)
    cases += up[:-1, :-1] * 1 + up[:-1, 1:] * 2 + up[1:, 1:] * 4 + up[1:, :-1] * 8
    for j, i in zip(*np.nonzero((cases > 0) & (cases < 15))):
        c = cases[j, i]
        e0, e1, e2, e3 = ('h', i, j), ('v', i + 1, j), ('h', i, j + 1), ('v', i, j)
        center = P[j:j + 2, i:i + 2].mean() >= level
        table = {1: [(e3, e0)], 2: [(e0, e1)], 3: [(e3, e1)], 4: [(e1, e2)],
                 5: [(e3, e2), (e0, e1)] if center else [(e3, e0), (e1, e2)],
                 6: [(e0, e2)], 7: [(e3, e2)], 8: [(e2, e3)], 9: [(e0, e2)],
                 10: [(e0, e3), (e1, e2)] if center else [(e0, e1), (e2, e3)],
                 11: [(e1, e2)], 12: [(e1, e3)], 13: [(e0, e1)], 14: [(e3, e0)]}
        for a, b in table[c]:
            lk(a, b)
    loops, seen = [], set()
    for start in adj:
        if start in seen: continue
        loop = [start]; seen.add(start); prev, cur = None, start
        while True:
            nxt = [k for k in adj[cur] if k != prev and (k not in seen or (k == start and len(loop) > 2))]
            if not nxt or nxt[0] == start: break
            prev, cur = cur, nxt[0]; loop.append(cur); seen.add(cur)
        if len(loop) >= 4:
            loops.append([(x / M_PER_MM, y / M_PER_MM) for x, y in (pt(k) for k in loop)])
    return loops


def poly_area(L):
    a = 0.0
    for (x0, y0), (x1, y1) in zip(L, L[1:] + L[:1]):
        a += x0 * y1 - x1 * y0
    return a / 2


def rdp(pts, eps):
    if len(pts) < 3: return pts
    a, b = np.array(pts[0]), np.array(pts[-1])
    ab = b - a; nrm = np.hypot(*ab)
    P = np.array(pts)
    d = np.abs(ab[0] * (P[:, 1] - a[1]) - ab[1] * (P[:, 0] - a[0])) / nrm if nrm > 1e-12 else np.hypot(*(P - a).T)
    k = int(d.argmax())
    if d[k] > eps:
        return rdp(pts[:k + 1], eps)[:-1] + rdp(pts[k:], eps)
    return [pts[0], pts[-1]]


def simplify_loop(L, eps):
    k = len(L) // 2
    out = rdp(L[:k + 1], eps)[:-1] + rdp(L[k:] + [L[0]], eps)[:-1]
    return out if len(out) >= 3 else L


def bilinear(F, x, y):
    i = (x * M_PER_MM + HALF) / STEP; j = (y * M_PER_MM + HALF) / STEP
    i0, j0 = int(np.floor(i)), int(np.floor(j))
    if i0 < 0 or j0 < 0 or i0 >= n - 1 or j0 >= n - 1:
        return 0.0
    fx, fy = i - i0, j - j0
    return (F[j0, i0] * (1 - fx) * (1 - fy) + F[j0, i0 + 1] * fx * (1 - fy)
            + F[j0 + 1, i0] * (1 - fx) * fy + F[j0 + 1, i0 + 1] * fx * fy)


def mask_loops(mask, level=0.5):
    """2値マスクをぼかして等高線を取り、(外周, 穴) に分ける"""
    F = blur(mask.astype(float), 1.2)
    outer, holes = [], []
    for L in marching_squares(F, level):
        L = simplify_loop(L, SIMPLIFY_MM)
        A = poly_area(L)
        if abs(A) < MIN_ISLAND_MM2:
            continue
        votes = 0
        for k in range(0, len(L), max(1, len(L) // 7)):
            (x0, y0), (x1, y1) = L[k], L[(k + 1) % len(L)]
            ex, ey = x1 - x0, y1 - y0; ln = math.hypot(ex, ey) or 1
            mx, my = (x0 + x1) / 2 - ey / ln * 0.05, (y0 + y1) / 2 + ex / ln * 0.05   # 左側
            votes += 1 if bilinear(F, mx, my) > level else -1
        left_in = votes > 0
        if (A > 0) == left_in:
            outer.append(L if A > 0 else L[::-1])
        else:
            holes.append(L if A > 0 else L[::-1])
    return outer, holes


def prisms(name, loops, z0, z1):
    bm = bmesh.new()
    for L in loops:
        b = [bm.verts.new((x, y, z0)) for x, y in L]
        tp = [bm.verts.new((x, y, z1)) for x, y in L]
        bm.faces.new(b[::-1]); bm.faces.new(tp)
        for i in range(len(L)):
            j = (i + 1) % len(L)
            bm.faces.new((b[i], b[j], tp[j], tp[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link(name, bm)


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


def prism_yz(name, poly, x0, x1):
    """YZ 平面の多角形を X 方向に押し出した立体"""
    bm = bmesh.new()
    a = [bm.verts.new((x0, y, z)) for y, z in poly]
    b = [bm.verts.new((x1, y, z)) for y, z in poly]
    bm.faces.new(a); bm.faces.new(list(reversed(b)))
    for i in range(len(poly)):
        j = (i + 1) % len(poly)
        bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link(name, bm)


def loft(name, rings, seg=128, rot_deg=1.7):
    """rings=[(z, cx, cy, r)] を下から順につないだ、ふたのある立体"""
    th = [2 * math.pi * k / seg + math.radians(rot_deg) for k in range(seg)]
    bm = bmesh.new()
    rows = [[bm.verts.new((cx + r * math.cos(a), cy + r * math.sin(a), z)) for a in th] for z, cx, cy, r in rings]
    bm.faces.new(rows[0][::-1]); bm.faces.new(rows[-1])
    for A, B in zip(rows, rows[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((A[i], A[j], B[j], B[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link(name, bm)


def boolean(ob, cutters, op='DIFFERENCE', keep=False):
    for c in cutters:
        mod = ob.modifiers.new("b", 'BOOLEAN')
        mod.operation = op; mod.object = c; mod.solver = 'EXACT'
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        ob.modifiers.remove(mod)
        old = ob.data; ob.data = me; bpy.data.meshes.remove(old)
        if not keep:
            bpy.data.objects.remove(c)
    flat(ob)


def dup(ob, name):
    o = ob.copy(); o.data = ob.data.copy(); o.name = name; scene.collection.objects.link(o)
    return o


# ---------------------------------------------------------------- 組み立て
TOP = float(ZG.max()) + 5
plinth_loop = [(CROP_A_MM * math.cos(a), CROP_CY_MM + CROP_B_MM * math.sin(a))
               for a in np.linspace(0, 2 * math.pi, 256, endpoint=False)]


def build_terrain(name, masks):
    """台座＋等高線の段（masks[L] の形）を重ねた立体"""
    ob = prisms(name, [plinth_loop], 0.0, PLINTH)
    info = []
    pz = PLINTH
    for k, L in enumerate(LEVELS):
        outer, holes = mask_loops(masks[L], 0.5 + 0.06 * (k % 2))
        if not outer:
            break
        lay = prisms(f"{name}_{int(L)}", outer, pz - 0.5, z_of(L))
        if holes:
            boolean(lay, [prisms(f"{name}_{int(L)}_holes", holes, pz - 1.0, z_of(L) + 1.0)])
        boolean(ob, [lay], 'UNION')
        info.append(dict(elev=L, z=round(z_of(L), 2), outer=len(outer), holes=len(holes)))
        pz = z_of(L)
    return ob, info


green, layer_info = build_terrain("Buko_green", GREEN)
print("LAYERS", json.dumps(layer_info))

# 白い採掘面（ベンチの階段 ∩ 地形 ∩ 三角形）
stair = [(Q_Y0 - 5, Q_FLOOR - 1), (Q_Y0 - 5, Q_TOP)]
for k in range(BENCH_N):
    zk = Q_TOP - k * BENCH_H
    stair += [(Q_Y0 + (k + 1) * BENCH_W, zk)]
    if k < BENCH_N - 1:
        stair += [(Q_Y0 + (k + 1) * BENCH_W, zk - BENCH_H)]
stair += [(Q_Y1, Q_FLOOR - 1)]


def build_white(name, inset):
    """inset: 三角形を内側へ縮める量（はめ込みのすき間）"""
    wl = None
    pz = Q_FLOOR
    for k, L in enumerate([L for L in LEVELS if L > Q_FLOOR_ELEV]):
        outer, holes = mask_loops(WHITE[L], 0.5 + 0.06 * (k % 2))
        if not outer:
            break
        lay = prisms(f"{name}_{int(L)}", outer, pz - 0.5, z_of(L))
        if holes:
            boolean(lay, [prisms("h", holes, pz - 1.0, z_of(L) + 1.0)])
        if wl is None:
            wl = lay; wl.name = name
        else:
            boolean(wl, [lay], 'UNION')
        pz = z_of(L)
    tri = prisms("tri", [tri_inset(inset)], Q_FLOOR, TOP)
    boolean(wl, [tri, prism_yz("stair", stair, -40, 40)], 'INTERSECT')
    return wl


white = build_white("Buko_white", INLAY_GAP)

# 植える穴（つぼ）・採掘面のくぼみ・水抜き
cave_rings = [(z, cx, cy, r) for z, cx, cy, r in CAVE]
cave_rings += [(SOIL_Z + 0.5, HOLE_X, HOLE_Y, HOLE_R), (TOP + 5, HOLE_X, HOLE_Y, HOLE_R)]
soil_body = loft("soil_body", CAVE)                       # 縁の高さまで（容量の計算用）
capacity_ml = None


def common_cutters():
    return [loft("cut_cave", cave_rings),
            cylinder("cut_drain", DRAIN_R, -1, FLOOR + 1, HOLE_X, HOLE_Y, seg=40, rot_deg=2.3),
            box("cut_groove_x", -60, 60, HOLE_Y - GROOVE_W / 2, HOLE_Y + GROOVE_W / 2, -1, GROOVE_D),
            box("cut_groove_y", HOLE_X - GROOVE_W / 2, HOLE_X + GROOVE_W / 2, -60, 60, -1, GROOVE_D)]


boolean(green, common_cutters() + [prisms("cut_quarry", [TRI], Q_FLOOR, TOP + 5)])

# 1色版: 採掘面で切らない地形に、ベンチの階段を直接刻む（2つの部品を貼り合わせるより継ぎ目がきれい）
onecolor, _ = build_terrain("Buko_onecolor", {L: opening(RAW[L] & ~DISK_E) for L in LEVELS})
quarry_air = prisms("cut_quarry_air", [TRI], Q_FLOOR, TOP + 5)
boolean(quarry_air, [prism_yz("stair", stair, -40, 40)])
boolean(onecolor, common_cutters() + [quarry_air])

def clean(ob):
    """ブーリアンでできた、ごく短い辺・つぶれた面を片付ける（STL にしたときの穴を防ぐ）"""
    bm = bmesh.new(); bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-4)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=2e-4)
    # 三角形にそろえる（STL と同じ形。大きな輪の形の面だと、面の中心が面の外に出て肉厚の測定が狂う）
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data); bm.free()


for o in (green, white, onecolor):
    clean(o)


# ================================================================ チェック
def verts_np(ob):
    co = np.empty(len(ob.data.vertices) * 3); ob.data.vertices.foreach_get("co", co)
    return co.reshape(-1, 3) + np.array(ob.location)


def mesh_volume(ob):
    bm = bmesh.new(); bm.from_mesh(ob.data)
    v = bm.calc_volume(signed=False); bm.free()
    return v


def fit_capsule(P):
    """カプセル内側（回転楕円体）に対して、いちばん余裕が出る置き方とすき間を探す"""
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
    _, ox, oy, cz = search(Q, np.arange(-6, 6.01, 1.0), np.arange(-14, 0.01, 1.0),
                           np.linspace(P[:, 2].min(), P[:, 2].max(), 120))
    m, ox, oy, cz = search(P, np.arange(ox - 1, ox + 1.01, 0.25), np.arange(oy - 1, oy + 1.01, 0.25),
                           np.linspace(cz - 1.5, cz + 1.5, 31))
    d = np.sqrt(((P[:, 0] - ox) ** 2 + (P[:, 1] - oy) ** 2) / a ** 2 + (P[:, 2] - cz) ** 2 / b ** 2)
    near = P[int(d.argmax())]
    return dict(center=[float(ox), float(oy), float(cz)], clearance_mm=float(a * (1 - math.sqrt(m))),
                closest_point=[round(float(c), 2) for c in near])


def wall_thickness(ob):
    """各面から内向きにレイを飛ばし、反対側の面までの距離＝その場所の肉厚"""
    me = ob.data
    nf = len(me.polygons)
    nor = np.empty(nf * 3); me.polygons.foreach_get("normal", nor); nor = nor.reshape(-1, 3)
    cen = np.empty(nf * 3); me.polygons.foreach_get("center", cen); cen = cen.reshape(-1, 3)
    bvh = BVHTree.FromObject(ob, bpy.context.evaluated_depsgraph_get())
    res = []
    for c, nn in zip(cen, nor):
        nv = Vector(nn); o = Vector(c) - nv * 0.05; acc = 0.05
        for _ in range(4):
            hit = bvh.ray_cast(o, -nv, 80.0)
            if hit[0] is None:
                break
            if hit[3] < 0.1:
                acc += hit[3] + 0.02; o = hit[0] - nv * 0.02; continue
            res.append((acc + hit[3], tuple(c))); break
    res.sort()
    th = np.array([r[0] for r in res])
    # 鋭い角（面どうしの角度が大きい辺）の近くの面は、角の形のせいで細く測れてしまう。
    # 角から WALL_MIN 以内の面は「角」、それ以外を「壁」として分けて判定する。
    bm = bmesh.new(); bm.from_mesh(me)
    samples = []
    for e in bm.edges:
        if e.is_manifold and e.calc_face_angle(0.0) > math.radians(40):
            a, b = e.verts[0].co, e.verts[1].co
            k = max(1, int((b - a).length / 0.25))
            samples += [a.lerp(b, i / k) for i in range(k + 1)]
    bm.free()
    kd = KDTree(len(samples))
    for i, p in enumerate(samples):
        kd.insert(p, i)
    kd.balance()
    near = {p: kd.find(Vector(p))[2] for _, p in res}
    walls = [(t, p) for t, p in res if t < WALL_MIN and near[p] > WALL_MIN]
    corners = [(t, p) for t, p in res if t < WALL_MIN and near[p] <= WALL_MIN]
    th_wall = np.array([t for t, p in res if near[p] > WALL_MIN] or [0.0])
    fmt = lambda L: [(round(t, 2), [round(v, 1) for v in p]) for t, p in L[:6]]
    return dict(min_wall_mm=float(th_wall.min()), p1_mm=float(np.percentile(th, 1)),
                faces_checked=len(th), thin_wall_faces=len(walls), thin_corner_faces=len(corners),
                thin_walls=fmt(walls), thin_corners_examples=fmt(corners),
                corner_min_mm=float(min([t for t, _ in corners], default=0.0)),
                faces_below_min=len(walls))


def print_checks(ob):
    me = ob.data
    nf = len(me.polygons)
    nor = np.empty(nf * 3); me.polygons.foreach_get("normal", nor); nor = nor.reshape(-1, 3)
    cen = np.empty(nf * 3); me.polygons.foreach_get("center", cen); cen = cen.reshape(-1, 3)
    area = np.empty(nf); me.polygons.foreach_get("area", area)
    zmin = float(verts_np(ob)[:, 2].min())
    down = -nor[:, 2]
    notbed = cen[:, 2] > zmin + 0.05
    bridge = notbed & (down > 0.999)
    angs = np.degrees(np.arcsin(np.clip(down[notbed & ~bridge], -1, 1)))
    lim = math.sin(math.radians(90 - OVERHANG_MAX))
    bed = (~notbed) & (down > 0.999)
    bm = bmesh.new(); bm.from_mesh(me)
    nonman = sum(1 for e in bm.edges if not e.is_manifold)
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
        max_overhang_deg=float(angs.max()) if len(angs) else 0.0,
        overhang_over_limit_mm2=float(area[notbed & ~bridge & (down > lim)].sum()),
        bridge_area_mm2=float(area[bridge].sum()),
        bed_contact_mm2=float(area[bed].sum()), bottom_z=zmin,
        material_ml=mesh_volume(ob) / 1000.0)


def part_report(ob, bottom_z):
    wall = wall_thickness(ob)
    chk = print_checks(ob)
    return dict(
        wall=dict(**wall, required=WALL_MIN, ok=wall["faces_below_min"] == 0),
        manifold=dict(non_manifold_edges=chk["non_manifold_edges"], shells=chk["shells"],
                      ok=chk["non_manifold_edges"] == 0 and chk["shells"] == 1),
        overhang=dict(max_deg=round(chk["max_overhang_deg"], 2), over_limit_mm2=round(chk["overhang_over_limit_mm2"], 2),
                      bridge_mm2=round(chk["bridge_area_mm2"], 1), limit_deg=OVERHANG_MAX,
                      ok=chk["overhang_over_limit_mm2"] < 1.0),
        bottom=dict(z=round(chk["bottom_z"], 4), bed_contact_mm2=round(chk["bed_contact_mm2"], 1),
                    ok=abs(chk["bottom_z"] - bottom_z) < 1e-3 and chk["bed_contact_mm2"] > 50),
        material=dict(solid_ml=round(chk["material_ml"], 2),
                      weight_g_if_100pct_PLA=round(chk["material_ml"] * PLA_DENSITY, 1)))


capacity_ml = mesh_volume(soil_body) / 1000.0
straight_ml = math.pi * HOLE_R ** 2 * (SOIL_Z - FLOOR) / 1000
Pall = np.concatenate([verts_np(green), verts_np(white)])
fit = fit_capsule(Pall)
size = [round(float(Pall[:, i].max() - Pall[:, i].min()), 1) for i in range(3)]

# はめ込み: 白パーツと緑の本体が重なっていないか、すき間
probe = dup(white, "probe")
boolean(probe, [green], 'INTERSECT', keep=True)
overlap_ml = mesh_volume(probe) / 1000.0 if len(probe.data.polygons) else 0.0
bpy.data.objects.remove(probe)
gap = 1e9
bvh_g = BVHTree.FromObject(green, bpy.context.evaluated_depsgraph_get())
for v in white.data.vertices:
    if v.co.z < Q_FLOOR + 0.05:          # 底は本体の段の上に乗るので、すき間は横だけを見る
        continue
    loc, nrm, idx, d = bvh_g.find_nearest(v.co)
    if loc is not None:
        gap = min(gap, d)

soil_max_ml = capacity_ml / SOIL_EXPANSION
soil_d = 2 * HOLE_R - 2.0
soil_h = soil_max_ml * 1000 / (math.pi * (soil_d / 2) ** 2)
report = dict(
    concept="等高線模型（1/{:,}・高さ{}倍）＋白い採掘面（別パーツ）".format(int(M_PER_MM * 1000), EXAG),
    size_mm=dict(x_east_west=size[0], y_north_south=size[1], z_height=size[2]),
    hole=dict(center=[HOLE_X, HOLE_Y], opening_d=2 * HOLE_R, soil_level_z=round(SOIL_Z, 2),
              cave_bottom_r=round(CAVE[0][3], 2), cave_slope_deg=round(math.degrees(math.atan(CAVE_SLOPE)), 1)),
    capacity_ml=round(capacity_ml, 1),
    capacity_note=f"口の真下（円柱）だけなら {straight_ml:.1f} ml。残りは山の中に広げた部分",
    soil=dict(expansion=SOIL_EXPANSION, max_compressed_ml=round(soil_max_ml, 1),
              example_puck=f"φ{soil_d:.0f}mm × 高さ{soil_h:.0f}mm 以下（口が φ{2 * HOLE_R:.0f}mm）"),
    capsule=dict(inner_d=CAPSULE_INNER_D, inner_h=CAPSULE_INNER_H, **fit,
                 ok=fit["clearance_mm"] >= CAPSULE_CLEARANCE_MIN),
    quarry=dict(benches=BENCH_N, bench_h=round(BENCH_H, 2), bench_w=BENCH_W, floor_z=round(Q_FLOOR, 2),
                inlay_gap=INLAY_GAP, overlap_ml=round(overlap_ml, 4), min_gap_mm=round(gap, 3),
                ok=overlap_ml < 0.001 and gap >= INLAY_GAP * 0.9),  # 横のすき間
    green=part_report(green, 0.0),
    white=part_report(white, Q_FLOOR),
    onecolor=part_report(onecolor, 0.0),
)
OKS = [report["capsule"]["ok"], report["quarry"]["ok"]]
for p in ("green", "white", "onecolor"):
    OKS += [report[p][k]["ok"] for k in ("wall", "manifold", "overhang", "bottom")]
report["all_ok"] = all(OKS)
print("REPORT", json.dumps(report, ensure_ascii=False))


# ---------------- 書き出し（STL・3MF）と読み込み直し
def export_stl(ob, fn, shift_z=0.0):
    for o in scene.objects: o.select_set(False)
    ob.location.z -= shift_z
    ob.select_set(True); bpy.context.view_layer.objects.active = ob
    bpy.ops.wm.stl_export(filepath=os.path.join(OUT, fn), export_selected_objects=True,
                          global_scale=1.0, use_scene_unit=False, ascii_format=False, apply_modifiers=True)
    ob.location.z += shift_z
    bpy.ops.wm.stl_import(filepath=os.path.join(OUT, fn))
    so = bpy.context.selected_objects[0]
    bm = bmesh.new(); bm.from_mesh(so.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    Ps = np.array([v.co[:] for v in bm.verts])
    r = dict(file=fn, triangles=len(bm.faces), non_manifold_edges=sum(1 for e in bm.edges if not e.is_manifold),
             size_mm=[round(float(Ps[:, i].max() - Ps[:, i].min()), 1) for i in range(3)],
             bottom_z=round(float(Ps[:, 2].min()), 3), volume_ml=round(bm.calc_volume(signed=False) / 1000.0, 2))
    r["ok"] = r["non_manifold_edges"] == 0 and abs(r["bottom_z"]) < 1e-3
    bm.free(); bpy.data.objects.remove(so)
    return r


def tri_data(ob):
    me = ob.data; me.calc_loop_triangles()
    V = [tuple(v.co) for v in me.vertices]
    F = [tuple(t.vertices) for t in me.loop_triangles]
    return V, F


def write_3mf(fn, parts):
    """parts=[(名前, オブジェクト, 色)] を1つの物体（部品つき）として書き出す"""
    res = ['<basematerials id="1">' + "".join(f'<base name="{nm}" displaycolor="{col}"/>' for nm, _, col in parts)
           + '</basematerials>']
    comps = []
    for k, (nm, ob, col) in enumerate(parts):
        V, F = tri_data(ob)
        vs = "".join(f'<vertex x="{x:.4f}" y="{y:.4f}" z="{z:.4f}"/>' for x, y, z in V)
        ts = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in F)
        res.append(f'<object id="{k + 2}" type="model" name="{nm}" pid="1" pindex="{k}"><mesh><vertices>{vs}</vertices>'
                   f'<triangles>{ts}</triangles></mesh></object>')
        comps.append(f'<component objectid="{k + 2}"/>')
    pid = len(parts) + 2
    res.append(f'<object id="{pid}" type="model" name="buko_v2"><components>{"".join(comps)}</components></object>')
    model = ('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="ja-JP" '
             'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
             f'<resources>{"".join(res)}</resources><build><item objectid="{pid}"/></build></model>')
    with zipfile.ZipFile(os.path.join(OUT, fn), "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        z.writestr("3D/3dmodel.model", model)
    # 読み込み直して三角形の数を確かめる
    import xml.etree.ElementTree as ET
    with zipfile.ZipFile(os.path.join(OUT, fn)) as z:
        root = ET.fromstring(z.read("3D/3dmodel.model"))
    ns = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"
    got = [len(o.findall(f".//{ns}triangle")) for o in root.iter(f"{ns}object") if o.find(f"{ns}mesh") is not None]
    want = [len(tri_data(ob)[1]) for _, ob, _ in parts]
    return dict(file=fn, parts=[nm for nm, _, _ in parts], triangles=got, ok=got == want)


report["files"] = [export_stl(green, "buko_v2_green.stl"),
                   export_stl(white, "buko_v2_white.stl", shift_z=Q_FLOOR),
                   export_stl(onecolor, "buko_v2_onecolor.stl"),
                   write_3mf("buko_v2_2color.3mf", [("green", green, "#4E7F45"), ("white", white, "#EDEDE8")])]
report["all_ok"] = report["all_ok"] and all(f["ok"] for f in report["files"])
print("FILES", json.dumps(report["files"]))
with open(os.path.join(OUT, "check_report.json"), "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)


# ================================================================ プレビュー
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
    wd = bpy.data.worlds.new("W")
    nt = wd.node_tree; nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs[0].default_value = (0.93, 0.93, 0.95, 1); bg.inputs[1].default_value = 0.45
    bgc = nt.nodes.new("ShaderNodeBackground")
    bgc.inputs[0].default_value = (0.80, 0.82, 0.86, 1); bgc.inputs[1].default_value = 1.0
    lp = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0])
    nt.links.new(bg.outputs[0], mix.inputs[1]); nt.links.new(bgc.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], nt.nodes.new("ShaderNodeOutputWorld").inputs[0])
    scene.world = wd
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", 'SUN'))
    sun.data.energy = 4.5; sun.data.angle = math.radians(6)
    sun.rotation_euler = (math.radians(50), 0, math.radians(140))
    scene.collection.objects.link(sun)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.data.lens = 50; cam.data.clip_start = 1; cam.data.clip_end = 10000
    scene.collection.objects.link(cam); scene.camera = cam
    bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=4000)
    ground = link("ground", bm)
    ground.data.materials.append(make_mat("ground", (0.62, 0.62, 0.63), 0.8))
    return cam, ground


def aim(cam, target, dist, elev, azim):
    """azim: 0=東から, 90=北から, -90=南から 見る"""
    e, a = math.radians(elev), math.radians(azim)
    cam.location = Vector(target) + Vector((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e))) * dist
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat('-Z', 'Y').to_euler()


def render(path):
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


if not NO_RENDER:
    cam, ground = setup_render()
    gmat = make_mat("forest", (0.09, 0.24, 0.08), 0.7)
    wmat = make_mat("limestone", (0.90, 0.90, 0.87), 0.45)
    smat = make_mat("soil", (0.30, 0.18, 0.10), 0.9)
    for ob, m in ((green, gmat), (white, wmat), (onecolor, gmat)):
        ob.data.materials.append(m)
    onecolor.hide_render = True
    soil_vis = loft("soil_example", [(z, cx, cy, r - 0.05) for z, cx, cy, r in CAVE if z <= SOIL_Z - 1.0]
                    + [(SOIL_Z - 1.0, HOLE_X, HOLE_Y, HOLE_R - 0.05)], seg=96)
    soil_vis.data.materials.append(smat); soil_vis.hide_render = True
    soil_body.hide_render = True
    cz = size[2] * 0.42
    tgt = (0, CROP_CY_MM * 0.5, cz)
    aim(cam, tgt, 165, 20, 62);  render(os.path.join(PREV, "01_oblique_north.png"))
    aim(cam, tgt, 170, 5, 90);   render(os.path.join(PREV, "02_from_yokoze_north.png"))
    aim(cam, tgt, 160, 38, -70); render(os.path.join(PREV, "03_south_hole.png"))
    aim(cam, (0, CROP_CY_MM * 0.5, 0), 165, 89.9, -90); render(os.path.join(PREV, "04_top_contours.png"))
    # 断面（穴の中心より東を切り落とす）：山の中のつぼと土
    sec = dup(green, "section"); sec_w = dup(white, "section_w"); sec_s = dup(soil_vis, "section_soil")
    for o in (sec, sec_w, sec_s):
        boolean(o, [box("cut_sec", HOLE_X, 80, -80, 80, -5, 90)])
    green.hide_render = True; white.hide_render = True
    sec_s.hide_render = False
    aim(cam, (HOLE_X, CROP_CY_MM * 0.5, cz * 0.8), 165, 12, 0); render(os.path.join(PREV, "05_section.png"))
    for o in (sec, sec_w, sec_s):
        bpy.data.objects.remove(o)
    green.hide_render = False; white.hide_render = False
    # 分解図（白パーツを持ち上げる）
    white.location.z += 16
    aim(cam, (0, 0, cz + 6), 175, 24, 62); render(os.path.join(PREV, "06_exploded.png"))
    white.location.z -= 16
    # カプセルに入れた状態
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
    ground.location.z = c[2] - CAPSULE_OUTER_D / 2
    aim(cam, c, 200, 22, 62); render(os.path.join(PREV, "07_in_capsule.png"))
    ground.location.z = 0
    # 1色版
    green.hide_render = True; white.hide_render = True; capsule.hide_render = True; seam.hide_render = True
    onecolor.hide_render = False
    onecolor.data.materials.clear(); onecolor.data.materials.append(make_mat("onecolor", (0.86, 0.86, 0.82), 0.45))
    aim(cam, tgt, 165, 20, 62); render(os.path.join(PREV, "08_onecolor.png"))
    onecolor.hide_render = True; green.hide_render = False; white.hide_render = False
    # まとめ画像（4×2）
    names = ["01_oblique_north", "02_from_yokoze_north", "03_south_hole", "04_top_contours",
             "05_section", "06_exploded", "07_in_capsule", "08_onecolor"]
    tiles = []
    for nm in names:
        im = bpy.data.images.load(os.path.join(PREV, nm + ".png"))
        ww, hh = im.size
        tiles.append(np.array(im.pixels[:]).reshape(hh, ww, 4)[::2, ::2])
    rows = [np.concatenate(tiles[i:i + 4], axis=1) for i in (0, 4)]
    sheet = np.concatenate(rows[::-1], axis=0)
    out = bpy.data.images.new("sheet", sheet.shape[1], sheet.shape[0])
    out.pixels = sheet.ravel()
    out.filepath_raw = os.path.join(PREV, "00_overview.png"); out.file_format = 'PNG'; out.save()
    for o in (capsule, seam, soil_vis):
        o.hide_set(True)

# ---------------- .blend 保存
for o in (onecolor, soil_body):
    o.hide_set(True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "gacha_pot_buko_v2.blend"))
if os.path.exists(os.path.join(OUT, "gacha_pot_buko_v2.blend1")):
    os.remove(os.path.join(OUT, "gacha_pot_buko_v2.blend1"))
print("ALL_OK" if report["all_ok"] else "CHECK_FAILED")
print("DONE")
