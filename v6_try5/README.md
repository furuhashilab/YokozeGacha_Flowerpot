# 試作5　筆圧のある曲線

筆の位置と太さを Catmull–Rom 補間。武の折り返しと甲の払いを拡大。稜線の指数を1.26に戻し、西の肩を残した。

**見送り**　払いが見えたが丸い始筆が目立つ。等間隔に見える正面の帯も人工的すぎる。

![横瀬方向のDEMと正面](previews/07_compare_reference.png)
![6方向](previews/00_overview.png)

Blender 4.3.2 で生成。容量 32.42 ml、最小壁厚（角特例あり）1.800 mm、裾込みすき間 1.236 mm、非マニフォールド辺0、1部品。[自動検査](check_report.json) は全項目合格。未印刷。

このディレクトリで `blender -b --python-exit-code 1 -P gacha_pot_buko_v6.py -- /tmp/buko-try5`。版ごとに同名のスクリプトと設定・筆画・出力を保存。外部フォントなし。自作の字形は [利用条件](../v6/README.md#銘の利用条件) を参照。地形は国土地理院 DEM10B 加工、参考画像は v4 より。
