# 国土地理院 標高タイル(DEM10B)から、北側（横瀬町側）から見た武甲山の稜線を計算する
# 実行: <Blender同梱python> buko_silhouette.py
import math, json, os, urllib.request
import numpy as np

Z = 14
LAT0, LAT1, LON0, LON1 = 35.90, 36.05, 139.03, 139.17   # 取得範囲
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "dem_cache")   # 標高タイルの置き場（無いタイルは国土地理院から取得）
os.makedirs(CACHE, exist_ok=True)


def tile_xy(lat, lon):
    n = 2 ** Z
    x = (lon + 180) / 360 * n
    lr = math.radians(lat)
    y = (1 - math.log(math.tan(lr) + 1 / math.cos(lr)) / math.pi) / 2 * n
    return x, y


def px_to_latlon(gx, gy):
    n = 2 ** Z * 256
    lon = gx / n * 360 - 180
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * gy / n))))
    return lat, lon


x0, y0 = tile_xy(LAT1, LON0)
x1, y1 = tile_xy(LAT0, LON1)
tx = range(int(x0), int(x1) + 1)
ty = range(int(y0), int(y1) + 1)
grid = np.full((len(ty) * 256, len(tx) * 256), np.nan)
for j, y in enumerate(ty):
    for i, x in enumerate(tx):
        fn = os.path.join(CACHE, f"{Z}_{x}_{y}.txt")
        if not os.path.exists(fn):
            url = f"https://cyberjapandata.gsi.go.jp/xyz/dem/{Z}/{x}/{y}.txt"
            req = urllib.request.Request(url, headers={"User-Agent": "dem-silhouette-script"})
            with urllib.request.urlopen(req, timeout=30) as r, open(fn, "wb") as f:
                f.write(r.read())
        rows = open(fn, encoding="utf-8").read().strip().splitlines()
        a = np.array([[float(v) if v != "e" else np.nan for v in row.split(",")] for row in rows])
        grid[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256] = a
gx0, gy0 = tx[0] * 256, ty[0] * 256


def elev(lat, lon):
    n = 2 ** Z
    gx = (lon + 180) / 360 * n * 256 - gx0
    lr = math.radians(lat)
    gy = (1 - math.log(math.tan(lr) + 1 / math.cos(lr)) / math.pi) / 2 * n * 256 - gy0
    i, j = int(gx), int(gy)
    fx, fy = gx - i, gy - j
    q = grid[j:j + 2, i:i + 2]
    if q.shape != (2, 2) or np.isnan(q).any():
        return np.nan
    return (q[0, 0] * (1 - fx) * (1 - fy) + q[0, 1] * fx * (1 - fy) + q[1, 0] * (1 - fx) * fy + q[1, 1] * fx * fy)


# 山頂を探す（範囲内の最高点）
sub_lat = (35.93, 35.98); sub_lon = (139.07, 139.13)
best = (-1, 0, 0)
for jj in range(grid.shape[0]):
    for ii in range(grid.shape[1]):
        h = grid[jj, ii]
        if np.isnan(h) or h <= best[0]:
            continue
        lat, lon = px_to_latlon(gx0 + ii + 0.5, gy0 + jj + 0.5)
        if sub_lat[0] < lat < sub_lat[1] and sub_lon[0] < lon < sub_lon[1]:
            best = (h, lat, lon)
H_SUM, LAT_S, LON_S = best
print("summit", best)

M_LAT = 111320.0
M_LON = 111320.0 * math.cos(math.radians(LAT_S))
DIST = float(os.environ.get("VIEW_DIST_M", "5000"))
BEAR = float(os.environ.get("VIEW_BEARING_DEG", "0"))     # 山頂から見た視点の方位（0=北）
vlat = LAT_S + DIST * math.cos(math.radians(BEAR)) / M_LAT
vlon = LON_S + DIST * math.sin(math.radians(BEAR)) / M_LON
vh = elev(vlat, vlon) + 1.6
print("viewpoint", vlat, vlon, vh)

az0 = math.degrees(math.atan2((LON_S - vlon) * M_LON, (LAT_S - vlat) * M_LAT))
prof = []
for k in range(-160, 161):
    da = k * 0.25
    az = math.radians(az0 + da)
    best_ang = -1e9
    for d in np.arange(300, 15000, 15):
        la = vlat + d * math.cos(az) / M_LAT
        lo = vlon + d * math.sin(az) / M_LON
        h = elev(la, lo)
        if np.isnan(h):
            break
        h -= d * d / (2 * 6371000) * 0.87   # 地球の丸みと大気差
        ang = math.atan2(h - vh, d)
        best_ang = max(best_ang, ang)
    prof.append((math.tan(math.radians(da)), math.tan(best_ang)))
prof = np.array(prof)
print("profile (deg offset, elevation deg):")
for k in range(0, len(prof), 8):
    print(f"{math.degrees(math.atan(prof[k,0])):6.1f} {math.degrees(math.atan(prof[k,1])):6.2f} " + "#" * int(max(0, math.degrees(math.atan(prof[k,1]))) * 3))
json.dump(dict(summit=best, viewpoint=(vlat, vlon, vh), bearing=BEAR, dist=DIST, profile=prof.tolist()),
          open(os.path.join(HERE, "buko_profile_raw.json"), "w"), indent=1)
