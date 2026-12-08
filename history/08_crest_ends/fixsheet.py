# 修正前（上）と修正後（下）の両端のアップ
import bpy, numpy as np, os
HERE = os.path.dirname(os.path.abspath(__file__)); P = os.path.join(HERE, "fixcmp", "previews")
def load(p):
    im = bpy.data.images.load(p); w, h = im.size
    return np.array(im.pixels[:]).reshape(h, w, 4)
names = ("c7_e_inside", "c5_end_e", "c6_end_w", "c8_w_inside")
rows = [np.concatenate([load(os.path.join(P, f"{t}_{n}.png")) for n in names], axis=1) for t in ("after", "before")]
gap = np.ones((14, rows[0].shape[1], 4))
sheet = np.concatenate([rows[0], gap, rows[1]], axis=0)
out = bpy.data.images.new("f", sheet.shape[1], sheet.shape[0]); out.pixels = sheet.ravel()
out.filepath_raw = os.path.join(HERE, "compare_fix_before_after.png"); out.file_format = 'PNG'; out.save(); print("DONE")
