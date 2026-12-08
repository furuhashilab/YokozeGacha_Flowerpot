# E（元の案）と v1・v2 を並べた比較画像を作る
import bpy, numpy as np, os
HERE = os.path.dirname(os.path.abspath(__file__))
cols = [os.path.join(HERE, "..", "data", "previews"), os.path.join(HERE, "v1", "previews"), os.path.join(HERE, "v2", "previews")]
rows = []
for nm in ("02_front_north", "01_oblique"):
    t = []
    for c in cols:
        im = bpy.data.images.load(os.path.join(c, nm + ".png")); w, h = im.size
        t.append(np.array(im.pixels[:]).reshape(h, w, 4))
    rows.append(np.concatenate(t, axis=1))
sheet = np.concatenate(rows[::-1], axis=0)
out = bpy.data.images.new("cmp", sheet.shape[1], sheet.shape[0]); out.pixels = sheet.ravel()
out.filepath_raw = os.path.join(HERE, "compare_E_v1_v2.png"); out.file_format = 'PNG'; out.save()
