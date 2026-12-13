# 試作1　基準形と独立した三字

v5 の谷方位を保ち、裾の加算を片側 0.82 mm に抑えた。丸い筆先で設計。

**見送り**　正面の段と文字が競い、肩が円筒状。背面の谷と断面の容量は維持できた。

![横瀬方向のDEMと正面](previews/07_compare_reference.png)
![6方向](previews/00_overview.png)

Blender 4.3.2 で生成。容量 33.00 ml、最小壁厚（角特例あり）1.505 mm、裾込みすき間 1.234 mm、非マニフォールド辺0、1部品。[自動検査](check_report.json) は全項目合格。未印刷。

このディレクトリで `blender -b --python-exit-code 1 -P gacha_pot_buko_v6.py -- /tmp/buko-try1`。版ごとに同名のスクリプトと設定・筆画・出力を保存。外部フォントなし。自作の字形は [利用条件](../v6/README.md#銘の利用条件) を参照。地形は国土地理院 DEM10B 加工、参考画像は v4 より。
