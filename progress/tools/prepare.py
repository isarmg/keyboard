"""Keep the controlled USB/BGA escape and clear the previous field routing."""
from measure import *
import re
from shapely import affinity
d=json.loads((W/'original.json').read_text()); p=d['parts']; moved=json.loads((W/'moves.json').read_text())
assert len([r for r in moved if re.fullmatch('R1[0-6][0-9]',r) and r!='R169'])==68
hs=list(holes(d)); tree=STRtree([h['axis'] for h in hs]); rm=set()
newpads=[];oldpads=[]
for ref,v in moved.items():
    f=p[ref]
    for pad in f['pads']:
        area=poly(pad['mask'] or pad['cu'])
        sh=affinity.translate(affinity.rotate(area,f['angle']-v[2],origin=f['at']),v[0]-f['at'][0],v[1]-f['at'][1])
        newpads.append((sh,pad['net'],ref));oldpads.append((area,pad['net'],ref))
trees=[STRtree([s for s,_,_ in arr]) for arr in (newpads,oldpads)]
for t in d['tracks']:
    n=t['net']; a,b=t['a'],t['b']; route=axis(a,b);r=t['w']/2
    via=t['layer']==-1
    remove=n.startswith('KEY_LED_A') or n=='LED_5V_SW' or n=='BL_EN' and (min(a[0],b[0])<129 or max(a[1],b[1])>29)
    if re.fullmatch(r'KEY_\d+',n):
        remove=not box(119,13,151,34).covers(route)
    if n=='VBUS' and (min(a[0],b[0])<106 or max(a[0],b[0])>155 or max(a[1],b[1])>39):
        remove=True
    if n=='3V3' and (min(a[0],b[0])<85 or max(a[0],b[0])>155 or max(a[1],b[1])>46):
        remove=True
    if not remove:
        for j in tree.query(route,predicate='dwithin',distance=5.8):
            h=hs[j]
            if h['net']==n and n:
                # Ground is supplied by planes. Only an actual pad breakout may approach its land.
                if n!='GND' or min(math.dist(h['a'],a),math.dist(h['a'],b))<.10:continue
            gap=route.distance(h['axis'])-r-h['r']
            target={'mount':2.75,'locator':1.88,'leg':2.30,'usb':1.60}[h['family']]
            if gap<target:remove=True;break
    if not remove and t['layer'] in (-1,0):
        for sarr,tr,old in [(newpads,trees[0],False),(oldpads,trees[1],True)]:
            for j in tr.query(route,predicate='dwithin',distance=r+(.30 if via else .125)):
                s,pnet,ref=sarr[j]
                if (old and pnet==n) or (not old and (pnet!=n or via)):
                    remove=True;break
            if remove:break
    if remove:rm.add(t['id'])
(W/'removed.json').write_text(json.dumps(sorted(rm)))
print('removed',len(rm),'kept',len(d['tracks'])-len(rm))
