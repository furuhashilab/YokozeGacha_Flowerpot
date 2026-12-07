# 国土地理院 DEM10B の地形を Blender で立体にし、横瀬駅付近から武甲山を見た「参考画像」を作る
# 実行: blender -b --python buko_reference_view.py
# 出力: reference_from_yokoze.png（地形は高さの強調なし＝実際の見え方）
import bpy, bmesh, math, os, json, urllib.request
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "dem_cache")   # 標高タイルの置き場（無いタイルは国土地理院から取得）
Z = 14
VIEW = (35.98695, 139.09914)          # 横瀬駅付近（概略）
EYE = 1.6
LAT_RANGE = (35.900, 35.984)
LON_RANGE = (139.035, 139.165)
STEP_M = 30.0

_tiles = {}


def tile(x, y):
    if (x, y) not in _tiles:
        fn = os.path.join(CACHE, f"{Z}_{x}_{y}.txt")
        if not os.path.exists(fn):
            os.makedirs(CACHE, exist_ok=True)
            url = f"https://cyberjapandata.gsi.go.jp/xyz/dem/{Z}/{x}/{y}.txt"
            req = urllib.request.Request(url, headers={"User-Agent": "dem-terrain-script"})
            with urllib.request.urlopen(req, timeout=30) as r, open(fn, "wb") as f:
                f.write(r.read())
        rows = open(fn, encoding="utf-8").read().strip().splitlines()
        _tiles[(x, y)] = np.array([[float(v) if v != "e" else np.nan for v in r.split(",")] for r in rows])
    return _tiles[(x, y)]


def elev(lat, lon):
    n = 2 ** Z * 256
    gx = (lon + 180) / 360 * n - 0.5
    lr = math.radians(lat)
    gy = (1 - math.log(math.tan(lr) + 1 / math.cos(lr)) / math.pi) / 2 * n - 0.5
    i, j = math.floor(gx), math.floor(gy); fx, fy = gx - i, gy - j

    def raw(a, b):
        return tile(a // 256, b // 256)[b % 256, a % 256]
    return (raw(i, j) * (1 - fx) * (1 - fy) + raw(i + 1, j) * fx * (1 - fy)
            + raw(i, j + 1) * (1 - fx) * fy + raw(i + 1, j + 1) * fx * fy)


M_LAT = 111320.0
M_LON = 111320.0 * math.cos(math.radians(VIEW[0]))
vh = elev(*VIEW) + EYE
ys = np.arange((LAT_RANGE[0] - VIEW[0]) * M_LAT, (LAT_RANGE[1] - VIEW[0]) * M_LAT, STEP_M)
xs = np.arange((LON_RANGE[0] - VIEW[1]) * M_LON, (LON_RANGE[1] - VIEW[1]) * M_LON, STEP_M)

for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob)
scene = bpy.context.scene
bm = bmesh.new()
grid = []
for y in ys:
    row = []
    for x in xs:
        h = elev(VIEW[0] + y / M_LAT, VIEW[1] + x / M_LON)
        d2 = x * x + y * y
        h -= d2 / (2 * 6371000) * 0.87          # 地球の丸みと大気差
        row.append(bm.verts.new((x, y, h)))
    grid.append(row)
for a in range(len(ys) - 1):
    for b in range(len(xs) - 1):
        bm.faces.new((grid[a][b], grid[a][b + 1], grid[a + 1][b + 1], grid[a + 1][b]))
me = bpy.data.meshes.new("terrain"); bm.to_mesh(me); bm.free()
terrain = bpy.data.objects.new("terrain", me); scene.collection.objects.link(terrain)
for p in me.polygons: p.use_smooth = True

m = bpy.data.materials.new("t"); nt = m.node_tree; nt.nodes.clear()
b = nt.nodes.new("ShaderNodeBsdfPrincipled")
nt.links.new(b.outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs[0])
b.inputs["Base Color"].default_value = (0.42, 0.50, 0.40, 1); b.inputs["Roughness"].default_value = 0.9
me.materials.append(m)

w = bpy.data.worlds.new("W"); nt = w.node_tree; nt.nodes.clear()
bg = nt.nodes.new("ShaderNodeBackground"); bg.inputs[0].default_value = (0.75, 0.84, 0.95, 1); bg.inputs[1].default_value = 0.8
nt.links.new(bg.outputs[0], nt.nodes.new("ShaderNodeOutputWorld").inputs[0]); scene.world = w
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", 'SUN')); sun.data.energy = 3.0
sun.rotation_euler = (math.radians(55), 0, math.radians(110)); scene.collection.objects.link(sun)

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); scene.collection.objects.link(cam); scene.camera = cam
cam.data.sensor_fit = 'HORIZONTAL'; cam.data.angle = math.radians(70); cam.data.clip_start = 5; cam.data.clip_end = 30000
cam.location = (0, 0, vh)
az = math.radians(3.0); pitch = math.radians(6.0)      # 少し西（右）寄り・少し上を見る
d = Vector((math.sin(az) * math.cos(pitch), -math.cos(az) * math.cos(pitch), math.sin(pitch)))
cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()

scene.render.engine = 'CYCLES'; scene.cycles.device = 'CPU'; scene.cycles.samples = 32; scene.cycles.use_denoising = True
scene.render.resolution_x, scene.render.resolution_y = 1600, 700
scene.render.filepath = os.path.join(HERE, "reference_from_yokoze.png")
bpy.ops.render.render(write_still=True)
print("DONE", vh)
