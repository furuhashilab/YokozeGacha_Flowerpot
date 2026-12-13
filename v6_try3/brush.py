"""Original gyosho lettering. Units are tenths of an em, y up.
Generate closed pen envelopes once with Shapely. Blender reads the JSON."""
import json
from pathlib import Path
from shapely import Point, union_all

# Center lines, each knot (x, y, nib diameter). Sweep between round footprints.
glyphs = [
    [ # 武
        [(1.7,8,.72),(3,8.24,1),(4.25,8.65,.7)],
        [(.26,5.98,.75),(1.14,5.8,1.12),(4,6.31,.8),(7.96,7.04,.87),(9,6.88,1.04)],
        [(3.65,6.1,.98),(3.52,4,.8),(3.32,2,1.04)],
        [(3.6,3.95,.77),(5.12,4.55,.92)],
        [(1.35,4,.77),(1.48,3.25,1),(1.4,1.45,.79)],
        [(.38,1.1,1),(1.22,1.22,1.15),(4.13,2.15,.87),(5.48,2.95,.7)],
        [(5.63,9.55,.84),(5.95,8.8,1.13),(6.25,6,.94),(6.7,3.85,.94),
         (7.32,2.32,1.03),(8.15,1.12,1.15),(9.38,.32,1.08),(9.56,1.07,.83),(9.42,2.52,.7)],
        [(7.65,9.28,.7),(8.67,8.53,.95)]
    ], [ # 甲
        [(.98,8.64,.85),(1.25,7.76,1.13),(1.55,3.42,.87)],
        [(1.24,8.45,.78),(4,8.84,.86),(8.52,9.1,1.04),(8.96,8.66,1.15),(8.12,3.88,1)],
        [(1.48,6.02,.71),(4.9,6.48,.94),(8.4,6.68,.72)],
        [(1.55,3.65,.91),(4.5,3.94,.82),(8.05,4.14,.98)],
        [(5.1,8.72,1.1),(5,4.6,.94),(4.93,2,1.16),(4.74,.95,1.12),(4.31,.25,.94),(3.43,-.12,.74),(2.64,.15,.69)]
    ], [ # 山
        [(4.72,9.32,.74),(5.18,8.64,1.26),(5,5,.98),(4.7,1.52,1.04)],
        [(1,5.8,.78),(1.13,4.7,1.12),(.72,1.51,1.16),(1.21,1.17,1.06),(3.5,1.77,.83),(6.8,2.16,.74),(8.6,1.89,1.04)],
        [(8.82,6.44,.72),(9.12,5.74,1.17),(8.67,1.82,1.18),(8.18,.66,.76)]
    ]
]

def outlines(weight, slant):
    rings = []
    for i, strokes in enumerate(glyphs):
        parts = []
        for stroke in strokes:
            footprints = [Point(x-5+(i-1)*11.6+slant*(y-5), y-5).buffer(d*weight/2, quad_segs=6)
                          for x,y,d in stroke]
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
