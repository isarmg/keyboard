from pathlib import Path
import sys, json, math, statistics
from collections import defaultdict
W=Path(__file__).resolve().parent
sys.path.insert(0,str(W.parent/'.f446-four-layer/solver-deps'))
from shapely.geometry import Point, LineString, Polygon, box
from shapely import STRtree, union_all, affinity

def poly(contours):
    return union_all([Polygon(o[0],o[1:]) for o in contours])
def axis(a,b):
    return Point(a) if a==b else LineString([a,b])
def body(part):
    w,h,_=part['body']; x,y=part['at']
    return affinity.rotate(box(x-w/2,y-h/2,x+w/2,y+h/2),-part['angle'],origin=(x,y))
def physical(part):
    return union_all(([body(part)] if part['body'] else []) +[poly(p['mask'] or p['cu']) for p in part['pads'] if p['cu']])
def hole_family(reference, pad):
    if reference.startswith('SW'):
        return 'leg' if pad['plated'] else 'locator'
    if reference.startswith('H'):
        return 'mount'
    if reference == 'J1' and pad['plated'] and not pad['num']:
        return 'usb_guide'
    return 'usb'


def holes(data):
    for ref,f in data['parts'].items():
        for p in f['pads']:
            if f.get('fp')=='USB_C_HK_J7C_0165B_Straddle' and p['drill'] and p['drill'][2]==.10:
                continue  # Capped layer interconnect in a bilateral solder land.
            if p['drill']:
                a,b,r=p['drill']
                yield dict(ref=ref,pin=p['num'],net=p['net'],a=a,b=b,r=r,
                           family=hole_family(ref, p),
                           axis=axis(a,b),land=poly(p['mask'] or p['cu']) if p['plated'] else None)

def evaluate(data):
    hs=list(holes(data)); parts=data['parts']; tree=STRtree([h['axis'] for h in hs])
    surface={r:physical(f) for r,f in parts.items() if f['body'] or r=='J1'}
    sm=[]; wires=[]; pairs=[]; warnings=[]
    for ref,sh in surface.items():
        for index in tree.query(sh,predicate='dwithin',distance=10):
            h=hs[index]
            if ref==h['ref']: continue
            wall=sh.distance(h['axis'])-h['r']
            ring=sh.distance(h['land']) if h['land'] is not None else wall
            sm.append((round(ring,5),round(wall,5),ref,h['ref'],h['pin'],h['family']))
    for i in sorted(100+int(ref[2:]) for ref in parts if ref.startswith("SW") and ref[2:].isdigit()):
        led,r='LED'+str(i),'R'+str(i)
        pairs.append((round(surface[led].distance(surface[r]),5),led,r))
    for t in data['tracks']:
        path=axis(t['a'],t['b'])
        for i in tree.query(path,predicate='dwithin',distance=6):
            h=hs[i]
            w=path.distance(h['axis'])-t['w']/2-h['r']
            ring=path.distance(h['land'])-t['w']/2 if h['land'] is not None else w
            if h['net'] and h['net']==t['net']:
                continue
            wires.append((round(w,5),round(ring,5),h['ref'],h['pin'],t['net'],t['layer'],t['id'],h['family']))
    for ref,sh in surface.items():
        if ref=='J1':continue
        for other,sh2 in surface.items():
            if other<=ref:continue
            d=sh.distance(sh2)
            if d<1.2: warnings.append((round(d,5),ref,other))
    return {k:sorted(v) for k,v in dict(smd=sm,wires=wires,pairs=pairs,near_parts=warnings).items()}
if __name__=='__main__':
    dat=json.loads(Path(sys.argv[1]).read_text())
    report=evaluate(dat)
    Path(sys.argv[2]).write_text(json.dumps(report),encoding='utf-8')
    for k in ('smd','wires'):
        print(k)
        for cat in ('leg','locator','mount','usb'):
            rows=[r for r in report[k] if r[-1]==cat]
            print(cat,*rows[:4], 'under 1.5:',len([r for r in rows if r[0]<1.5]))
    print('SMT at leg per reference', {r:min(x[0] for x in report['smd'] if x[2]==r and x[-1]=='leg') for r in sorted(set(x[2] for x in report['smd'] if x[-1]=='leg' and x[0]<2.05))})
    print('pairs',min(report['pairs']),max(report['pairs']),'near',report['near_parts'][:18])
