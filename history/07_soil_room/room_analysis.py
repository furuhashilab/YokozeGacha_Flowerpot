# v5(=GitHub v2) の外形のまま、植える穴を下ほど広げたときの余裕と容量を計算する（モデルは作らない）
import math, os, sys, json
import numpy as np
SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data_v5", "gacha_pot_buko_v5.py")
src = open(SRC, encoding="utf-8").read()
src = src[:src.index("def text_cutter")]
sys.argv = ["x", "--", os.path.join(os.environ.get("TEMP", "."), "v6_dummy")]
g = {"__file__": SRC}
exec(compile(src, SRC, "exec"), g)
_outer_r0, hole_r = g["outer_r"], g["hole_r"]
HEM_GROW = float(os.environ.get("HEM_GROW", "2.5"))   # 底のふちを片側この量だけ外へ（実測: 直径で5mm広げられる）
HEM_Z = float(os.environ.get("HEM_Z", "15.0"))        # この高さで広げる量が 0 に戻る
def outer_r(z, t):
    r = _outer_r0(z, t)
    if z < HEM_Z:
        r += HEM_GROW * (1 - z / HEM_Z) ** 1.5
    return r
HOLE_R, HOLE_Y, FLOOR, RIM_H = g["HOLE_R"], g["HOLE_Y"], g["FLOOR"], g["RIM_H"]
TEXT_Z, TEXT_DEPTH, TEXT_SLANT = g["TEXT_Z"], g["TEXT_DEPTH"], g["TEXT_SLANT"]
WALL = float(os.environ.get("WALL", "2.0"))
NT = 360
ts = np.linspace(-math.pi, math.pi, NT, endpoint=False)
zs = np.arange(FLOOR, RIM_H + 1e-6, 0.5)

def outer_pts(z, gully_mul):
    g["C_GULLY_MAX"] = 5.5 * gully_mul
    pts = []
    for t in ts:
        r = outer_r(z, t)
        # 文字の溝（正面、TEXT_Z±4.5）：外側を溝の分だけ内側に（奥ほど下がる分も見込んで +0.5）
        d = abs(((t + math.pi / 2) + math.pi) % (2 * math.pi) - math.pi)
        if d < 0.95 and abs(z - TEXT_Z) < 4.5 + TEXT_DEPTH * TEXT_SLANT:
            r -= TEXT_DEPTH + 0.5
        pts.append((r * math.cos(t), r * math.sin(t)))
    return np.array(pts)

phis = np.linspace(-math.pi, math.pi, 180, endpoint=False)
def room_by_dir(P):
    """穴の中心から方向 phi に、外側の面まで（壁 WALL を残して）どこまで広げられるか"""
    c = np.array([0.0, HOLE_Y]); v = P - c
    ang = np.arctan2(v[:, 1], v[:, 0]); dist = np.hypot(v[:, 0], v[:, 1])
    out = []
    for p in phis:
        # 方向 p の半径方向の帯（±10°）にある外側の点の中で、p 方向への射影が最も近いもの → 保守的
        da = np.abs((ang - p + math.pi) % (2 * math.pi) - math.pi)
        m = da < math.radians(25)
        # 中心から距離 R の円弧上の点が外側の面から WALL 以上離れる条件を、点ごとの距離で見る
        out.append(dist[m].min())
    return np.array(out)

def profile(gully_mul, mode):
    rows = []
    for z in zs:
        P = outer_pts(z, gully_mul)
        c = np.array([0.0, HOLE_Y])
        if mode == "circle":
            rmax = np.hypot(P[:, 0] - c[0], P[:, 1] - c[1]).min() - WALL
            rows.append(np.full(len(phis), rmax))
        else:
            # 方向ごと: 半径 R の点 c+R(cos,sin) と外側の点群の最短距離 >= WALL となる最大 R
            res = []
            for p in phis:
                u = np.array([math.cos(p), math.sin(p)])
                lo, hi = HOLE_R - 3, 40.0
                for _ in range(30):
                    mid = (lo + hi) / 2; q = c + mid * u
                    tq = math.atan2(q[1], q[0]); k = int(round((tq + math.pi) / (2 * math.pi) * NT)) % NT
                    inside = math.hypot(q[0], q[1]) < math.hypot(P[k, 0], P[k, 1])
                    if inside and np.hypot(P[:, 0] - q[0], P[:, 1] - q[1]).min() >= WALL: lo = mid
                    else: hi = mid
                res.append(lo)
            rows.append(np.array(res))
    R = np.array(rows)                       # [z, phi] 上限
    # 縁（RIM_H）は今の穴のまま。下へ 1mm 下りるごとに最大 1mm 広げられる（45°）
    out = np.zeros_like(R)
    out[-1] = np.minimum(R[-1], HOLE_R)
    for k in range(len(zs) - 2, -1, -1):
        out[k] = np.minimum(R[k], out[k + 1] + (zs[k + 1] - zs[k]))
        out[k] = np.maximum(out[k], np.minimum(HOLE_R, R[k]))
    return R, out

def vol(out):
    dphi = 2 * math.pi / len(phis); dz = zs[1] - zs[0]
    a = (0.5 * out ** 2 * dphi).sum(axis=1)          # 断面積
    return float(np.trapz(a, zs) / 1000.0), a

res = {}
for name, gm, mode in [("now_cyl", 1.0, None), ("A_circle", 1.0, "circle"), ("B_follow_keepgully", 1.0, "follow"),
                       ]:
    if mode is None:
        v = math.pi * HOLE_R ** 2 * (RIM_H - FLOOR) / 1000; res[name] = dict(ml=round(v, 2)); continue
    R, out = profile(gm, mode)
    v, a = vol(out)
    res[name] = dict(ml=round(v, 2), r_floor_min=round(float(out[0].min()), 2), r_floor_max=round(float(out[0].max()), 2),
                     r_mid_min=round(float(out[len(zs)//2].min()), 2), r_mid_max=round(float(out[len(zs)//2].max()), 2))
    np.save(os.path.join(os.path.dirname(os.path.abspath(__file__)), f"prof_{name}_h{HEM_GROW}.npy"), out)
    print(name, res[name], flush=True)
np.save(os.path.join(os.path.dirname(os.path.abspath(__file__)), "prof_zs.npy"), zs)
np.save(os.path.join(os.path.dirname(os.path.abspath(__file__)), "prof_phis.npy"), phis)
print(json.dumps(res, ensure_ascii=False, indent=1))
