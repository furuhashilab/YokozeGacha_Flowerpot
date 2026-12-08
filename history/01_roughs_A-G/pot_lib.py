# 育てるガチャ 植木鉢 共通ライブラリ（パラメータ・メッシュ生成・チェック・レンダ設定）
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


def boolean_diff(ob, cutters, op='DIFFERENCE', material_mode='INDEX'):
    for c in cutters:
        mod = ob.modifiers.new("b", 'BOOLEAN')
        mod.operation = op; mod.object = c; mod.solver = 'EXACT'
        mod.material_mode = material_mode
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


def box3(name, x0, x1, y0, y1, z0, z1):
    ob = box(name, x1 - x0, y1 - y0, z0, z1)
    for v in ob.data.vertices:
        v.co.x += (x0 + x1) / 2; v.co.y += (y0 + y1) / 2
    return ob


def prism_xz(name, poly, y0, y1):
    """xz 平面の多角形を y 方向に押し出した立体"""
    bm = bmesh.new()
    f = [bm.verts.new((x, y0, z)) for x, z in poly]
    b = [bm.verts.new((x, y1, z)) for x, z in poly]
    n = len(poly)
    bm.faces.new(f); bm.faces.new(list(reversed(b)))
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((f[i], f[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); scene.collection.objects.link(ob)
    return ob


def drain_hole(ob, floor, grooves=False, cx=0.0, cy=0.0):
    c = cylinder(ob.name + "_hole", DRAIN_R - 0.03, -1, floor + 1, seg=40)
    rot = math.radians(2.3)   # 本体の頂点と重ならないよう少し回す（ブーリアンの縮退防止）
    for v in c.data.vertices:
        x, y = v.co.x, v.co.y
        v.co.x = x * math.cos(rot) - y * math.sin(rot) + cx
        v.co.y = x * math.sin(rot) + y * math.cos(rot) + cy
    cs = [c]
    if grooves:  # 底面の十字溝（平らな底のまま排水できる）
        cs.append(box3(ob.name + "_g1", -40, 40, cy - 1.5, cy + 1.5, -1, 1.5))
        cs.append(box3(ob.name + "_g2", cx - 1.5, cx + 1.5, -40, 40, -1, 1.5))
    boolean_diff(ob, cs)


# ---------------------------------------------------------------
# チェック
def verts_np(ob):
    n = len(ob.data.vertices)
    co = np.empty(n * 3); ob.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3) + np.array(ob.location)
    return co


def fit_capsule(objs):
    """カプセル内側（回転楕円体）に収まる最適な中心(x,y,z)と最小すき間を探す"""
    P = np.vstack([verts_np(o) for o in objs])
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

    rng = np.random.default_rng(0)
    Q = P[rng.choice(len(P), min(4000, len(P)), replace=False)]
    zs = np.linspace(P[:, 2].min(), P[:, 2].max(), 120)
    _, ox, oy, cz = search(Q, np.arange(-6, 6.01, 1.0), np.arange(-6, 6.01, 1.0), zs)
    m, ox, oy, cz = search(P, np.arange(ox - 1, ox + 1.01, 0.25), np.arange(oy - 1, oy + 1.01, 0.25),
                           np.linspace(cz - 1.5, cz + 1.5, 31))
    return dict(center=(float(ox), float(oy), float(cz)), clearance_mm=float(a * (1 - math.sqrt(m))))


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
    bg.inputs[0].default_value = (0.93, 0.93, 0.95, 1); bg.inputs[1].default_value = 0.45
    scene.world = w
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", 'SUN'))
    sun.data.energy = 4.5; sun.data.angle = math.radians(6)
    sun.rotation_euler = (math.radians(45), 0, math.radians(-50))
    scene.collection.objects.link(sun)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.data.lens = 50; cam.data.clip_start = 1; cam.data.clip_end = 5000
    scene.collection.objects.link(cam); scene.camera = cam
    g = bpy.data.meshes.new("ground")
    bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=4000); bm.to_mesh(g); bm.free()
    ground = bpy.data.objects.new("ground", g); scene.collection.objects.link(ground)
    ground.data.materials.append(make_mat("ground", (0.62, 0.62, 0.63), 0.8))
    return cam, ground


def aim(cam, target, dist, elev=30, azim=-35):
    e, a = math.radians(elev), math.radians(azim)
    cam.location = Vector(target) + Vector((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e))) * dist
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat('-Z', 'Y').to_euler()
