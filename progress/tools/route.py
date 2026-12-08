"""Route native ratsnest edges with protected bores and document every added copper item."""
from measure import *
import subprocess, re, os
from collections import Counter
from shapely.geometry import MultiPolygon
from shapely import make_valid

prefix=sys.argv[1] if len(sys.argv)>1 else 'base';d=json.loads((W/f'{prefix}.json').read_text(encoding='utf-8'))
drc=json.loads((W/f'{prefix}-drc.json').read_text(encoding='utf-8-sig'))
out=W/f'{prefix}-paths.json'; p=d['parts']; obs=[]; shapes=[]; more=[]; additions=[]
objects={};hm=list(holes(d))
if prefix!='base':
    from groups import islands
    group_lookup,_=islands(d)
def obstacle(s,item):
    shapes.append(s);obs.append(item)
for ref,f in p.items():
    for pad in f['pads']:
        a=pad['at'];n=pad['net']; layers=15 if pad['plated'] else 1
        objects[pad['uuid']]=(n,[(a,layers)],ref)
        if not pad['cu']:continue
        sg=poly(pad['cu']);x0,y0,x1,y1=sg.bounds
        if pad['plated'] and ref.startswith('SW'):
            rad=max(x1-x0,y1-y0)/2
            obstacle(sg.buffer(2.25),['c',n,15,a,rad+1.83])
        elif ref=='U1':
            obstacle(sg,['c',n,1,a,max(x1-x0,y1-y0)/2])
        else:
            obstacle(sg,['r',n,layers,[x0,y0],[x1,y1]])
        if not pad['plated']:
            sx,sy,ex,ey=poly(pad['mask'] or pad['cu']).bounds
            if prefix!='base' and ref=='U1':obstacle(sg,['bp',n,15,a,(ex-sx)/2])
            elif prefix!='base' and 118<a[0]<151 and 14<a[1]<35:obstacle(sg,['cp',n,15,[sx,sy],[ex,ey]])
            else:obstacle(sg,['p','',15,[sx,sy],[ex,ey]])
for h in hm:
    a,b,r=h['a'],h['b'],h['r']; typ=h['family']
    rad=r+{'mount':2.68,'locator':1.80,'leg':0,'usb':1.56}[typ]
    obstacle(h['axis'].buffer(r),['drill','',15,a,r+(math.dist(a,b)/2)])
    if typ=='leg':continue
    own=h['net'] if typ=='usb' else ''
    if a==b:obstacle(Point(a).buffer(rad),['c',own,15,a,rad-.105])
    else:obstacle(h['axis'].buffer(rad),['s',own,15,a,b,rad-.105])
for z in d['zones']:
    if not z['rule']:continue
    sh=poly(z['outline']);x0,y0,x1,y1=sh.bounds;bits=sum(1<<i for i in z['layers'])
    if z['no_tracks']:obstacle(sh,['r','#keepout',bits,[x0,y0],[x1,y1]])
    if z['no_vias']:obstacle(sh,['keepVia','',15,[x0,y0],[x1,y1]])
def ob_track(n,l,a,b,w,dr,register=True):
    if l<0:
        items=[(Point(a).buffer(w/2),['c',n,15,a,w/2]),(Point(a),['drill',n,15,a,dr/2])]
    else:items=[(axis(a,b).buffer(w/2),['s',n,1<<l,a,b,w/2])]
    for s,item in items:
        if register:obstacle(s,item)
        else:more.append((s.bounds,item))
for t in d['tracks']:
    l=t['layer'];a,b=t['a'],t['b'];mask=15 if l<0 else (1<<l)
    objects[t['id']]=(t['net'],[(a,mask)] if a==b else [(a,mask),(b,mask)],'via' if l<0 else 'track')
    ob_track(t['net'],l,a,b,t['w'],t['drill'])
tree=STRtree(shapes)
plane={}
for z in d['zones']:
    for l,raw in z['fill'].items():
        if z['net'] in ('3V3','GND') and (z['net']=='3V3' or int(l)==1):
            plane[z['net']]=(int(l),make_valid(poly(raw)))
polygon=[ring for region in d['edge'] for ring in region]
def candidate(item):
    uid=item['uuid'];v=objects.get(uid)
    if not v:return None
    n,locations,kind=v
    pt=[item['pos']['x'],item['pos']['y']]
    return n,sorted(locations,key=lambda a:math.dist(a[0],pt)),kind
jobs=[];supply_pads=set()
for v in drc['unconnected_items']:
    x,y=v['items'];a,b=candidate(x),candidate(y)
    if not a or not b:continue
    n=a[0]
    if n in plane and prefix=='base':
        for item,record in [(x,a),(y,b)]:
            if record[2] not in ('track','via','U1','J1') and not record[2].startswith('SW'):
                if item['uuid'] in supply_pads:continue
                supply_pads.add(item['uuid'])
                px,py=record[1][0][0];level,sh=plane[n]
                targets=[]
                for r in (1.05,1.4,1.8,2.3,3.0):
                    for j in range(16):
                        angle=2*math.pi*j/16
                        pt=[round(px+r*math.cos(angle),5),round(py+r*math.sin(angle),5)]
                        if sh.covers(Point(pt).buffer(.28)):targets.append((pt,1<<level))
                    if len(targets)>=12:break
                if targets:jobs.append((n,record[1],targets,'plane'))
        continue
    if prefix!='base':
        def candidates(uid,peer):
            pts={}
            for _,_,_,bits,points,_ in group_lookup[uid]:
                for pt in points:pts[tuple(pt)]=pts.get(tuple(pt),0)|bits
            ordered=sorted(pts,key=lambda pt:math.dist(pt,peer))
            return [(list(pt),pts[pt]) for pt in ordered[:120]]
        sa=candidates(x['uuid'],b[1][0][0]);sb=candidates(y['uuid'],a[1][0][0])
        if len(sb)>len(sa):sa,sb=sb,sa
        jobs.append((n,sa,sb,a[2]+'-'+b[2]))
    else:jobs.append((n,a[1],b[1],a[2]+'-'+b[2]))
def order(j):
    n,a,b,k=j;len_=math.dist(a[0][0],b[0][0])
    return (0 if k=='plane' else 1 if not n.startswith(('KEY_','LED_5V')) else 2 if n.startswith('KEY_') and not n.startswith('KEY_LED') else 3 if n.startswith('KEY_LED') else 4, len_)
jobs.sort(key=order)
escape='escape' in sys.argv
if escape:
    opt=[]
    for n,src,dst,tag in jobs:
        if not re.fullmatch(r'KEY_\d+',n):continue
        ball=next(q['at'] for q in p['U1']['pads'] if q['net']==n)
        # Only the island at the MCU requires a fine-pitch launch. Reconstruct residual isolated stubs later.
        if min(math.dist(ball,s) for s,l in src)>.30:src,dst=dst,src
        if min(math.dist(ball,s) for s,l in src)>.30:continue
        sw=p['SW'+str(int(n[-2:]))]['at'];cx,cy=134.8,23.27
        face=[]
        for x in range(119,151):
            face.extend(([x,10.2],[x,37.5]))
        for y in range(11,38):face.extend(([118.6,y],[151.2,y]))
        # Use many outlets in open board area, including the side toward the destination switch.
        face.sort(key=lambda pos:math.dist(pos,sw)+.12*math.dist(pos,ball))
        opt.append((n,src,[(q,15) for q in face],'escape'))
    distinct={j[0]:j for j in opt}
    jobs=sorted(distinct.values(),key=lambda j:math.dist(j[1][0][0],p['U1']['at']))
    out=W/f'{prefix}-escape.json'
only=os.environ.get('SPACING_NET')
if only:
    jobs=[j for j in jobs if j[0]==only]
    out=W/f'debug-{prefix}-{only}.json'
def emit(n,l,a,b,w,dr):
    if l>=0 and math.dist(a,b)<.000001:return
    additions.append([n,l,a,b,w,dr])
    ob_track(n,l,a,b,w,dr,False)
def run_job(j,index):
    n,src,dst,k=j
    src=sorted(src,key=lambda a:min(math.dist(a[0],b[0]) for b in dst))
    if not escape:dst=sorted(dst,key=lambda a:min(math.dist(a[0],b[0]) for b in src))
    a,sm=src[0];b,dm=dst[0];dist=math.dist(a,b)
    w=.25 if n=='LED_5V_SW' else .18 if n in ('VBUS','3V3','3V3_A','VCAP1','VCAP2') else .13
    radii=[(max(5,min(18,dist*.22)),.16 if dist>25 else .10,.055),(max(12,min(35,dist*.4)),.10 if dist>30 else .065,.032),(35,.08,.025)]
    if len(sys.argv)>2 and 'fine' in sys.argv:radii=[(11,.08,.026),(18,.05,.018),(25,.065,.02)]
    if escape:radii=[(0,.075,.025),(.023,.05,.014),(.047,.035,.011)]
    for extra,grid,margin in radii:
        minx=max(4,min(a[0],b[0])-extra);maxx=min(267,max(a[0],b[0])+extra);miny=max(4,min(a[1],b[1])-extra);maxy=min(96,max(a[1],b[1])+extra)
        if escape:minx,miny,maxx,maxy=115.0+extra,6.0+extra,155,41.5
        region=box(minx-2,miny-2,maxx+2,maxy+2)
        bounds=[round(minx,4),round(miny,4),round(maxx,4),round(maxy,4)]
        local=[obs[i] for i in tree.query(region)]
        for (x0,y0,x1,y1),item in more:
            if x0<=maxx+2 and x1>=minx-2 and y0<=maxy+2 and y1>=miny-2:local.append(item)
        soft=[[h['a'],h['r']+(3.6 if h['family']=='locator' else 4.35)] for h in hm if region.distance(h['axis'])<6 and h['net']!=n]
        job=[n,a,sm,b,dm,[[m,q] for q,m in src[1:]]]
        if prefix!='base':
            for h in hm:
                if h['family']!='leg' or h['net']!=n or region.distance(h['axis'])>4:continue
                if any(math.dist(h['a'],pt)<.1 for pt,m in [*src,*dst]):continue
                local.append(['c','#spare land',15,h['a'],.975+1.83])
        packet=dict(jobs=[job],bounds=bounds,polygons=polygon,obstacles=local,layer_masks=[1,2,4,8],preferred=soft,
                    via_cost=24 if dist<15 else 40,additional_goals=[q for q,m in dst[1:] if m==dm],
                    goal_options=[[q,m] for q,m in dst[1:]],edge_margin=.48)
        (W/'job.json').write_text(json.dumps(packet,separators=(',',':')))
        vd,drill=(.35,.15) if prefix!='base' else (.40,.20)
        result=subprocess.run(['node',str(W/'router.cjs'),str(W/'job.json'),str(W/'path.json'),str(grid),str(margin),str(w),str(vd),str(drill)],capture_output=True)
        if result.returncode:raise RuntimeError(result.stderr.decode(errors='replace'))
        paths=json.loads((W/'path.json').read_text())['routes']
        if not paths:
            if only:
                print(result.stdout.decode(errors='replace')[:500],flush=True)
                (W/f'debug-{only}-{grid}.json').write_text(json.dumps(packet))
            continue
        path=paths[n]
        for u,v in zip(path,path[1:]):
            a2,b2=u[:2],v[:2]
            if u[2]!=v[2]:emit(n,-1,a2,a2,vd,drill)
            else:emit(n,u[2],a2,b2,w,None)
        return True
    return False
failed=[]
for i,j in enumerate(jobs):
    ok=run_job(j,i)
    if not ok:failed.append(j)
    if not ok or i%15==0:print(i+1,'/',len(jobs),j[0],ok,'failed',len(failed),flush=True)
    out.write_text(json.dumps(dict(routes=additions,failed=failed,done=i+1,total=len(jobs)),separators=(',',':')))
print('added',len(additions),'failed',len(failed),flush=True)
