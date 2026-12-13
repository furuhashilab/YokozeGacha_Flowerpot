"""Original gyosho lettering. Units are tenths of an em, y up.
Generate closed pen envelopes once with Shapely. Blender reads the JSON."""
import json
from pathlib import Path
from shapely import Point, union_all

# Center lines, each knot (x, y, nib diameter). Sweep between round footprints.
glyphs = [
    [ # 武 — 逆入、長い横画、戈の折り返し
        [(1.1,8,.59),(2.05,8.05,1.01),(3.53,8.53,1.22),(4.03,8.9,.62)],
        [(-.1,6.12,.62),(.88,5.75,1.23),(2.65,6.06,.87),(6.45,6.82,.68),(8.61,7.05,1.14),(9.16,6.82,.62)],
        [(3.57,6.12,.77),(3.8,5.38,1.25),(3.24,1.93,.77)],
        [(3.55,3.87,.61),(4.27,4.21,1.04),(5.05,4.53,.63)],
        [(1.02,3.97,.61),(1.46,3.12,1.09),(1.43,1.27,.76)],
        [(-.1,1.33,.64),(.67,.96,1.49),(2.36,1.49,1.01),(4.68,2.68,.73),(5.36,3.19,.59)],
        [(5.04,9.87,.65),(5.79,9.05,1.47),(5.98,6.3,.92),(6.66,3.38,.86),
         (7.89,1.27,1.23),(9.95,.01,1.49),(10.04,1.05,.81),(9.47,3.12,.6)],
        [(7.25,9.74,.6),(8.4,9.22,1.04),(8.87,8.48,.75)]
    ], [ # 甲 — 横折、下へ抜ける中心線
        [(.41,8.56,.65),(1.23,7.64,1.37),(1.65,4.14,.97),(1.4,3.18,.62)],
        [(1.08,8.14,.71),(3.85,8.9,.92),(7.77,9.62,.83),(9.2,8.88,1.48),(8.55,7.48,1.09),(7.68,4.71,1.25),(7.04,3.86,.6)],
        [(1.59,5.74,.6),(4.31,6.52,.82),(6.63,6.92,1.04),(8.4,6.91,.62)],
        [(1.53,3.56,.96),(3.75,4.05,.81),(6.44,4.38,.95),(7.56,4.24,.68)],
        [(4.48,8.97,.69),(5.18,8.08,1.29),(5,5.1,.87),(4.85,2.55,1.24),(4.41,.82,1.31),(3.29,-.05,1.03),(1.78,-.66,.59)]
    ], [ # 山 — 中鋒と大きくすくう裾
        [(3.64,10.03,.61),(5.12,8.88,1.69),(5.15,7.18,1.12),(4.66,3.67,.89),(4.07,1.78,.7)],
        [(.93,5.55,.6),(1.38,4.54,1.16),(.8,2.25,1.17),(.85,1.12,1.53),(2.18,1.45,.92),(5.83,2.24,.67),(8.71,2.22,1.01)],
        [(8.33,6.65,.61),(9.32,5.7,1.42),(9.23,4.22,1.08),(8.61,1.94,1.38),(7.36,.26,.61)]
    ]
]

def flow(stroke):
    # Catmull-Rom interpolation of both position and pressure.
    knots = [stroke[0], *stroke, stroke[-1]]
    for a,b,c,d in zip(knots, knots[1:], knots[2:], knots[3:]):
        for k in range(8):
            t = k/8
            x,y,w = (.5*(2*q+(r-p)*t+(2*p-5*q+4*r-s)*t*t+(-p+3*q-3*r+s)*t**3)
                     for p,q,r,s in zip(a,b,c,d))
            yield x,y,max(.59,w)
    yield stroke[-1]

def nib(x, y, diameter):
    # 円芯を残し、押すと穂先が左上〜右下へ扇状に開く
    r = diameter/2
    drag = max(0, diameter-.74)*.42
    return union_all([Point(x,y).buffer(r,quad_segs=6),
                      Point(x-r*.78-drag,y+r*.7+drag*.45),
                      Point(x+r*.86+drag*.8,y-r*.61-drag*.6)]).convex_hull

def outlines(weight, slant):
    rings = []
    for i, strokes in enumerate(glyphs):
        parts = []
        for stroke in strokes:
            footprints = [nib(x-5+(i-1)*12+slant*(y-5), y-5, d*weight)
                          for x,y,d in flow(stroke)]
            parts.extend(a.union(b).convex_hull for a,b in zip(footprints, footprints[1:]))
        ink = union_all(parts).buffer(.09).buffer(-.09).simplify(.025)
        for p in getattr(ink, 'geoms', [ink]):
            for ring in [p.exterior, *p.interiors]:
                rings.append([(round(x,4),round(y,4)) for x,y in list(ring.coords)[:-1]])
    return rings

if __name__ == '__main__':
    base = Path(__file__).parent
    cfg = json.loads((base/'design.json').read_text())
    (base/'brush.json').write_text(json.dumps(outlines(cfg['weight'],cfg['slant'])))
