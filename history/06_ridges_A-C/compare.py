# v4（今）・A・B の斜めと背面を並べる
import bpy, numpy as np, os
HERE = os.path.dirname(os.path.abspath(__file__))
def load(p):
    im = bpy.data.images.load(p); w, h = im.size
    return np.array(im.pixels[:]).reshape(h, w, 4)
import sys
names = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["../data_v4", "A", "B"]
dirs = [os.path.join(HERE, n) for n in names]
rows = []
for nm in ("03_back", "01_oblique"):
    rows.append(np.concatenate([load(os.path.join(d, "previews", nm + ".png"))[150:750, 100:800] for d in dirs], axis=1))
sheet = np.concatenate(rows, axis=0)
out = bpy.data.images.new("cmp", sheet.shape[1], sheet.shape[0]); out.pixels = sheet.ravel()
out.filepath_raw = os.path.join(HERE, "compare_" + "_".join(os.path.basename(n) for n in names) + ".png"); out.file_format = 'PNG'; out.save()
print("DONE")
