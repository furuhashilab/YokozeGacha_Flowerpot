import bpy, numpy as np, os
HERE = os.path.dirname(os.path.abspath(__file__))
def load(p):
    im = bpy.data.images.load(p); w, h = im.size
    return np.array(im.pixels[:]).reshape(h, w, 4)
P = os.path.join(HERE, "smooth3", "previews")
r1 = np.concatenate([load(os.path.join(P, f"smooth_{n}.png")) for n in ("z3_w_top", "z4_e_front")], axis=1)
r2 = np.concatenate([load(os.path.join(P, f"smooth_{n}.png")) for n in ("z1_w_front", "z2_w_side")], axis=1)
sheet = np.concatenate([r1, r2], axis=0)
out = bpy.data.images.new("z", sheet.shape[1], sheet.shape[0]); out.pixels = sheet.ravel()
out.filepath_raw = os.path.join(HERE, "zoom_smooth3.png"); out.file_format = 'PNG'; out.save(); print("DONE")
