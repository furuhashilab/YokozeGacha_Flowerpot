# 国土地理院データから作った「横瀬駅付近からの見え方」（上）と、v1 の正面（下）を並べた画像を作る
# 実行（このフォルダで、先に gacha_pot_buko_v1.py と buko_reference_view.py を実行しておく）:
#   blender -b --python compare_reference.py
# 出力: previews/07_compare_reference.png
import bpy, numpy as np, os
HERE = os.path.dirname(os.path.abspath(__file__))


def load(p):
    im = bpy.data.images.load(p); w, h = im.size
    return np.array(im.pixels[:]).reshape(h, w, 4)


def resize(a, w, h):
    ys = (np.arange(h) * a.shape[0] / h).astype(int); xs = (np.arange(w) * a.shape[1] / w).astype(int)
    return a[ys][:, xs]


# 参考画像は武甲山のまわりを切り出す（Blender の画像は下の行から並ぶ）
ref = load(os.path.join(HERE, "reference_from_yokoze.png"))[180:580, 190:1430]
ref = resize(ref, 1200, 387)
pot = load(os.path.join(HERE, "previews", "02_front_north.png"))[200:700, 150:750]
pad = np.ones((pot.shape[0], 300, 4)) * pot[5, 5]          # 左右を背景色で埋めて中央に置く
bottom = np.concatenate([pad, pot, pad], axis=1)
sheet = np.concatenate([bottom, ref], axis=0)
out = bpy.data.images.new("cmp", sheet.shape[1], sheet.shape[0]); out.pixels = sheet.ravel()
out.filepath_raw = os.path.join(HERE, "previews", "07_compare_reference.png"); out.file_format = 'PNG'; out.save()
print("DONE")
