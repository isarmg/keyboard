"""Place the USB-supply bypass away from the matched data pair and restore its checked copper."""
from measure import *
from shapely.geometry import shape as from_geo
import shapely as sh
import itertools
old=json.loads((W/'original.json').read_text());d=json.loads((W/'first.json').read_text())
old_usb=[t for t in old['tracks'] if t['net'] in ('USB_DP','USB_DN','PORT_DP','PORT_DN')]
ids={t['id'] for t in old_usb}
removed={t['id'] for t in d['tracks'] if t['net'] in ('USB_DP','USB_DN','PORT_DP','PORT_DN') and t['id'] not in ids}
missing=[t for t in old_usb if t['id'] not in {v['id'] for v in d['tracks']}]
critical=union_all([axis(t['a'],t['b']).buffer(t['w']/2) for t in old_usb if t['net'] in ('USB_DP','USB_DN') and t['layer']==0])
p=d['parts'];f=p['C6'];o=f['at'];s=physical(f)
all_other=union_all([physical(v) for r,v in p.items() if r!='C6' and (v['body'] or r=='J1') and math.dist(v['at'],o)<20])
hs=list(holes(d));controlled=union_all([h['land'].buffer(2.20) if h['land'] is not None else h['axis'].buffer(h['r']+1.77) for h in hs if h['axis'].distance(Point(o))<16])
upper=union_all([from_geo(v).buffer(0).intersection(box(118,8,145,27)) for z,v in json.loads((W/'sections.json').read_text()).items() if float(z)<4.9])
best=None
for x10,y10,angle in itertools.product(range(1260,1361,2),range(140,210,2),(0,90,180,270)):
    x=x10/10;y=y10/10
    if not 120<x<140:continue
    geom=affinity.translate(affinity.rotate(s,f['angle']-angle,origin=o),x-o[0],y-o[1])
    if geom.intersects(controlled) or geom.distance(all_other)<.65 or geom.distance(critical)<.50:continue
    bx,by=(.5,.25) if angle%180==0 else (.25,.5)
    if box(x-bx-.06,y-by-.06,x+bx+.06,y+by+.46).intersects(upper):continue
    v=math.dist((x,y),(129,17.8))-.5*min(1.2,geom.distance(all_other))
    if not best or best[0]>v:best=(v,(x,y,angle),geom)
assert best
_,(x,y,angle),new=best
for t in d['tracks']:
    if t['id'] in ids or t['layer'] not in (-1,0,1):continue
    geom=axis(t['a'],t['b']).buffer(t['w']/2)
    if t['layer'] in (-1,0) and (geom.distance(new)<.14 or geom.distance(s)<.045 and t['net'] in ('3V3','GND')):removed.add(t['id'])
    if t['layer'] in (-1,0) and geom.distance(critical)<.13:removed.add(t['id'])
    if t['layer'] in (-1,1) and t['net']!='GND' and geom.distance(critical)<.24 and t['id'] not in {o['id'] for o in old['tracks']}:removed.add(t['id'])
out=dict(remove=sorted(removed),moves={'C6':[x,y,angle]},routes=[[t['net'],t['layer'],t['a'],t['b'],t['w'],t['drill']] for t in missing])
(W/'first-usb.json').write_text(json.dumps(out))
moves=json.loads((W/'moves.json').read_text());moves['C6']=[x,y,angle];(W/'moves.json').write_text(json.dumps(moves,indent=2))
print('C6',x,y,angle,'restore',len(missing),'remove',len(removed),flush=True)
