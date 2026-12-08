"""Place parts against actual shell sections, switch drill lands, and neighbours."""
from measure import *
import numpy as np
import shapely as sh
from shapely.geometry import shape as geo_shape
data=json.loads((W/'original.json').read_text()); parts=data['parts']
section={float(z):geo_shape(s).buffer(0) for z,s in json.loads((W/'sections.json').read_text()).items()}
edge=poly(data['edge']); holes_=list(holes(data))
areas={r:physical(f) for r,f in parts.items() if f['body'] or r=='J1'}
areas['J1']=union_all([areas['J1'],box(131.03,4.65,139.97,11.15)])
orig=areas.copy(); moves={}; metrics={}
movable=[f'R{i}' for i in range(101,169)]
ctrl=['U5','C101','C102','R169','C2','C20','C9','FB1','C21','C6','TP3','TP9',
      'C7','C12','C10','C26']
leds=['LED108','LED120','LED137']
for r in [*movable,*ctrl,*leds]: areas.pop(r)

def place(ref,anchor,span,step,angles,mode):
    f=parts[ref]; old=f['at']; ax,ay=anchor
    dd=span+9
    roi=box(ax-dd,ay-dd,ax+dd,ay+dd)
    src=orig[ref]
    shsets={}
    for cat in ('leg','mount','locator','usb'):
        shsets[cat]=union_all([(h['land'] if h['land'] is not None else h['axis'].buffer(h['r'],quad_segs=40)) for h in holes_ if h['family']==cat and h['axis'].distance(roi)<5])
    ztop=4.1+f['body'][2]+(.01 if ref.startswith('TP') else .05)
    shell=union_all([a.intersection(roi) for z,a in section.items() if z<=ztop+.02])
    parts_near=union_all([s for r,s in areas.items() if s.intersects(roi)])
    u1=areas['U1']
    vals=np.arange(-span,span+.001,step); xs,ys=np.meshgrid(vals+ax,vals+ay)
    xs=np.concatenate([xs.ravel(),[old[0]]]);ys=np.concatenate([ys.ravel(),[old[1]]])
    def dist(boxes,ob):
        return np.full(len(boxes),99.) if ob.is_empty else sh.distance(boxes,ob)
    best=None
    for angle in angles:
        rotated=affinity.rotate(src,-(angle-f['angle']),origin=old)
        x0,y0,x1,y1=rotated.bounds
        rr=sh.box(xs+x0-old[0],ys+y0-old[1],xs+x1-old[0],ys+y1-old[1])
        bw,bh=f['body'][:2]
        if angle%180==90: bw,bh=bh,bw
        swept=sh.box(xs-bw/2-.07,ys-bh/2-.07,xs+bw/2+.07,ys+bh/2+.47)
        valid=sh.disjoint(swept,shell)&sh.covers(edge,rr)
        q=np.where(valid)[0]
        if not len(q):continue
        candidates=rr[q]; x=xs[q];y=ys[q]
        leg,loc,mount,usb=(dist(candidates,shsets[s]) for s in ('leg','locator','mount','usb'))
        part=dist(candidates,parts_near)
        from_old=np.hypot(x-old[0],y-old[1]);from_anchor=np.hypot(x-ax,y-ay)
        valid=(leg>=2.18)&(loc>=1.76)&(mount>=2.1)&(usb>=1.65)&(part>=.90)
        score=np.minimum(leg,3.8)*1.4+np.minimum(loc,2.65)+np.minimum(part,2.2)*1.5-from_anchor*.62-from_old*.09
        if mode=='resistor':
            led=areas['LED'+ref[1:]]
            sw=parts['SW'+str(int(ref[1:])-100)]['at']
            pair=dist(candidates,led)
            valid &= (pair>=4.8)&(part>=1.75)
            score=2*np.minimum(pair,9.0)+1.7*np.minimum(leg,3.4)+1.6*np.minimum(loc,2.9)+np.minimum(part,3.7)-.08*from_anchor
        elif mode=='driver':
            valid &= (part>=1.3)&(leg>=2.7)
            score=1.15*np.minimum(leg,4.5)+1.15*np.minimum(part,2.8)+np.minimum(loc,3.2)-.42*from_anchor
        elif mode=='optical':
            sw=parts['SW'+str(int(ref[3:])-100)]
            theta=math.radians(sw['angle'])
            dx=x-sw['at'][0];dy=y-sw['at'][1]
            radial=dx*math.cos(theta)-dy*math.sin(theta)
            side=dx*math.sin(theta)+dy*math.cos(theta)
            rel=math.radians(angle-sw['angle']);w,l=f['body'][:2]
            wr=(w*abs(math.cos(rel))+l*abs(math.sin(rel)))/2
            ws=(w*abs(math.sin(rel))+l*abs(math.cos(rel)))/2
            optical=(np.abs(radial-4.93)+wr+.12<1.40)&(np.abs(side)+ws+.12<2.75)&(np.abs(side)<=1.75)
            if ref=='LED108' and np.any(optical):
                ids=np.where(optical)[0]; j=ids[np.argmax(np.minimum.reduce([loc[ids],usb[ids],part[ids]]))];print('USB optical envelope',angle,x[j],y[j],loc[j],usb[j],part[j],flush=True)
            valid=(leg>2.15)&(loc>=1.4)&(usb>=1.05)&(part>=.55)&optical
            score=2.5*np.minimum(usb,2.40)+2.0*np.minimum(loc,2.15)+np.minimum(part,1.8)-.1*from_old
        elif mode=='ctrl':
            score-=1.5*from_old
        score[~valid]=-1e6
        j=np.argmax(score)
        if score[j]<-1e5:continue
        if best is None or score[j]>best[0]:
            best=(float(score[j]),[round(float(x[j]),4),round(float(y[j]),4),angle],[round(float(v[j]),3) for v in (leg,loc,usb,part)])
    if best is None:raise ValueError(f'No eligible {ref}, {anchor}, {span}, {mode}')
    _,p,metrics[ref]=best;moves[ref]=p
    areas[ref]=affinity.translate(affinity.rotate(src,-(p[2]-f['angle']),origin=old),p[0]-old[0],p[1]-old[1])
    print(ref,p,metrics[ref],flush=True)
    (W/'moves.json').write_text(json.dumps(moves,indent=2))

for r in leds:place(r,parts[r]['at'],2.0,.10,[parts[r]['angle'],parts[r]['angle']+90], 'optical')
for r,center,span in [('U5',(110.0,22.0),12),('C101',None,6),('C102',None,6),('R169',None,7)]:
    if not center:
        x,y,_=moves['U5']
        center=(x+{'C101':-2.8,'C102':2.8,'R169':0}[r],y+(3 if r=='R169' else 0))
    place(r,center,span,.40,[0,90,180,270] if r!='U5' else [0,90],'driver')
for r in ctrl[4:]:
    a=parts[r]['angle']
    try:
        place(r,parts[r]['at'],4.0 if r not in ('TP9','TP3','C20') else 5.5,.25,[a,a+90], 'ctrl')
    except ValueError:
        place(r,parts[r]['at'],8.0,.25,[a,a+90], 'ctrl')
for i in range(101,169):
    r='R'+str(i);sw=parts['SW'+str(i-100)]
    place(r,sw['at'],6.15,.45,[parts[r]['angle'],parts[r]['angle']+90], 'resistor')
