"""Draw a dimensioned before/after comparison from the native KiCad geometries."""
from measure import *
from shapely.ops import nearest_points
from PIL import Image,ImageDraw,ImageFont
import re
old=json.loads((W/'original.json').read_text());new=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
dest=Path(sys.argv[2])
xsize,ysize=1530,1140
im=Image.new('RGB',(xsize,ysize),'#eef0ee'); draw=ImageDraw.Draw(im)
def font(n,bold=False):
    return ImageFont.truetype('C:/Windows/Fonts/msyh'+('bd' if bold else '')+'.ttc',n)
def label(where,s,n=22,color='#17352e',bold=False):draw.text(where,s,font=font(n,bold),fill=color)
label((36,18),'焊孔与背光元件间距',36,bold=True)
label((36,76),'同一视角、同一比例。标注从元件本体或阻焊开窗的最近边缘起量。',20)
def panel(d,frame,rect,targets,heading,detail):
    x0,y0,x1,y1=frame;xa,ya,xb,yb=rect
    scale=min((xb-xa)/(x1-x0),(yb-ya)/(y1-y0))
    canvas=Image.new('RGB',(xb-xa,yb-ya),'#184934');pane=ImageDraw.Draw(canvas)
    def pt(q):return ((q[0]-x0)*scale+(xb-xa-(x1-x0)*scale)/2,(q[1]-y0)*scale+(yb-ya-(y1-y0)*scale)/2)
    region=box(*frame);hs=list(holes(d))
    def polygon(s,fill,line=None):
        for g in getattr(s,'geoms',[s]):
            if g.geom_type!='Polygon':continue
            pp=[pt(c) for c in g.exterior.coords]
            pane.polygon(pp,fill=fill,outline=line)
    for t in d['tracks']:
        if t['layer']!=0:continue
        a,b=t['a'],t['b'];g=axis(a,b)
        if g.distance(region)>0:continue
        pane.line([pt(a),pt(b)],fill='#60815a',width=max(1,round(scale*t['w'])))
    for h in hs:
        if h['axis'].distance(region)>4:continue
        if h['land'] is not None:polygon(h['land'],'#e7be58')
        polygon(h['axis'].buffer(h['r'],quad_segs=64),'#889c9c')
    for r,f in d['parts'].items():
        if f['body'] is None or Point(f['at']).distance(region)>5:continue
        for p in f['pads']:polygon(poly(p['mask'] or p['cu']),'#c4cbbd')
        pigment='#fbebbc' if r.startswith('LED') else '#534736' if r.startswith('C') else '#333a3b'
        polygon(body(f),pigment,'#afb8a8')
    r1,r2=targets
    a=physical(d['parts'][r1])
    if '.' in r2:
        ref,pin=r2.split('.');h=next(h for h in hs if h['ref']==ref and h['pin']==pin);b=h['land'];center=h['a']
    else:
        b=physical(d['parts'][r2]);center=d['parts'][r2]['at']
    start,end=nearest_points(a,b);gap=a.distance(b)
    start,end=pt(start.coords[0]),pt(end.coords[0]);stroke='#ffb195' if gap<1 else '#8ee5dd'
    if gap<.05:pane.ellipse((start[0]-9,start[1]-9,start[0]+9,start[1]+9),outline=stroke,width=3)
    else:
        pane.line([start,end],fill=stroke,width=3)
        for x,y in (start,end):pane.ellipse((x-3,y-3,x+3,y+3),fill=stroke)
    for name,xy in [(r1,d['parts'][r1]['at']),(r2,center)]:
        px,py=pt(xy);px+=9;py-=23
        if name=='U5':py-=26
        if name=='SW6.1':px+=13;py+=22
        pane.text((px,py),name,font=font(16,True),fill='#f1f8e9',stroke_width=2,stroke_fill='#204637')
    im.paste(canvas,(xa,ya))
    label((xa,ya-37),heading,22,bold=True)
    label((xa,yb+9),f'{detail}   {gap:.2f} mm',21,'#194d46',True)
panel(old,(102,10.6,120,29.8),(36,157,745,548),('U5','SW6.1'),'旧版 · SW6 焊孔','U5 与 1 脚焊环')
panel(new,(102,10.6,120,29.8),(785,157,1494,548),('U5','SW6.1'),'新版 · SW6 焊孔','U5 与 1 脚焊环')
panel(old,(23.5,5.5,39.5,18.2),(36,660,745,1050),('LED102','R102'),'旧版 · 第二键背光','LED102 与 R102')
panel(new,(23.5,5.5,39.5,18.2),(785,660,1494,1050),('LED102','R102'),'新版 · 第二键背光','LED102 与 R102')
label((36,1100),'KiCad 板图俯视投影  ·  金色为轴脚焊环，灰色为孔，蓝绿色线段标出净距。',17,'#415a53')
im.save(dest)
