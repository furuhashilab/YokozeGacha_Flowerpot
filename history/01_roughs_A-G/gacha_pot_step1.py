# 育てるガチャ 植木鉢 ステップ1 ラフ案
# 実行: blender -b --python gacha_pot_step1.py -- <出力フォルダ>
import bpy, bmesh, math, os, sys, json, random
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

# ===================== 共通パラメータ（mm） =====================
CAPSULE_OUTER_D = 75.0     # カプセル外径（固定）
CAPSULE_INNER_D = 70.0     # カプセル内径【要実測・仮】
CAPSULE_INNER_H = 70.0     # カプセル内高【要実測・仮】
SOIL_EXPANSION  = 3.0      # 圧縮土の膨張倍率（体積）。実測2〜3倍の上限側
WALL            = 2.0      # 基本の壁厚（最低1.5）
WALL_MIN        = 1.5
FLOOR           = 2.5      # 基本の底厚
OVERHANG_MAX    = 45.0     # 許容オーバーハング角（度、垂直から）
SEG             = 192      # 周方向の分割数
MAXLEN          = 0.8      # 断面の分割間隔
DRAIN_R         = 2.5      # 水抜き穴の半径
SAUCER_GAP      = 1.0      # 鉢と受け皿のすき間
# ===============================================================

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else os.path.dirname(os.path.abspath(__file__))
PREV = os.path.join(OUT, "previews")
os.makedirs(PREV, exist_ok=True)

for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob)
scene = bpy.context.scene

# ---------------------------------------------------------------
def revolve(name, pts, rfun, seg=SEG, maxlen=MAXLEN):
    """断面 pts=[(r,z,tag)] を Z 軸まわりに回す。r=0 は極。
    rfun(r,z,tag,theta) -> 半径。同じ tag の区間は細分点でも rfun を評価、違う tag の区間は線形補間。"""
    thetas = [2 * math.pi * k / seg for k in range(seg)]

    def ring(r, z, tag):
        if r == 0:
            return None
        return [rfun(r, z, tag, t) for t in thetas]

    rows = [(pts[0][1], ring(*pts[0]))]
    for a, b in zip(pts, pts[1:]):
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        n = max(1, math.ceil(L / maxlen))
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
                R = [((Ra[i] if Ra else 0) * (1 - t) + (Rb[i] if Rb else 0) * t) for i in range(seg)]
            rows.append((z, R))

    bm = bmesh.new()
    prev = None
    for z, R in rows:
        if R is None:
            cur = bm.verts.new((0, 0, z))
        else:
            cur = [bm.verts.new((R[i] * math.cos(thetas[i]), R[i] * math.sin(thetas[i]), z)) for i in range(seg)]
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
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    smooth(me)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


def smooth(me, ang=35):
    try:
        me.shade_smooth(); me.set_sharp_from_angle(angle=math.radians(ang))
    except Exception as e:
        print("smooth failed", e)


def mesh_volume(ob):
    bm = bmesh.new(); bm.from_mesh(ob.data)
    v = bm.calc_volume(signed=False); bm.free()
    return v


def boolean_diff(ob, cutters):
    for c in cutters:
        mod = ob.modifiers.new("b", 'BOOLEAN')
        mod.operation = 'DIFFERENCE'; mod.object = c; mod.solver = 'EXACT'
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
        ob.modifiers.remove(mod)
        old = ob.data; ob.data = me; bpy.data.meshes.remove(old); smooth(me)
        bpy.data.objects.remove(c)


def cylinder(name, r, z0, z1, seg=48):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=z1 - z0)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, (z0 + z1) / 2))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); scene.collection.objects.link(ob)
    return ob


def box(name, sx, sy, z0, z1):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= sx; v.co.y *= sy; v.co.z = z0 if v.co.z < 0 else z1
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); scene.collection.objects.link(ob)
    return ob


def drain_hole(ob, floor, grooves=False):
    cs = [cylinder(ob.name + "_hole", DRAIN_R, -1, floor + 1)]
    if grooves:  # 底面の十字溝（平らな底のまま排水できる）
        cs.append(box(ob.name + "_g1", 70, 3.0, -1, 1.5))
        cs.append(box(ob.name + "_g2", 3.0, 70, -1, 1.5))
    boolean_diff(ob, cs)


# ---------------------------------------------------------------
# チェック
def verts_np(ob):
    n = len(ob.data.vertices)
    co = np.empty(n * 3); ob.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3) + np.array(ob.location)
    return co


def fit_capsule(objs):
    """カプセル内側（回転楕円体）に収まる最適な中心(x,z)と最小すき間を探す"""
    P = np.vstack([verts_np(o) for o in objs])
    a, b = CAPSULE_INNER_D / 2, CAPSULE_INNER_H / 2
    zs = np.linspace(P[:, 2].min(), P[:, 2].max(), 160)
    best = (1e9, 0, 0)
    for ox in np.arange(-6, 6.01, 0.25):
        rr = ((P[:, 0] - ox) ** 2 + P[:, 1] ** 2) / a ** 2
        m = (rr[None, :] + (P[None, :, 2] - zs[:, None]) ** 2 / b ** 2).max(axis=1)
        i = int(m.argmin())
        if m[i] < best[0]:
            best = (m[i], ox, zs[i])
    m, ox, cz = best
    return dict(center=(float(ox), 0.0, float(cz)), clearance_mm=float(a * (1 - math.sqrt(m))))


def check_print(ob):
    me = ob.data
    n = len(me.polygons)
    nor = np.empty(n * 3); me.polygons.foreach_get("normal", nor); nor = nor.reshape(-1, 3)
    cen = np.empty(n * 3); me.polygons.foreach_get("center", cen); cen = cen.reshape(-1, 3)
    area = np.empty(n); me.polygons.foreach_get("area", area)
    zmin = cen[:, 2].min()
    lim = math.sin(math.radians(90 - OVERHANG_MAX))
    down = -nor[:, 2]
    notbed = cen[:, 2] > zmin + 0.3
    bridge = notbed & (down > 0.999)
    over = notbed & (down > lim) & ~bridge
    ang = np.degrees(np.arcsin(np.clip(down[notbed & ~bridge], -1, 1)))
    # 壁厚: 各面から内向きにレイを飛ばして反対側までの距離
    bvh = BVHTree.FromObject(ob, bpy.context.evaluated_depsgraph_get())
    th = []
    for c, nn in zip(cen[::3], nor[::3]):
        nv = Vector(nn); o = Vector(c) - nv * 0.05; acc = 0.05
        for _ in range(4):
            hit = bvh.ray_cast(o, -nv, 50.0)
            if hit[0] is None: break
            if hit[3] < 0.1:   # 非平面クアッドの自己ヒットを読み飛ばす
                acc += hit[3] + 0.02; o = hit[0] - nv * 0.02; continue
            th.append(acc + hit[3]); break
    th = np.array(th)
    bm = bmesh.new(); bm.from_mesh(me)
    nonman = sum(1 for e in bm.edges if not e.is_manifold)
    bm.free()
    return dict(
        overhang_area_mm2=float(area[over].sum()),
        max_overhang_deg=float(ang.max()) if len(ang) else 0.0,
        bridge_area_mm2=float(area[bridge].sum()),
        wall_min_mm=float(th.min()), wall_p1_mm=float(np.percentile(th, 1)),
        non_manifold_edges=nonman,
        material_ml=mesh_volume(ob) / 1000.0,
    )


# ---------------------------------------------------------------
# 案A 武甲山 段々鉢
def design_A():
    tiers, th, rtop = 6, 7.0, 21.0
    floor = 3.5
    H = tiers * th
    fp = lambda t: 1 + 0.03 * math.cos(3 * t + 0.4) + 0.02 * math.cos(5 * t + 1.3)
    step = lambda t: 0.8 + 0.8 * max(0.0, math.cos(t)) ** 2   # 正面(+X)が採掘面：段が深い

    def rfun(r, z, tag, t):
        if tag == 'in':
            return r
        i = tag[1]
        return (rtop + (tiers - 1 - i) * step(t)) * fp(t)

    rin = min(rtop * fp(2 * math.pi * k / 720) for k in range(720)) - WALL
    pts = [(0, 0, 'c')]
    for i in range(tiers):
        pts += [(1.0, i * th, ('o', i)), (1.0, (i + 1) * th, ('o', i))]
    pts += [(rin, H, 'in'), (rin, floor, 'in'), (0, floor, 'c')]
    pot = revolve("A_pot", pts, rfun)
    cav = revolve("A_cav", [(0, floor, 'c'), (rin, floor, 'in'), (rin, H, 'in'), (0, H, 'c')], rfun)
    drain_hole(pot, floor, grooves=True)
    return dict(pot=pot, saucer=None, cavity=cav, floor_z=floor, floor_r=rin, H=H)


# 案B 寺坂棚田 鉢（内側が段々田んぼ）＋水鏡の受け皿
def design_B():
    H, rb, rt = 28.0, 22.0, 29.0
    tiers = [(16.5, 2.5, 9.5), (19.5, 9.5, 15.5), (22.5, 15.5, 21.5), (24.8, 21.5, H)]

    def rfun(r, z, tag, t):
        if isinstance(tag, tuple) and tag[0] == 'i':
            k = tag[1]
            return r + 0.5 * math.sin(3 * t + 1.7 * k) + 0.3 * math.sin(5 * t + 0.9 * k)
        return r

    pts = [(0, 0, 'c'), (rb, 0, 'o'), (rt, H, 'o')]
    for k in reversed(range(len(tiers))):
        r, z0, z1 = tiers[k]
        pts += [(r, z1, ('i', k)), (r, z0, ('i', k))]
    pts += [(0, FLOOR, 'c')]
    pot = revolve("B_pot", pts, rfun)
    cpts = [(0, FLOOR, 'c')]
    for k in range(len(tiers)):
        r, z0, z1 = tiers[k]
        cpts += [(r, z0, ('i', k)), (r, z1, ('i', k))]
    cpts += [(0, H, 'c')]
    cav = revolve("B_cav", cpts, rfun)
    drain_hole(pot, FLOOR)
    # 受け皿（水を張った田んぼ＝水鏡）
    sri = rb + SAUCER_GAP; sro = sri + WALL; sh = 6.0; sf = 2.0
    saucer = revolve("B_saucer", [(0, 0, 'c'), (sro, 0, 's'), (sro, sh, 's'), (sri, sh, 's'),
                                  (sri, sf, 's'), (0, sf, 'c')], lambda r, z, tag, t: r)
    pot.location.z = sf; cav.location.z = sf
    return dict(pot=pot, saucer=saucer, cavity=cav, floor_z=FLOOR + sf, floor_r=16.5, H=H + sf)


# 案C あしがくぼの氷柱 鉢（縁から氷柱が垂れる・穴なし・透明素材）
def design_C():
    H, rb, rt = 38.0, 24.0, 26.0
    rnd = random.Random(7)
    N = 15
    ribs = [(2 * math.pi * k / N + rnd.uniform(-0.12, 0.12), rnd.uniform(14, 31), rnd.uniform(2.4, 3.2))
            for k in range(N)]
    w = 0.21

    def icicle(z, t):
        d = 0.0
        for phi, L, A in ribs:
            dt = (t - phi + math.pi) % (2 * math.pi) - math.pi
            if abs(dt) >= w:
                continue
            s = (z - (H - L)) / L
            if s <= 0:
                continue
            ang = math.cos(0.5 * math.pi * dt / w) ** 2
            top = min(1.0, (H - z) / 2.5)   # 縁の直下で立ち上がる（上向きの斜面なのでサポート不要）
            d = max(d, A * min(1.0, s) ** 0.6 * ang * top)
        return d

    def rfun(r, z, tag, t):
        if tag == 'o':
            return r + icicle(z, t)
        return r

    pts = [(0, 0, 'c'), (rb, 0, 'o'), (rt, H, 'o'), (rt - WALL, H, 'in'), (rb - WALL, FLOOR, 'in'), (0, FLOOR, 'c')]
    pot = revolve("C_pot", pts, rfun)
    cav = revolve("C_cav", [(0, FLOOR, 'c'), (rb - WALL, FLOOR, 'in'), (rt - WALL, H, 'in'), (0, H, 'c')], rfun)
    return dict(pot=pot, saucer=None, cavity=cav, floor_z=FLOOR, floor_r=rb - WALL, H=H)


# 案D 果樹園のぶどう 鉢（ぶどう粒の房）＋ぶどうの葉の受け皿
def design_D():
    H = 35.0
    body = [(0.0, 18.0), (30.0, 25.0), (H, 25.5)]
    def rbody(z):
        if z <= 30: return 18.0 + 7.0 * z / 30
        return 25.0 + 0.5 * (z - 30) / 5
    Rg, p, k_low = 4.2, 2.2, 0.62  # 粒の半径、出っ張り、下側の傾き（45°以内に抑える）
    grapes = []
    for row, zc in enumerate([4.6, 10.4, 16.2, 22.0, 27.6]):
        rc = rbody(zc)
        n = int(round(2 * math.pi * rc / (2 * Rg * 0.92)))
        for i in range(n):
            grapes.append((2 * math.pi * (i + 0.5 * (row % 2)) / n, zc, rc))

    def bump(z, t):
        d = 0.0
        for phi, zc, rc in grapes:
            if abs(z - zc) > Rg: continue
            dt = (t - phi + math.pi) % (2 * math.pi) - math.pi
            u = dt * rc
            if abs(u) > Rg: continue
            v = z - zc
            s2 = u * u + v * v
            if s2 >= Rg * Rg: continue
            cap = math.sqrt(Rg * Rg - s2) - (Rg - p)
            if v < 0:
                cap = min(cap, p + k_low * v - 0.02 * u * u)
            d = max(d, cap)
        return d

    def rfun(r, z, tag, t):
        if tag == 'o':
            return rbody(z) + bump(z, t)
        return r

    rin0, rin1 = 16.0, 23.0
    pts = [(0, 0, 'c'), (18.0, 0, 'o'), (25.5, H, 'o'), (rin1, H, 'in'), (rin0, FLOOR, 'in'), (0, FLOOR, 'c')]
    pot = revolve("D_pot", pts, rfun)
    cav = revolve("D_cav", [(0, FLOOR, 'c'), (rin0, FLOOR, 'in'), (rin1, H, 'in'), (0, H, 'c')], rfun)
    drain_hole(pot, FLOOR)
    # ぶどうの葉の受け皿（5つの切れ込み）
    leaf = lambda t: 1 + 0.13 * max(0.0, math.cos(5 * (t - math.pi / 2))) ** 1.5
    sri = 20.6 + SAUCER_GAP; sh = 5.0; sf = 2.0
    def srf(r, z, tag, t):
        return r * leaf(t) if tag == 'so' else (r * leaf(t) - WALL * 0 if tag == 'si' else r)
    saucer = revolve("D_saucer", [(0, 0, 'c'), (sri + WALL, 0, 'so'), (sri + WALL, sh, 'so'),
                                  (sri, sh, 'si'), (sri, sf, 'si'), (0, sf, 'c')], srf)
    pot.location.z = sf; cav.location.z = sf
    return dict(pot=pot, saucer=saucer, cavity=cav, floor_z=FLOOR + sf, floor_r=rin0, H=H + sf)


# ---------------------------------------------------------------
# 見た目
def make_mat(name, color, rough=0.5, trans=0.0, alpha=1.0):
    m = bpy.data.materials.new(name)
    try: m.use_nodes = True
    except Exception: pass
    nt = m.node_tree
    nt.nodes.clear()
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    mo = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(b.outputs[0], mo.inputs[0])
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    if trans: b.inputs["Transmission Weight"].default_value = trans
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
        try: m.blend_method = 'BLEND'
        except Exception: pass
    return m


def setup_render():
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 48
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    scene.render.resolution_x = scene.render.resolution_y = 720
    w = bpy.data.worlds.new("W")
    try: w.use_nodes = True
    except Exception: pass
    nt = w.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    wo = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs[0], wo.inputs[0])
    bg.inputs[0].default_value = (0.93, 0.93, 0.95, 1); bg.inputs[1].default_value = 0.9
    scene.world = w
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", 'SUN'))
    sun.data.energy = 3.0; sun.data.angle = math.radians(12)
    sun.rotation_euler = (math.radians(38), 0, math.radians(-25))
    scene.collection.objects.link(sun)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.data.lens = 50; cam.data.clip_start = 1; cam.data.clip_end = 5000
    scene.collection.objects.link(cam); scene.camera = cam
    g = bpy.data.meshes.new("ground")
    bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=600); bm.to_mesh(g); bm.free()
    ground = bpy.data.objects.new("ground", g); scene.collection.objects.link(ground)
    ground.data.materials.append(make_mat("ground", (0.85, 0.85, 0.85), 0.8))
    return cam, ground


def aim(cam, target, dist, elev=30, azim=-35):
    e, a = math.radians(elev), math.radians(azim)
    cam.location = Vector(target) + Vector((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e))) * dist
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat('-Z', 'Y').to_euler()


# ---------------------------------------------------------------
DESIGNS = [
    ("A", "武甲山 段々鉢", design_A, (0.80, 0.80, 0.77)),
    ("B", "寺坂棚田 鉢", design_B, (0.45, 0.58, 0.30)),
    ("C", "あしがくぼ氷柱 鉢", design_C, (0.72, 0.87, 0.95)),
    ("D", "ぶどう棚 鉢", design_D, (0.42, 0.25, 0.55)),
]

cam, ground = setup_render()
capmat = make_mat("capsule", (1, 1, 1), 0.05, alpha=0.13)
soilmat = make_mat("soil", (0.30, 0.18, 0.10), 0.9)
seammat = make_mat("seam", (0.35, 0.35, 0.38), 0.4)
report = {}
built = []

for key, title, fn, col in DESIGNS:
    d = fn()
    pot, sau, cav = d["pot"], d["saucer"], d["cavity"]
    m = make_mat(key, col, 0.35, trans=0.55 if key == "C" else 0.0)
    pot.data.materials.append(m)
    if sau: sau.data.materials.append(m)
    cav.hide_render = True; cav.hide_viewport = True
    cap_ml = mesh_volume(cav) / 1000.0
    parts = [pot] + ([sau] if sau else [])
    fit = fit_capsule(parts)
    soil_max_ml = cap_ml / SOIL_EXPANSION
    # 例として入れる圧縮土（円柱）
    sd = min(2 * d["floor_r"] - 3, 36.0)
    sh = soil_max_ml * 1000 / (math.pi * (sd / 2) ** 2)
    soil = cylinder(key + "_soil", sd / 2, d["floor_z"], d["floor_z"] + sh, 64)
    soil.data.materials.append(soilmat)
    rep = dict(title=title, capacity_ml=round(cap_ml, 1), soil_max_ml=round(soil_max_ml, 1),
               soil_example=f"φ{sd:.0f}×{sh:.0f}mm", capsule=fit)
    xs = np.vstack([verts_np(o) for o in parts])
    rep["size_mm"] = [round(float(xs[:, 0].max() - xs[:, 0].min()), 1),
                      round(float(xs[:, 1].max() - xs[:, 1].min()), 1),
                      round(float(xs[:, 2].max() - xs[:, 2].min()), 1)]
    rep["pot"] = check_print(pot)
    if sau: rep["saucer"] = check_print(sau)
    report[key] = rep
    print(key, json.dumps(rep, ensure_ascii=False))
    built.append((key, parts, soil, fit))

# レンダリング
for o in scene.objects:
    if o.type == 'MESH' and o.name not in ("ground",):
        o.hide_render = True
capsule = None
for key, parts, soil, fit in built:
    for p in parts: p.hide_render = False
    cz = fit["center"][2]
    # 1) 斜め上
    ground.location.z = 0
    aim(cam, (0, 0, cz * 0.8), 150)
    scene.render.filepath = os.path.join(PREV, f"{key}_oblique.png")
    bpy.ops.render.render(write_still=True)
    # 2) カプセルと重ねる（土入り）
    soil.hide_render = False
    cx = fit["center"]
    sph_me = bpy.data.meshes.new("caps")
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=96, v_segments=48, radius=CAPSULE_OUTER_D / 2)
    bm.to_mesh(sph_me); bm.free()
    for f in sph_me.polygons: f.use_smooth = True
    capsule = bpy.data.objects.new("capsule_" + key, sph_me); scene.collection.objects.link(capsule)
    capsule.location = cx; capsule.data.materials.append(capmat)
    seam_me = bpy.data.meshes.new("seam")
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=96, radius1=CAPSULE_OUTER_D / 2 + 0.3,
                          radius2=CAPSULE_OUTER_D / 2 + 0.3, depth=1.2)
    bm.to_mesh(seam_me); bm.free()
    seam = bpy.data.objects.new("seam_" + key, seam_me); scene.collection.objects.link(seam)
    seam.location = cx; seam.data.materials.append(seammat)
    ground.location.z = cx[2] - CAPSULE_OUTER_D / 2
    aim(cam, cx, 190, elev=22)
    scene.render.filepath = os.path.join(PREV, f"{key}_capsule.png")
    bpy.ops.render.render(write_still=True)
    for o in (capsule, seam, soil): o.hide_render = True
    for p in parts: p.hide_render = True

# .blend 保存用に横に並べる
for i, (key, parts, soil, fit) in enumerate(built):
    for o in parts + [soil]:
        o.location.x += i * 90
        o.hide_render = False
ground.location.z = 0
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "step1_roughs.blend"))

# コンタクトシート（行=案、列=斜め/カプセル）
imgs = []
for key, *_ in built:
    row = []
    for kind in ("oblique", "capsule"):
        im = bpy.data.images.load(os.path.join(PREV, f"{key}_{kind}.png"))
        w, h = im.size
        px = np.array(im.pixels[:]).reshape(h, w, 4)
        row.append(px)
    imgs.append(np.concatenate(row, axis=1))
sheet = np.concatenate(imgs[::-1], axis=0)  # Blender の画像は下から
H_, W_ = sheet.shape[:2]
out = bpy.data.images.new("sheet", W_, H_)
out.pixels = sheet.ravel()
out.filepath_raw = os.path.join(PREV, "contact_sheet.png"); out.file_format = 'PNG'; out.save()

with open(os.path.join(OUT, "step1_report.json"), "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)
print("DONE")
