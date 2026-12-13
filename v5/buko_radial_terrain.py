# 国土地理院 標高タイル(DEM10B)から、武甲山の山頂を中心にした全方位（360°）の
# 「尾根・谷」の実データを計算する。v1〜v4 の C_GULLIES（手作業の正弦波）の代わりに、
# 実際の等高線が各方位でどれだけへこむ／出っぱるかを使う。
#
# 考え方:
#   山頂からの距離 r_near（尾根線に近い＝上の方）と r_far（裾に近い＝下の方）、
#   それぞれの円周上で標高を全方位ぶん求める → 谷では標高が下がり、尾根では上がる。
#   そのへこみ（谷）の位置・深さ・幅を両方の円で求め、
#     - 深さ ... モデルの C_GULLY_MAX に対する係数 k
#     - 位置 ... モデルの角度 t（北 = -Y）に変換した a0（r_near 側）
#     - ずれ ... 下るほど（r_near→r_far）角度がどれだけ動くか sh
#   として、既存の C_GULLIES と同じ形式 (a0, sh, wn, ww, k) で書き出す。
#
# 実行: <Blender同梱ではない通常の python3（numpy と ssl 証明書が必要）> buko_radial_terrain.py
import math, json, os, urllib.request
import numpy as np

Z = 14
LAT0, LAT1, LON0, LON1 = 35.90, 36.05, 139.03, 139.17
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "dem_cache")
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
            req = urllib.request.Request(url, headers={"User-Agent": "dem-radial-script"})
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


# 山頂を探す（範囲内の最高点）— buko_silhouette.py と同じ
sub_lat, sub_lon = (35.93, 35.98), (139.07, 139.13)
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


def elev_at(bearing_deg, dist_m):
    """山頂から方位 bearing_deg（0=北、時計回り）・距離 dist_m の標高"""
    b = math.radians(bearing_deg)
    lat = LAT_S + dist_m * math.cos(b) / M_LAT
    lon = LON_S + dist_m * math.sin(b) / M_LON
    return elev(lat, lon)


def bearing_to_model_angle(bearing_deg):
    """コンパス方位（0=北、東回り）→ モデルの角度 t（数学角、+X=東、-Y=北が正面）"""
    b = math.radians(bearing_deg)
    return math.atan2(-math.cos(b), math.sin(b))


def angdiff(a, b):
    return (a - b + math.pi) % (2 * math.pi) - math.pi


# ----------------------------------------------------------------------
# 全方位の標高プロファイル（2つの半径：山頂寄り r_near と裾寄り r_far）
N = 1440
bearings = np.linspace(0, 360, N, endpoint=False)
R_NEAR, R_FAR = 450.0, 1400.0   # 稜線寄り/裾寄りの代表半径（本当の武甲山のスケール, m）


def smooth_circular(h, w=3):
    hs = np.concatenate([h[-w:], h, h[:w]])
    k = np.ones(2 * w + 1) / (2 * w + 1)
    return np.convolve(hs, k, mode="valid")


h_near = smooth_circular(np.array([elev_at(b, R_NEAR) for b in bearings]))
h_far = smooth_circular(np.array([elev_at(b, R_FAR) for b in bearings]))
print("near elev range", np.nanmin(h_near), np.nanmax(h_near))
print("far  elev range", np.nanmin(h_far), np.nanmax(h_far))


def find_valleys(h, bearings, min_prom=3.0):
    """標高プロファイル h(方位) の谷（極小）を探す。周期配列として扱う。
    戻り値: [(方位deg, 深さ(近傍尾根比, m), 半幅deg)]"""
    n = len(h)
    hs = np.concatenate([h, h, h])  # 周期パディング
    valleys = []
    for i in range(n):
        j = i + n
        if not (hs[j] < hs[j - 1] and hs[j] <= hs[j + 1]):
            continue
        # 両側で標高が立ち上がる「尾根」までの比較的小さい方をそのピークの顕著さにする
        lo, hi = j - 1, j + 1
        while lo > j - n // 2 and hs[lo - 1] > hs[lo]:
            lo -= 1
        while hi < j + n // 2 and hs[hi + 1] > hs[hi]:
            hi += 1
        prom = min(hs[lo] - hs[j], hs[hi] - hs[j])
        if prom < min_prom:
            continue
        # 半幅: 深さの半分まで戻る角度
        half = hs[j] + prom * 0.5
        a = j
        while a > lo and hs[a] < half:
            a -= 1
        b_ = j
        while b_ < hi and hs[b_] < half:
            b_ += 1
        width_deg = (b_ - a) * (360.0 / n) / 2.0
        valleys.append((bearings[i], float(prom), float(max(3.0, width_deg))))
    # 近い方位どうしの重複（分解能のノイズ）をまとめる
    valleys.sort(key=lambda v: -v[1])
    kept = []
    for v in valleys:
        if all(abs(((v[0] - k[0] + 180) % 360) - 180) > 8 for k in kept):
            kept.append(v)
    return kept


valleys_near = find_valleys(h_near, bearings)
valleys_far = find_valleys(h_far, bearings)
print(f"{len(valleys_near)} valleys near, {len(valleys_far)} valleys far")

# 近い谷どうしを対応づけて、角度のずれ（下るほどどちらへ回るか）を実データから求める
GULLIES = []
for bd, prom, width in valleys_near:
    far_match = min(valleys_far, key=lambda v: abs(angdiff(math.radians(v[0]), math.radians(bd))), default=None)
    drift_deg = 0.0
    if far_match is not None and abs(angdiff(math.radians(far_match[0]), math.radians(bd))) < math.radians(40):
        drift_deg = math.degrees(angdiff(math.radians(far_match[0]), math.radians(bd)))
        prom = max(prom, far_match[1])
    a0 = bearing_to_model_angle(bd)
    a1 = bearing_to_model_angle(bd + drift_deg)
    sh = angdiff(a1, a0)
    half_w = math.radians(max(3.0, width))
    GULLIES.append(dict(bearing_deg=round(bd, 1), a0=round(a0, 4), sh=round(sh, 4),
                         half_width_rad=round(half_w, 4), prominence_m=round(prom, 1)))

GULLIES.sort(key=lambda g: -g["prominence_m"])
GULLIES = GULLIES[:10]
kmax = max(g["prominence_m"] for g in GULLIES)
for g in GULLIES:
    g["k"] = round(0.35 + 0.65 * (g["prominence_m"] / kmax) ** 0.5, 3)

out = dict(summit=best, r_near=R_NEAR, r_far=R_FAR, gullies=GULLIES)
with open(os.path.join(HERE, "buko_radial_terrain.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
print(f"wrote {len(GULLIES)} real gullies ->", os.path.join(HERE, "buko_radial_terrain.json"))
for g in GULLIES[:12]:
    print(f"  bearing {g['bearing_deg']:6.1f}°  prom {g['prominence_m']:5.1f}m  k={g['k']:.2f}  "
          f"a0={g['a0']:.3f} sh={g['sh']:.3f} hw={g['half_width_rad']:.3f}")
