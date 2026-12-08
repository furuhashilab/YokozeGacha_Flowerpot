import math, os, sys
SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data_v6", "gacha_pot_buko_v6.py")
src = open(SRC, encoding="utf-8").read(); src = src[:src.index("def inner_profile")]
sys.argv = ["x", "--", os.path.join(os.environ.get("TEMP", "."), "v7_dummy")]
g = {"__file__": SRC}; exec(compile(src, SRC, "exec"), g)
RIM_H = g["RIM_H"]; PFY = g["PEAK_FRONT_Y"]
for z in (RIM_H, RIM_H + 2, RIM_H + 5):
    pts = [(g["outer_r"](z, t) * math.cos(t), g["outer_r"](z, t) * math.sin(t)) for t in [k * math.pi / 360 for k in range(-720, 720)]]
    back = [p for p in pts if p[1] >= PFY]
    print("z=%.1f x range at y>=%.1f: %.2f .. %.2f" % (z, PFY, min(p[0] for p in back), max(p[0] for p in back)))
print("PEAK_H", g["PEAK_H"], "PEAK_HALF_W", g["PEAK_HALF_W"], "PEAK_MIN_H", g["PEAK_MIN_H"])
