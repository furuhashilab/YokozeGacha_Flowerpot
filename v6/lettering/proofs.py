from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
import sys
base = Path(__file__).resolve().parent
sys.path.insert(0,str(base.parent))
from brush import outlines
page = Image.new("RGB",(1120,1050),"#f8f4e9")
d = ImageDraw.Draw(page)
font = ImageFont.truetype("DejaVuSerif.ttf",44)
for i,(style,weight,angle) in enumerate([("A",1,.15),("B",1.19,.015),("C",1,.08)]):
    y0 = 175+350*i
    d.text((32,y0-26),style,font=font,fill="#ab3f26")
    for r in outlines(weight,angle,style):
        t=[(571+x*26,y0-y*26) for x,y in r]
        hole = sum(x*v-y*u for (x,y),(u,v) in zip(t,t[1:]+t[:1]))<0
        d.polygon(t,fill="#f8f4e9" if hole else "#191b1c")
    d.line((30,y0+174,1090,y0+174),fill="#d3c9b2")
page.save(base/'proofs.png')
