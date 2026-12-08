# 今（上の段）と、両端をなめらかにした案（下の段）を並べる
import bpy, numpy as np, os
HERE = os.path.dirname(os.path.abspath(__file__))
def load(p):
    im = bpy.data.images.load(p); w, h = im.size
    return np.array(im.pixels[:]).reshape(h, w, 4)
rows = []
for v in ("smooth3", "smooth2", "now"):        # 画像の行は下から積まれる
    rows.append(np.concatenate([load(os.path.join(HERE, v, "previews", f"{v}_{nm}.png")) for nm in ("c5_end_e", "c1_front_up", "c6_end_w")], axis=1))
gap = np.ones((12, rows[0].shape[1], 4))
sheet = np.concatenate([rows[0], gap, rows[1], gap, rows[2]], axis=0)
out = bpy.data.images.new("cmp", sheet.shape[1], sheet.shape[0]); out.pixels = sheet.ravel()
out.filepath_raw = os.path.join(HERE, "compare_now_smooth2_smooth3.png"); out.file_format = 'PNG'; out.save()
print("DONE")
