"""Recover compliant BGA breakout corridors on currently open nets, clipping at real obstacles."""
from groups import *
import re,copy
from shapely.ops import substring
from shapely import make_valid
name=sys.argv[1]
d=json.loads((W/f'{name}.json').read_text());old=json.loads((W/'original.json').read_text())
drc=json.loads((W/f'{name}-drc.json').read_text(encoding='utf-8-sig'))
nets={re.search(r'\[([^\]]+)\]',item['items'][0]['description'])[1] for item in drc['unconnected_items']}
nets={n for n in nets if re.fullmatch(r'(KEY_\d+|SWCLK|SWDIO|CAPS_LED|BOOT0)',n)}
hs=list(holes(d)); obstacles=[]; present={t['id'] for t in d['tracks']}
for ref,f in d['parts'].items():
    for p in f['pads']:
        if p['cu']:
            geom=poly(p['cu'])
            obstacles.append((geom,p['net'],15 if p['plated'] else 1,1.97 if p['plated'] and ref.startswith('SW') else .103,'c'))
            if not p['plated']:obstacles.append((poly(p['mask'] or p['cu']),None,15,.21,'p'))
for h in hs:
    r=h['r']+{'mount':2.75,'locator':1.90,'leg':2.30,'usb':1.6}[h['family']]
    obstacles.append((h['axis'].buffer(r,quad_segs=48),h['net'] or '#',15,.01,'c'))
for z in d['zones']:
    if z['rule'] and z['no_tracks']:
        obstacles.append((poly(z['outline']),'#',sum(1<<i for i in z['layers']),.022,'c'))
for t in d['tracks']:
    via=t['layer']==-1
    s=axis(t['a'],t['b']).buffer(t['w']/2,quad_segs=12)
    obstacles.append((s,t['net'],15 if via else 1<<t['layer'],.104,'c'))
    if via:obstacles.append((Point(t['a']).buffer(t['drill']/2),'#',15,.26,'d'))
tree=STRtree([o[0] for o in obstacles]);new=[]
for t in old['tracks']:
    n=t['net']
    if t['id'] in present or n not in nets:continue
    via=t['layer']==-1; mask=15 if via else 1<<t['layer']; path=axis(t['a'],t['b'])
    # All congested fanouts begin here. Leave long routes elsewhere to the field router.
    path=path.intersection(box(111,7,160,43))
    if path.is_empty:continue
    ob=[]
    for j in tree.query(path,predicate='dwithin',distance=3):
        s,owner,l,gap,kind=obstacles[j]
        if n==owner or not mask&l or (not via and kind!='c'):continue
        size=t['drill']/2 if via and kind=='d' else t['w']/2
        if path.distance(s)<size+gap:ob.append(s.buffer(size+gap+.008,quad_segs=16))
    if ob:path=path.difference(union_all(ob))
    if path.is_empty:continue
    if via:
        new.append(t.copy());continue
    for j,s in enumerate(getattr(path,'geoms',[path])):
        if s.geom_type!='LineString' or s.length<.04:continue
        a,b=s.coords[0],s.coords[-1]
        new.append({**t,'id':t['id']+'_'+str(j),'a':[round(v,6) for v in a],'b':[round(v,6) for v in b]})
tmp={**d,'tracks':d['tracks']+new};lut,grp=islands(tmp)
has_pad={i for i,rows in grp.items() if any(q[5] not in ('track','via') for q in rows)}
required={q[0] for i in has_pad for q in grp[i]}
ret=[t for t in new if t['id'] in required]
remove=[t['id'] for t in d['tracks'] if t['net'] in nets and t['id'] not in required]
out=dict(remove=remove,routes=[[t['net'],t['layer'],t['a'],t['b'],t['w'],t['drill']] for t in ret])
(W/f'{name}-restore.json').write_text(json.dumps(out))
print('Recovered',len(ret),'native escape segments/vias, removed',len(remove),'isolated fragments',flush=True)
