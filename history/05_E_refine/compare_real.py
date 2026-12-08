# 国土地理院データから作った「横瀬駅付近からの見え方」と、v2（文字入り）・v4（本物の比率）の正面を並べる
import bpy, numpy as np, os
HERE = os.path.dirname(os.path.abspath(__file__))


def load(p):
    im = bpy.data.images.load(p); w, h = im.size
    return np.array(im.pixels[:]).reshape(h, w, 4)


def resize(a, w, h):
    ys = (np.arange(h) * a.shape[0] / h).astype(int); xs = (np.arange(w) * a.shape[1] / w).astype(int)
    return a[ys][:, xs]


ref = load(os.path.join(HERE, "real", "reference_from_yokoze.png"))[180:580, 190:1430]
ref = resize(ref, 1200, 387)
a = load(os.path.join(HERE, "v2_buko", "previews", "02_front_north.png"))[200:700, 150:750]
b = load(os.path.join(HERE, "v4", "previews", "02_front_north.png"))[200:700, 150:750]
bottom = np.concatenate([a, b], axis=1)
sheet = np.concatenate([bottom, ref], axis=0)
out = bpy.data.images.new("cmp", sheet.shape[1], sheet.shape[0]); out.pixels = sheet.ravel()
out.filepath_raw = os.path.join(HERE, "compare_real_v2_v4.png"); out.file_format = 'PNG'; out.save()
