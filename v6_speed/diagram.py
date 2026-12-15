from PIL import Image, ImageDraw, ImageFont
import numpy as np
im=Image.new("RGB",(1500,900),"#f4f5f2")
d=ImageDraw.Draw(im)
def label(x,y,t,size=25,color='#173449',bold=False):
    f=ImageFont.truetype('/usr/share/fonts/opentype/noto/NotoSansCJK-'+('Bold' if bold else 'Regular')+'.ttc',size,index=0)
    d.text((x,y),t,font=f,fill=color)
label(54,30,'武甲山  v6    /    一体造形と分割の比較',42,bold=True)
label(56,102,'Finder 想定    •    PLA    /    0.4 mm ノズル    /    PrusaSlicer 2.9.2 による予測',24)
for x in [48,766]:
    d.rounded_rectangle((x,175,x+684,845),24,fill='white')
label(80,202,'01    一体造形で速度を変える範囲',30,bold=True)
label(795,202,'02    1個あたりの印刷時間',30,bold=True)
a=np.fromfile('../v6/gacha_pot_buko_v6.stl',offset=84,dtype='3f4,(3,3)f4,u2')
v=a['f1']
for i in np.argsort(-v[:,:,1].mean(axis=1)):
    p=v[i]
    x,y,z=p.mean(axis=0)
    n=a['f0'][i]
    if n[1]>.01:continue
    col=(16,144,135) if z>=30 else (235,124,58) if abs(x)<21 and y<-11 and 4<=z<19.2 else (135,160,181)
    tone=.43+.57*max(0,np.dot(n,[-.48,-.6,.64]))
    d.polygon([(int(345+7.6*u),int(672-7.6*w)) for u,_,w in p],fill=tuple(int(c*tone) for c in col))
for z in [30,19.2,4]:
    y=672-7.6*z
    d.line((558,y,592,y),fill='#657a89',width=2)
    label(597,y-17,str(z)+' mm',19)
label(82,714,'橙  刻字部 23 mm/s      緑  山頂 25 mm/s',24,'#17635d',True)
label(82,764,'青灰  その他の外周 40 mm/s    /    切断案は高さ30.05 mm',20)
for i,(name,sec) in enumerate([('一体  0.20 mm・低速基準',6867),('一体  0.20 mm・外周30',5628),('一体  0.20 mm・左図の設定',5676),('二分割  各0.20 mm・接着時間別',5739),('一体  0.24 mm・外周30',5014),('一体  0.24 mm・外周40',4738)]):
    y=282+i*83
    label(803,y,name,23)
    label(1294,y,f'{sec//60}分{sec%60:02}秒',23,bold=True)
    d.rounded_rectangle((804,y+43,804+sec/12,y+61),7,fill='#108e82' if i==4 else '#69879c')
label(803,790,'実機の加速度、冷却、スライサーで時間は変わります。',20)
im.save('comparison.png')
