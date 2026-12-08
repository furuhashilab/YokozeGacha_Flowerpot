import bpy, numpy as np, os
HERE = os.path.dirname(os.path.abspath(__file__)); P = os.path.join(HERE, "fixcmp", "previews")
def load(p):
    im = bpy.data.images.load(p); w, h = im.size
    return np.array(im.pixels[:]).reshape(h, w, 4)
sheet = np.concatenate([load(os.path.join(P, f"after_{n}.png")) for n in ("d1_w_corner", "d2_w_corner_top", "d3_e_corner")], axis=1)
out = bpy.data.images.new("d", sheet.shape[1], sheet.shape[0]); out.pixels = sheet.ravel()
out.filepath_raw = os.path.join(HERE, "corner_zoom.png"); out.file_format = 'PNG'; out.save(); print("DONE")
