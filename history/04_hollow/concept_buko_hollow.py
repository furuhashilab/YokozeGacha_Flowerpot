# =====================================================================
# 第三案のコンセプト画像：1色・武甲山の形そのものを、中をくり抜いて鉢にする
#   実行: blender -b --python concept_buko_hollow.py
#   出力: previews/*.png（モデリング前の見た目確認用。印刷チェックはまだしない）
#
#   案A 山頂を水平に切って口にする（採掘で低く平らになった今の山頂に見立てる）
#   案B 案A＋北面に採掘のベンチ（段）を刻む（1色のまま）
#   案C 北から見た稜線は残し、南（裏）の尾根に口を開ける
# 地形: 国土地理院 DEM10B（../data_v2/buko_terrain.json）をなめらかにした面。段にはしない。
# =====================================================================
import bpy, bmesh, math, os, sys, json
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
PREV = os.path.join(HERE, "previews"); os.makedirs(PREV, exist_ok=True)

M_PER_MM = 75.0
EXAG = 3.0
BASE_ELEV = 300.0
BASE_Z = 3.0            # 山すその縁の高さ
SMOOTH_CELLS = 4.0      # 20m 格子の何個分ならすか
CROP_A, CROP_B = 25.0, 28.0
WALL = 2.0
FLOOR = 3.0
SLOPE = 0.9             # つぼを下へ広げる割合（42°）
R_OPEN = 7.0            # 口の半径の目安（案A・B）
DRAIN_R = 2.5
BENCH_H, BENCH_W, BENCH_N, BENCH_HALF_DEG = 1.5, 1.2, 9, 38.0

T = json.load(open(os.path.join(HERE, "..", "data_v2", "buko_terrain.json"), encoding="utf-8"))
G0 = np.array(T["grid"], float); STEP = T["step_m"]; HALF = T["half_m"]; n = G0.shape[0]
CELL = STEP / M_PER_MM
ZPM = EXAG / M_PER_MM


def blur(A, s):
    r = int(3 * s); k = np.arange(-r, r + 1); ker = np.exp(-0.5 * (k / s) ** 2); ker /= ker.sum()
    A = np.apply_along_axis(lambda v: np.convolve(np.pad(v, r, mode='edge'), ker, 'valid'), 0, A)
    return np.apply_along_axis(lambda v: np.convolve(np.pad(v, r, mode='edge'), ker, 'valid'), 1, A)


G = blur(G0, SMOOTH_CELLS)
coords = np.arange(n) * STEP - HALF
XM, YM = np.meshgrid(coords / M_PER_MM, coords / M_PER_MM)


def surface(cy):
    q = np.sqrt((XM / CROP_A) ** 2 + ((YM - cy) / CROP_B) ** 2)
    t = np.clip((q - 0.62) / 0.38, 0, 1); w = 1 - t * t * (3 - 2 * t)
    H = BASE_ELEV + np.maximum(0, G - BASE_ELEV) * w
    Z = BASE_Z + (H - BASE_ELEV) * ZPM
    Z[q >= 1] = BASE_Z          # 外側も縁の高さにしておく（切り口をきれいに）
    return Z, q < 1


def boundary_pts(ok):
    P = np.pad(ok, 1, constant_values=False)
    inner = P[:-2, 1:-1] & P[2:, 1:-1] & P[1:-1, :-2] & P[1:-1, 2:]
    b = ok & ~inner
    return np.stack([XM[b], YM[b]], 1)


def dist_to(B, c):
    return np.sqrt(((B - c) ** 2).sum(1)).min() - CELL / 2


def cave(Z, z_top, c0, r0, disk_keep=True):
    """口 (c0, r0) から下へ、外側から WALL 以上離しながら広げる円の重なり"""
    cache = {}
    prof = [(z_top, c0[0], c0[1], r0)]
    c = np.array(c0, float); r = r0; z = z_top
    D = np.hypot(XM - c0[0], YM - c0[1]) <= r0
    moves = [np.zeros(2)] + [np.array([math.cos(a), math.sin(a)]) * s for s in (0.1, 0.2)
                             for a in np.linspace(0, 2 * math.pi, 16, endpoint=False)]
    while z > FLOOR + 1e-6:
        z2 = max(FLOOR, z - 0.25)
        key = round(z, 2)
        ok = (Z >= z + WALL + 0.25) | D
        B = boundary_pts(ok)
        best = None
        for mv in moves:
            c2 = c + mv
            r2 = min(r + SLOPE * (z - z2) - np.hypot(*mv), dist_to(B, c2) - WALL - 0.25)
            if r2 + 1e-9 < r0 + np.hypot(*(c2 - c0)):
                continue
            if best is None or r2 > best[0]:
                best = (r2, c2)
        if best:
            r, c = best
        z = z2
        prof.append((z, float(c[0]), float(c[1]), float(r)))
    return prof[::-1]


# ---------------------------------------------------------------- 3案の地形と口
def plan_top(Z, inside, bench=False):
    """山頂を水平に切る高さ：内側に R_OPEN+WALL の円が入る一番高い高さ"""
    best = None
    for zc in np.arange(Z.max() - 0.5, 10, -0.25):
        B = boundary_pts(Z >= zc)
        reg = (Z >= zc)
        js, is_ = np.nonzero(reg)
        if len(js) == 0: continue
        cand = np.stack([XM[js, is_], YM[js, is_]], 1)
        cand = cand[::max(1, len(cand) // 2500)]
        d = np.array([dist_to(B, p) for p in cand])
        k = int(d.argmax())
        if d[k] >= R_OPEN + WALL:
            best = (float(zc), cand[k]); break
    return best


variants = {}
ZA, INA = surface(-4.0)
zc, cA = plan_top(ZA, INA)
variants["A"] = dict(Z=ZA, inside=INA, cy=-4.0, cut=zc, c=cA, r=R_OPEN, soil=zc)

ZB = ZA.copy()
yb = cA[1] + R_OPEN + WALL + 0.5                   # 口の北の縁の外から北へ段を刻む
tan = math.tan(math.radians(BENCH_HALF_DEG))
for k in range(BENCH_N):
    y0, y1 = yb + k * BENCH_W, yb + (k + 1) * BENCH_W
    band = (YM >= y0) & (YM < y1) & (np.abs(XM - cA[0]) <= 2.0 + (YM - yb) * tan)
    ZB = np.where(band, np.minimum(ZB, zc - (k + 1) * BENCH_H), ZB)
variants["B"] = dict(Z=ZB, inside=INA, cy=-4.0, cut=zc, c=cA, r=R_OPEN, soil=zc)

ZC, INC = surface(-9.0)
cx, cy = np.meshgrid(np.arange(-12, 12.01, 0.5), np.arange(-26, -6.01, 0.5))
cx, cy = cx.ravel(), cy.ravel()
R = 11.0
ang = np.linspace(0, 2 * math.pi, 120, endpoint=False)
rr = np.repeat([R + 0.3, R + 1, R + 2], len(ang)); aa = np.tile(ang, 3)
ii = np.clip(np.rint(((cx[:, None] + rr * np.cos(aa)) * M_PER_MM + HALF) / STEP).astype(int), 0, n - 1)
jj = np.clip(np.rint(((cy[:, None] + rr * np.sin(aa)) * M_PER_MM + HALF) / STEP).astype(int), 0, n - 1)
rim = ZC[jj, ii].min(1)
k = int(np.lexsort((np.hypot(cx, cy), -rim))[0])
variants["C"] = dict(Z=ZC, inside=INC, cy=-9.0, cut=None, c=np.array([cx[k], cy[k]]), r=R, soil=float(rim[k]))

for nm, v in variants.items():
    v["cave"] = cave(v["Z"], v["soil"], v["c"], v["r"])
    v["cap"] = sum(math.pi * ((a[3] + b[3]) / 2) ** 2 * (b[0] - a[0]) for a, b in zip(v["cave"], v["cave"][1:])) / 1000
    print("VAR", nm, json.dumps(dict(top=round(float(v["Z"].max()), 1), cut=v["cut"], hole=[round(float(x), 1) for x in v["c"]],
                                     soil=round(v["soil"], 1), cap_ml=round(v["cap"], 1))))


# ================================================================ メッシュ
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob)
scene = bpy.context.scene


def link(name, bm):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); scene.collection.objects.link(ob)
    return ob


def boolean(ob, cutters, op='DIFFERENCE'):
    for c in cutters:
        mod = ob.modifiers.new("b", 'BOOLEAN'); mod.operation = op; mod.object = c; mod.solver = 'EXACT'
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        ob.modifiers.remove(mod); old = ob.data; ob.data = me; bpy.data.meshes.remove(old)
        bpy.data.objects.remove(c)


def heightfield(name, Z, cy):
    i0 = int(((-CROP_A - 1) * M_PER_MM + HALF) / STEP); i1 = int(((CROP_A + 1) * M_PER_MM + HALF) / STEP) + 1
    j0 = int(((cy - CROP_B - 1) * M_PER_MM + HALF) / STEP); j1 = int(((cy + CROP_B + 1) * M_PER_MM + HALF) / STEP) + 1
    bm = bmesh.new()
    ni, nj = i1 - i0 + 1, j1 - j0 + 1
    top = [[bm.verts.new((XM[j, i], YM[j, i], max(Z[j, i], 0.0))) for i in range(i0, i1 + 1)] for j in range(j0, j1 + 1)]
    bot = [[bm.verts.new((XM[j, i], YM[j, i], -1.0)) for i in range(i0, i1 + 1)] for j in range(j0, j1 + 1)]
    for a in range(nj - 1):
        for b in range(ni - 1):
            bm.faces.new((top[a][b], top[a][b + 1], top[a + 1][b + 1], top[a + 1][b]))
            bm.faces.new((bot[a][b], bot[a + 1][b], bot[a + 1][b + 1], bot[a][b + 1]))
    ring = [(0, b) for b in range(ni)] + [(a, ni - 1) for a in range(1, nj)] + \
           [(nj - 1, b) for b in range(ni - 2, -1, -1)] + [(a, 0) for a in range(nj - 2, 0, -1)]
    for (a0, b0), (a1, b1) in zip(ring, ring[1:] + ring[:1]):
        bm.faces.new((top[a0][b0], bot[a0][b0], bot[a1][b1], top[a1][b1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = link(name, bm)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=192, radius1=1, radius2=1, depth=1)
    for v in bm.verts:
        v.co.x *= CROP_A; v.co.y = v.co.y * CROP_B + cy; v.co.z = (v.co.z + 0.5) * 80
    boolean(ob, [link("crop", bm)], 'INTERSECT')
    return ob


def loft(name, rings, seg=96):
    th = [2 * math.pi * k / seg + 0.03 for k in range(seg)]
    bm = bmesh.new()
    rows = [[bm.verts.new((cx + r * math.cos(a), cy + r * math.sin(a), z)) for a in th] for z, cx, cy, r in rings]
    bm.faces.new(rows[0][::-1]); bm.faces.new(rows[-1])
    for A, B in zip(rows, rows[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((A[i], A[j], B[j], B[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link(name, bm)


def cyl(name, r, z0, z1, cx, cy, seg=40):
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=z1 - z0)
    for v in bm.verts:
        v.co.x += cx; v.co.y += cy; v.co.z += (z0 + z1) / 2
    return link(name, bm)


def box(name, x0, x1, y0, y1, z0, z1):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x = x0 if v.co.x < 0 else x1; v.co.y = y0 if v.co.y < 0 else y1; v.co.z = z0 if v.co.z < 0 else z1
    return link(name, bm)


def make_mat(name, color, rough=0.5, alpha=1.0):
    m = bpy.data.materials.new(name); nt = m.node_tree; nt.nodes.clear()
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(b.outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs[0])
    b.inputs["Base Color"].default_value = (*color, 1); b.inputs["Roughness"].default_value = rough
    if alpha < 1: b.inputs["Alpha"].default_value = alpha
    return m


POT = make_mat("pot", (0.36, 0.52, 0.33), 0.6)
SOIL = make_mat("soil", (0.30, 0.18, 0.10), 0.9)
PLANT = make_mat("plant", (0.25, 0.55, 0.15), 0.6)

objs = {}
for nm, v in variants.items():
    ob = heightfield(f"pot_{nm}", v["Z"], v["cy"])
    top = float(v["Z"].max()) + 5
    cuts = [loft("cave", v["cave"] + [(v["soil"] + 0.3, v["c"][0], v["c"][1], v["r"]), (top + 5, v["c"][0], v["c"][1], v["r"])]),
            cyl("drain", DRAIN_R, -1, FLOOR + 1, v["c"][0], v["c"][1])]
    if v["cut"] is not None:
        cuts.append(box("cut_top", -40, 40, -50, 40, v["cut"], 99))
    boolean(ob, cuts)
    for p in ob.data.polygons: p.use_smooth = True
    ob.data.materials.append(POT)
    soil = loft(f"soil_{nm}", [(z, cx, cy, r - 0.05) for z, cx, cy, r in v["cave"] if z <= v["soil"] - 1.0]
                + [(v["soil"] - 1.0, v["c"][0], v["c"][1], v["r"] - 0.05)])
    soil.data.materials.append(SOIL)
    # 苗（イメージ）：小さな葉
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=2, radius=3.0)
    sprout = link(f"sprout_{nm}", bm); sprout.location = (v["c"][0], v["c"][1], v["soil"] + 1.5)
    sprout.scale = (1.3, 1.0, 0.6); sprout.data.materials.append(PLANT)
    P = np.array([vv.co[:] for vv in ob.data.vertices])
    best = 9
    for ox in np.arange(-3, 3.1, 1):
        for oy in np.arange(v["cy"] - 3, v["cy"] + 3.1, 1):
            m = (((P[:, 0] - ox) ** 2 + (P[:, 1] - oy) ** 2)[None, :] + (P[None, :, 2] - np.arange(5, 40, 0.5)[:, None]) ** 2).max(1).min()
            best = min(best, m / 35 ** 2)
    v["clear"] = 35 * (1 - math.sqrt(best))
    v["size"] = [round(float(P[:, i].max() - P[:, i].min()), 1) for i in range(3)]
    objs[nm] = (ob, soil, sprout)
    print("OBJ", nm, json.dumps(dict(size=v["size"], clearance=round(v["clear"], 2), cap_ml=round(v["cap"], 1))))

json.dump({nm: dict(size_mm=v["size"], capsule_clearance_mm=round(v["clear"], 2), capacity_ml=round(v["cap"], 1),
                    soil_level_z=round(v["soil"], 1), opening_d=2 * v["r"]) for nm, v in variants.items()},
          open(os.path.join(HERE, "concept_numbers.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)

# ---------------------------------------------------------------- レンダー
scene.render.engine = 'CYCLES'; scene.cycles.device = 'CPU'; scene.cycles.samples = 48; scene.cycles.use_denoising = True
scene.render.resolution_x = scene.render.resolution_y = 700
w = bpy.data.worlds.new("W"); nt = w.node_tree; nt.nodes.clear()
bg = nt.nodes.new("ShaderNodeBackground"); bg.inputs[0].default_value = (0.93, 0.93, 0.95, 1); bg.inputs[1].default_value = 0.45
bgc = nt.nodes.new("ShaderNodeBackground"); bgc.inputs[0].default_value = (0.84, 0.86, 0.89, 1); bgc.inputs[1].default_value = 1.0
lp = nt.nodes.new("ShaderNodeLightPath"); mix = nt.nodes.new("ShaderNodeMixShader")
nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0]); nt.links.new(bg.outputs[0], mix.inputs[1]); nt.links.new(bgc.outputs[0], mix.inputs[2])
nt.links.new(mix.outputs[0], nt.nodes.new("ShaderNodeOutputWorld").inputs[0]); scene.world = w
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", 'SUN')); sun.data.energy = 4.0; sun.data.angle = math.radians(8)
sun.rotation_euler = (math.radians(50), 0, math.radians(150)); scene.collection.objects.link(sun)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); cam.data.lens = 50; cam.data.clip_start = 1
scene.collection.objects.link(cam); scene.camera = cam
bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=4000)
ground = link("ground", bm); ground.data.materials.append(make_mat("ground", (0.66, 0.66, 0.67), 0.8))


def aim(target, dist, elev, azim):
    e, a = math.radians(elev), math.radians(azim)
    cam.location = Vector(target) + Vector((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e))) * dist
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat('-Z', 'Y').to_euler()


def show(nm, section=False):
    for k, (ob, soil, sp) in objs.items():
        on = (k == nm)
        ob.hide_render = not on; sp.hide_render = not on or section; soil.hide_render = not (on and section)


shots = []
for nm, v in variants.items():
    ob, soil, sp = objs[nm]
    cz = v["size"][2] * 0.45
    show(nm)
    aim((0, v["cy"] * 0.5, cz), 150, 4, 90); p = os.path.join(PREV, f"{nm}1_from_yokoze.png"); scene.render.filepath = p
    bpy.ops.render.render(write_still=True); shots.append(p)
    aim((0, v["cy"] * 0.5, cz * 0.8), 150, 32, 55 if nm != "C" else -60); p = os.path.join(PREV, f"{nm}2_oblique.png")
    scene.render.filepath = p; bpy.ops.render.render(write_still=True); shots.append(p)
    # 断面：口の中心より東を切る
    sec = ob.copy(); sec.data = ob.data.copy(); scene.collection.objects.link(sec)
    ssec = soil.copy(); ssec.data = soil.data.copy(); scene.collection.objects.link(ssec)
    for o in (sec, ssec):
        boolean(o, [box("s", float(v["c"][0]), 80, -80, 80, -5, 90)])
    show(nm, section=True); ob.hide_render = True; soil.hide_render = True
    aim((float(v["c"][0]), v["cy"] * 0.5, cz * 0.8), 150, 10, 0); p = os.path.join(PREV, f"{nm}3_section.png")
    scene.render.filepath = p; bpy.ops.render.render(write_still=True); shots.append(p)
    bpy.data.objects.remove(sec); bpy.data.objects.remove(ssec)

tiles = []
for p in shots:
    im = bpy.data.images.load(p); ww, hh = im.size
    tiles.append(np.array(im.pixels[:]).reshape(hh, ww, 4))
rows = [np.concatenate(tiles[i:i + 3], axis=1) for i in range(0, len(tiles), 3)]
sheet = np.concatenate(rows[::-1], axis=0)
out = bpy.data.images.new("sheet", sheet.shape[1], sheet.shape[0]); out.pixels = sheet.ravel()
out.filepath_raw = os.path.join(PREV, "00_concepts.png"); out.file_format = 'PNG'; out.save()
print("DONE")
