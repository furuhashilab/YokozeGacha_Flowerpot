# 育てるガチャ 植木鉢 ステップ1 ラフ案 v2（横瀬町らしさ優先）
# 実行: blender -b --python gacha_pot_step1_v2.py -- <出力フォルダ>
import os, sys
_here = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(_here, "pot_lib.py"), encoding="utf-8").read())

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else _here
PREV = os.path.join(OUT, "previews_v2")
os.makedirs(PREV, exist_ok=True)

ident = lambda r, z, tag, t: r


def shift(ob, dx, dy):
    for v in ob.data.vertices:
        v.co.x += dx; v.co.y += dy


def interp(pts, x):
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return pts[0][1] if x < pts[0][0] else pts[-1][1]


# 武甲山の稜線：国土地理院 DEM10B から、山頂の北5km（横瀬町側の谷）から見た実際の形（buko_silhouette.py）
SIL_CROP_DEG = (-15.0, 19.0)   # 武甲山として切り出す方位の範囲（山頂方向=0）
SIL_BASE_DEG = 5.6             # この仰角より上を「山」として使う


def load_buko_sil(n=60):
    raw = json.load(open(os.path.join(_here, "buko_profile_raw.json"), encoding="utf-8"))["profile"]
    t0, t1 = (math.tan(math.radians(d)) for d in SIL_CROP_DEG)
    pts = [(x, y) for x, y in raw if t0 <= x <= t1]
    base = math.tan(math.radians(SIL_BASE_DEG))
    top = max(y for _, y in pts)
    out = []
    for k in range(n + 1):
        x = t0 + (t1 - t0) * k / n
        y = interp(pts, x)
        out.append((2 * (x - t0) / (t1 - t0) - 1, max(0.0, (y - base) / (top - base))))
    for _ in range(4):   # 細かいギザギザを軽くならす
        out = [out[0]] + [(out[k][0], 0.25 * out[k - 1][1] + 0.5 * out[k][1] + 0.25 * out[k + 1][1])
                          for k in range(1, len(out) - 1)] + [out[-1]]
    out[0] = (out[0][0], 0.0); out[-1] = (out[-1][0], 0.0)
    return out


BUKO_SIL = load_buko_sil()


# ---------------------------------------------------------------
# 案E 武甲山そのもの（実際の稜線＋正面に採掘のベンチ）
def design_E():
    n, th = 6, 5.0
    Hr, floor, ext = n * th, 3.5, 24.0
    a, b, yc = 27.0, 25.0, 1.5          # 山すその楕円（後ろ寄り）
    ccx, ccy, rc = 0.0, -1.5, 15.5       # 植える穴
    peak_h = 15.0                        # 縁から山頂までの高さ（実際の比率の約1.6倍に強調）
    bench_d, bench_h = 0.7, 3.5          # 山の正面のベンチ（奥行き・高さ）

    def rho(t):
        c, s_ = math.cos(t), math.sin(t)
        A = c * c / a ** 2 + s_ * s_ / b ** 2
        B = s_ * yc / b ** 2
        C = yc ** 2 / b ** 2 - 1
        return (B + math.sqrt(B * B - A * C)) / A

    wf = lambda t: max(0.0, -math.sin(t)) ** 1.5
    lean = lambda t: 0.15 * wf(t) + 0.6 * (1 - wf(t))
    bench = lambda t: 0.45 * wf(t) + 0.15 * (1 - wf(t))

    def rfun(r, z, tag, t):
        i = tag[1]
        zz = min(z, Hr)
        frac = (zz - i * th) / th
        r0 = rho(t) - i * (lean(t) + bench(t)) - lean(t) * frac
        if z > Hr:
            r0 -= 0.05 * (z - Hr)
        return r0

    pts = [(0, 0, 'c')]
    for i in range(n):
        z1 = (i + 1) * th if i < n - 1 else Hr + ext
        pts += [(1.0, i * th, ('o', i)), (1.0, z1, ('o', i))]
    pts += [(0, Hr + ext, 'c')]
    pot = revolve("E_pot", pts, rfun)
    sil = [(x * 23, Hr + h * peak_h) for x, h in BUKO_SIL]
    cutters = [prism_xz("E_sky", [(-40, Hr)] + sil[1:-1] + [(40, Hr), (40, Hr + 60), (-40, Hr + 60)], -40, 40),
               box3("E_front", -40, 40, -40, ccy + 1.0, Hr, Hr + 60)]
    # 山の正面＝穴を囲む円弧状のベンチ（上の段ほど奥へ下がる＝採掘場の段）
    k = 0
    while Hr + k * bench_h < Hr + peak_h + 1:
        c = cylinder(f"E_bench{k}", rc + 0.6 + k * bench_d, Hr + k * bench_h, Hr + (k + 1) * bench_h, seg=128)
        shift(c, ccx, ccy); cutters.append(c)
        k += 1
    c = cylinder("E_bench_top", rc + 0.6 + k * bench_d, Hr + k * bench_h, Hr + 60, seg=128)
    shift(c, ccx, ccy); cutters.append(c)
    c = cylinder("E_hole", rc, floor, Hr + 1.0, seg=128)
    shift(c, ccx, ccy); cutters.append(c)
    boolean_diff(pot, cutters)
    drain_hole(pot, floor, grooves=True, cx=ccx, cy=ccy)
    cav = revolve("E_cav", [(0, floor, 'c'), (rc, floor, 'k'), (rc, Hr, 'k'), (0, Hr, 'c')], ident, seg=128)
    shift(cav, ccx, ccy)
    return dict(pot=pot, saucer=None, cavity=cav, floor_z=floor, floor_r=rc, soil_xy=(ccx, ccy), azim=-82)


# 案F 寺坂棚田から見た武甲山（棚田の丘＋縁の後ろに武甲山のシルエット）
def design_F(plate_mat_index=1):
    n, th = 6, 5.0
    Hr, floor, rb, step, lean = n * th, 3.5, 27.5, 1.2, 0.3
    lip_h, lip_w = 0.7, 0.5               # 田んぼのあぜ
    wave = lambda i, t: (1.6 * math.sin(2 * t + 0.5 + 0.15 * i) + 0.9 * math.sin(3 * t + 1.0 + 0.25 * i)
                         + 0.5 * math.sin(5 * t + 0.2 * i))

    def outer(i, z, t):
        frac = (z - i * th) / th
        return rb - i * (step + lean) + wave(i, t) - lean * frac

    def rfun(r, z, tag, t):
        if tag == 'in':
            return r
        if tag[0] == 'lip':      # あぜ：段の外周から lip_w 内側
            return outer(tag[1], (tag[1] + 1) * th, t) - (lip_w if tag[2] else 0.0)
        return outer(tag[1], z, t)

    top_min = min(outer(n - 1, Hr, 2 * math.pi * k / 720) for k in range(720))
    rin = top_min - 2.2
    pts = [(0, 0, 'c')]
    for i in range(n):
        z1 = (i + 1) * th
        pts += [(1.0, i * th, ('o', i)), (1.0, z1, ('o', i))]
    pts += [(rin, Hr, 'in'), (rin, floor, 'in'), (0, floor, 'c')]
    pot = revolve("F_pot", pts, rfun)
    drain_hole(pot, floor, grooves=True)

    # 武甲山のシルエット板（縁の後ろ半分に立つ、厚さ約2mm）
    t0, t1, K, ph = math.radians(22), math.radians(158), 160, 12.5
    bm = bmesh.new()
    ring = []
    for k in range(K + 1):
        t = t0 + (t1 - t0) * k / K
        u = math.cos(t) / math.cos(t0)              # 右(+X)=1, 左=-1（正面から見て）
        h = max(0.8, interp(BUKO_SIL, u) * ph)
        ri = rin + 0.4
        ro = min(rin + 2.3, outer(n - 1, Hr, t) - 0.4)
        c, s = math.cos(t), math.sin(t)
        ring.append([bm.verts.new((ri * c, ri * s, Hr - 1)), bm.verts.new((ro * c, ro * s, Hr - 1)),
                     bm.verts.new((ro * c, ro * s, Hr + h)), bm.verts.new((ri * c, ri * s, Hr + h))])
    for k in range(K):
        A, B = ring[k], ring[k + 1]
        for q in range(4):
            r_ = (q + 1) % 4
            bm.faces.new((A[q], A[r_], B[r_], B[q]))
    bm.faces.new(ring[0]); bm.faces.new(list(reversed(ring[-1])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("F_plate"); bm.to_mesh(me); bm.free()
    plate = bpy.data.objects.new("F_plate", me); scene.collection.objects.link(plate)
    pot.data.materials.append(make_mat("F0", (0.42, 0.58, 0.28), 0.35))
    plate.data.materials.append(make_mat("F1", (0.50, 0.55, 0.62), 0.35))
    boolean_diff(pot, [plate], op='UNION', material_mode='TRANSFER')
    cav = revolve("F_cav", [(0, floor, 'c'), (rin, floor, 'in'), (rin, Hr, 'in'), (0, Hr, 'c')], ident)
    return dict(pot=pot, saucer=None, cavity=cav, floor_z=floor, floor_r=rin, soil_xy=(0, 0), azim=-82, colored=True)


# 案G あしがくぼの氷柱（岩肌から長さのちがう氷柱が垂れる）
def design_G():
    H, rb, rt, floor = 38.0, 23.0, 24.5, 2.5
    rnd = random.Random(11)
    NT, NZ = 14, 5
    grid = [[rnd.uniform(0, 1) for _ in range(NZ)] for _ in range(NT)]

    def rock(z, t):  # 岩肌の面（外側に0〜0.9mm）
        u = (t % (2 * math.pi)) / (2 * math.pi) * NT
        i0 = int(u) % NT; i1 = (i0 + 1) % NT; fu = u - int(u)
        v = z / H * (NZ - 1); j0 = min(int(v), NZ - 2); fv = v - j0
        g = (grid[i0][j0] * (1 - fu) * (1 - fv) + grid[i1][j0] * fu * (1 - fv)
             + grid[i0][j0 + 1] * (1 - fu) * fv + grid[i1][j0 + 1] * fu * fv)
        return 0.9 * g * min(1.0, z / 2.0)

    ribs = []
    for k in range(26):
        phi = rnd.uniform(0, 2 * math.pi)
        front = max(0.0, -math.sin(phi))
        L = rnd.uniform(8, 20) + 14 * front * rnd.random()
        ribs.append((phi, min(L, H - 3), rnd.uniform(2.4, 4.0), rnd.uniform(0.07, 0.15)))

    def icicle(z, t):
        d = 0.0
        for phi, L, A, w in ribs:
            dt = (t - phi + math.pi) % (2 * math.pi) - math.pi
            if abs(dt) >= w:
                continue
            s = (z - (H - L)) / L
            if s <= 0:
                continue
            ang = math.cos(0.5 * math.pi * dt / w) ** 2
            top = min(1.0, (H - z) / 2.0)
            d = max(d, A * min(1.0, s) ** 0.5 * ang * top)
        return d

    def rfun(r, z, tag, t):
        if tag == 'o':
            return r + max(rock(z, t), icicle(z, t))
        return r

    pts = [(0, 0, 'c'), (rb, 0, 'o'), (rt, H, 'o'), (rt - WALL, H, 'in'), (rb - WALL, floor, 'in'), (0, floor, 'c')]
    pot = revolve("G_pot", pts, rfun)
    cav = revolve("G_cav", [(0, floor, 'c'), (rb - WALL, floor, 'in'), (rt - WALL, H, 'in'), (0, H, 'c')], ident)
    return dict(pot=pot, saucer=None, cavity=cav, floor_z=floor, floor_r=rb - WALL, soil_xy=(0, 0), azim=-60)


# ---------------------------------------------------------------
DESIGNS = [
    ("E", "武甲山そのもの", design_E, [(0.86, 0.86, 0.82)]),
    ("F", "寺坂棚田から見た武甲山", design_F, [(0.42, 0.58, 0.28), (0.50, 0.55, 0.62)]),
    ("G", "あしがくぼの氷柱", design_G, [(0.75, 0.88, 0.96)]),
]

cam, ground = setup_render()
capmat = make_mat("capsule", (1, 1, 1), 0.05, alpha=0.13)
soilmat = make_mat("soil", (0.30, 0.18, 0.10), 0.9)
seammat = make_mat("seam", (0.35, 0.35, 0.38), 0.4)
report = {}
built = []

for key, title, fn, cols in DESIGNS:
    d = fn()
    pot, cav = d["pot"], d["cavity"]
    if not d.get("colored"):
      pot.data.materials.clear()
      for j, col in enumerate(cols):
        pot.data.materials.append(make_mat(f"{key}{j}", col, 0.35, trans=0.45 if key == "G" else 0.0))
    cav.hide_render = True; cav.hide_viewport = True
    cap_ml = mesh_volume(cav) / 1000.0
    parts = [pot]
    fit = fit_capsule(parts)
    soil_max_ml = cap_ml / SOIL_EXPANSION
    sd = min(2 * d["floor_r"] - 3, 36.0)
    sh = soil_max_ml * 1000 / (math.pi * (sd / 2) ** 2)
    soil = cylinder(key + "_soil", sd / 2, d["floor_z"], d["floor_z"] + sh, 64)
    shift(soil, *d["soil_xy"])
    soil.data.materials.append(soilmat)
    xs = verts_np(pot)
    rep = dict(title=title, capacity_ml=round(cap_ml, 1), soil_max_ml=round(soil_max_ml, 1),
               soil_example=f"φ{sd:.0f}×{sh:.0f}mm", capsule=fit,
               size_mm=[round(float(xs[:, i].max() - xs[:, i].min()), 1) for i in range(3)])
    rep["pot"] = check_print(pot)
    report[key] = rep
    print(key, json.dumps(rep, ensure_ascii=False))
    built.append((key, parts, soil, fit, d["azim"]))

for o in scene.objects:
    if o.type == 'MESH' and o.name != "ground":
        o.hide_render = True
for key, parts, soil, fit, azim in built:
    for p in parts: p.hide_render = False
    cx = fit["center"]
    ground.location.z = 0
    aim(cam, (0, 0, cx[2] * 0.9), 150, elev=24, azim=azim)
    scene.render.filepath = os.path.join(PREV, f"{key}_oblique.png")
    bpy.ops.render.render(write_still=True)
    soil.hide_render = False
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
    aim(cam, cx, 190, elev=22, azim=azim)
    scene.render.filepath = os.path.join(PREV, f"{key}_capsule.png")
    bpy.ops.render.render(write_still=True)
    for o in (capsule, seam, soil): o.hide_render = True
    for p in parts: p.hide_render = True

for i, (key, parts, soil, fit, azim) in enumerate(built):
    for o in parts + [soil]:
        o.location.x += i * 90
        o.hide_render = False
ground.location.z = 0
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "step1_v2_roughs.blend"))

rows = []
for key, *_ in built:
    row = []
    for kind in ("oblique", "capsule"):
        im = bpy.data.images.load(os.path.join(PREV, f"{key}_{kind}.png"))
        w, h = im.size
        row.append(np.array(im.pixels[:]).reshape(h, w, 4))
    rows.append(np.concatenate(row, axis=1))
sheet = np.concatenate(rows[::-1], axis=0)
out = bpy.data.images.new("sheet", sheet.shape[1], sheet.shape[0])
out.pixels = sheet.ravel()
out.filepath_raw = os.path.join(PREV, "contact_sheet.png"); out.file_format = 'PNG'; out.save()
with open(os.path.join(OUT, "step1_v2_report.json"), "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)
print("DONE")
