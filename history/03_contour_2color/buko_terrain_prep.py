# 国土地理院 標高タイル(DEM10B)から、武甲山の周辺を等間隔の格子(東西×南北)にして保存する
# 実行: <Blender同梱python> buko_terrain_prep.py
# 出力: buko_terrain.json  （x: 東が+、y: 北が+、単位 m、山頂が原点）
import math, json, os, urllib.request
import numpy as np

Z = 14
HALF_M = 3200.0      # 山頂から ±この距離まで
STEP_M = 20.0        # 格子の間隔
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "..", "step1", "dem_cache")
if not os.path.isdir(CACHE):
    CACHE = os.path.join(HERE, "dem_cache")
os.makedirs(CACHE, exist_ok=True)


def tile(x, y):
    fn = os.path.join(CACHE, f"{Z}_{x}_{y}.txt")
    if not os.path.exists(fn):
        url = f"https://cyberjapandata.gsi.go.jp/xyz/dem/{Z}/{x}/{y}.txt"
        req = urllib.request.Request(url, headers={"User-Agent": "dem-terrain-script"})
        with urllib.request.urlopen(req, timeout=30) as r, open(fn, "wb") as f:
            f.write(r.read())
    rows = open(fn, encoding="utf-8").read().strip().splitlines()
    return np.array([[float(v) if v != "e" else np.nan for v in row.split(",")] for row in rows])


_tiles = {}


def gpix(lat, lon):
    n = 2 ** Z * 256
    gx = (lon + 180) / 360 * n
    lr = math.radians(lat)
    gy = (1 - math.log(math.tan(lr) + 1 / math.cos(lr)) / math.pi) / 2 * n
    return gx, gy


def raw(gx, gy):
    tx, ty = int(gx // 256), int(gy // 256)
    if (tx, ty) not in _tiles:
        _tiles[(tx, ty)] = tile(tx, ty)
    return _tiles[(tx, ty)][int(gy) % 256, int(gx) % 256]


def elev(lat, lon):
    gx, gy = gpix(lat, lon)
    gx -= 0.5; gy -= 0.5
    i, j = math.floor(gx), math.floor(gy)
    fx, fy = gx - i, gy - j
    q = [[raw(i, j), raw(i + 1, j)], [raw(i, j + 1), raw(i + 1, j + 1)]]
    return (q[0][0] * (1 - fx) * (1 - fy) + q[0][1] * fx * (1 - fy) + q[1][0] * (1 - fx) * fy + q[1][1] * fx * fy)


# 山頂を探す
best = (-1, 0, 0)
for la in np.arange(35.940, 35.965, 0.0002):
    for lo in np.arange(139.085, 139.110, 0.0002):
        h = elev(la, lo)
        if h > best[0]:
            best = (h, la, lo)
H0, LAT0, LON0 = best
M_LAT = 111320.0
M_LON = 111320.0 * math.cos(math.radians(LAT0))
xs = np.arange(-HALF_M, HALF_M + 0.1, STEP_M)
grid = np.zeros((len(xs), len(xs)))
for j, y in enumerate(xs):
    for i, x in enumerate(xs):
        grid[j, i] = elev(LAT0 + y / M_LAT, LON0 + x / M_LON)
print("summit", best, "grid", grid.shape, "min", np.nanmin(grid), "max", np.nanmax(grid))
json.dump(dict(source="国土地理院 標高タイル DEM10B (zoom 14)", summit=dict(elev=H0, lat=LAT0, lon=LON0),
               step_m=STEP_M, half_m=HALF_M, note="grid[j][i]: y=北(+), x=東(+), 山頂が原点, 単位m",
               grid=np.round(grid, 1).tolist()),
          open(os.path.join(HERE, "buko_terrain.json"), "w", encoding="utf-8"))
