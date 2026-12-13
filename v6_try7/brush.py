"""Original gyosho lettering. Units are tenths of an em, y up.
Generate closed pen envelopes once with Shapely. Blender reads the JSON."""
import json
from pathlib import Path
from shapely import Point, union_all

# Center lines, each knot (x, y, nib diameter). Sweep between round footprints.
# 武：上の点から横画へ流し、止を一息に返す。戈は右へ振り抜く。
bu = [
    [(.84,8.42,.62),(1.95,8.27,1.17),(3.99,9.18,1.41),(3.12,8.25,.65),(1.33,6.48,.61)],
    [(-.45,5.89,.61),(.62,5.56,1.34),(3.1,6.4,.85),(6.8,7.52,.87),(8.96,7.61,1.28),(9.63,7.34,.61)],
    [(3.14,6.27,.61),(3.77,5.68,1.24),(3.1,2.08,.85)],
    [(3.39,4.02,.61),(4.77,4.83,1.05)],
    [(1.21,4.03,.62),(1.54,3.27,1.05),(.23,1.02,1.42),(1.25,1.27,1.34),(4.45,2.81,.92),(5.23,3.43,.61)],
    [(4.34,10.42,.62),(5.58,9.56,1.48),(5.85,6.43,.91),(6.59,3.52,1.21),
     (8.35,1.05,1.79),(10.99,-.8,1.29),(10.29,.92,.7),(9.82,3.41,.6)],
    [(7.29,10.59,.61),(8.67,10.08,1.13),(8.34,9.33,.61)]
]
# 甲：折を巻き込み、縦画を大きく左へ掃く
ko = [
    [(.06,7.58,.61),(.92,6.37,1.49),(1.37,3.34,.87),(.98,2.52,.62)],
    [(.68,7.39,.77),(3.7,8.63,1.19),(7.41,9.63,1.05),(9.34,8.64,1.68),
     (8.26,7.17,1.06),(7.13,4.64,1.4),(6.58,3.81,.67)],
    [(1.2,5.07,.62),(3.37,5.96,.87),(6.49,6.74,1.03),(7.92,6.68,.62)],
    [(1.32,3.05,1.03),(3.46,3.91,.92),(6.11,4.48,1.02),(7.17,4.32,.61)],
    [(4.01,8.67,.66),(4.99,7.79,1.47),(4.97,5.32,.87),(4.73,3.08,1.28),
     (3.45,.64,1.67),(1.67,-.66,.93),(.3,-1.25,.61)]
]
# 山：中鋒を突き上げ、裾を長く、末尾は反転させる
san = [
    [(3.23,9.65,.61),(4.78,8.67,1.9),(4.46,6.44,1.23),(3.5,2.59,.8)],
    [(.82,5.64,.61),(1.12,4.62,1.32),(-.18,1.51,1.67),(.91,1.66,1.19),
     (4.29,2.88,.8),(8.21,3.24,.99),(10.24,2.84,.6)],
    [(8.32,7.04,.61),(9.56,5.77,1.64),(8.42,3.11,1.44),(6.17,.34,.71)]
]
glyphs = [bu, ko, san]
def variant(style):
    from copy import deepcopy
    ink = deepcopy(glyphs)
    if style == 'A':
        ink[1][4][-2:] = [(2.76,.05,1.02),(1.69,.16,.61)]
        ink[2][1][-1] = (8.8,2.56,.65)
    elif style == 'B':
        ink[0][0] = [(.84,8.63,.66),(2.65,8.92,1.46),(3.39,9.62,.7)]
        ink[0][5][-3:] = [(8.17,1,1.63),(9.93,.05,1.67),(9.86,2.59,.7)]
        ink[1][4][-2:] = [(3.01,-.31,1.48),(2.32,-.48,.7)]
        ink[2][0][0] = (3.61,10,.76)
        ink[2][2][-1] = (7.61,.87,1.08)
    elif style == 'C':
        ink[0][0] = [(.7,8.42,.62),(1.95,8.27,1.17),(3.77,9.35,1.31),(2.55,8.07,.64)]
        ink[0][5][-3:] = [(8.33,1.16,1.66),(11.58,-.93,1.3),(10.51,1.18,.61)]
        ink[1][4][-2:] = [(1.22,-.78,.96),(-.33,-1.15,.61)]
        ink[2][1][-2:] = [(8.33,3.24,1.15),(11.66,2.78,.61)]
        ink[0][0] = [(.52,8.39,.61),(1.55,8.37,1.21),(3.09,9.18,1.07)]
        ink[0][3] = [(3.39,4.02,.61),(4.39,4.69,.87)]
        ink[0][5][-2:] = [(11.02,-.61,1.42),(12.37,-.91,.79)]
        ink[1][1][-2:] = [(7.68,4.64,1.17),(7.16,3.75,.65)]
        ink[1][2] = [(1.2,5.07,.62),(3.37,5.96,.82),(6.49,6.93,.88),(8.18,6.83,.62)]
        ink[1][3] = [(1.32,3.05,.91),(3.46,3.77,.76),(6.11,4.13,.91),(7.65,4.12,.61)]
        ink[1][4][-2:] = [(1.22,-.58,.91),(-.28,-.91,.7)]
    return ink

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

def outlines(weight, slant, style):
    rings = []
    envelopes = []
    for i, strokes in enumerate(variant(style)):
        parts = []
        for stroke in strokes:
            footprints = [nib(x-5+(i-1)*12+slant*(y-5), y-5, d*weight)
                          for x,y,d in flow(stroke)]
            parts.extend(a.union(b).convex_hull for a,b in zip(footprints, footprints[1:]))
        ink = union_all(parts).buffer(.09).buffer(-.09).simplify(.025)
        envelopes.append(ink)
    ink = union_all(envelopes).buffer(.08).buffer(-.08).simplify(.018)
    for p in getattr(ink, 'geoms', [ink]):
        for ring in [p.exterior, *p.interiors]:
            rings.append([(round(x,4),round(y,4)) for x,y in list(ring.coords)[:-1]])
    return rings

if __name__ == '__main__':
    base = Path(__file__).parent
    cfg = json.loads((base/'design.json').read_text())
    (base/'brush.json').write_text(json.dumps(outlines(cfg['weight'],cfg['slant'],cfg['style'])))
