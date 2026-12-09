"""Check assembly and routing setbacks on actual footprint openings, drill capsules and zone pours."""
from measure import *
from collections import Counter
from shapely import make_valid
import numpy as np
def profile(vals):
    x=sorted(vals);return dict(minimum=round(x[0],5),median=round(statistics.median(x),5),maximum=round(x[-1],5),count=len(x))


def copper_layers(track):
    """Read the physical via span; also accept earlier temporary geometry exports."""
    if 'layers' in track:
        return set(track['layers'])
    index = track['layer']
    return {index} if index >= 0 else {-1: {0,1,2,3}, -2: {0,1}, -3: {2,3}}[index]


def via_drill_clearances(vias, holes):
    """Minimum wall-to-wall distances include same-net vias as well as foreign vias."""
    centers = [Point(via['a']) for via in vias]
    tree = STRtree(centers)
    largest_radius = max(via['drill']/2 for via in vias)
    rows = []
    for hole in holes:
        centerline = hole['axis']
        bound = centerline.distance(centers[tree.nearest(centerline)]) + largest_radius + .001
        nearby = tree.query(centerline, predicate='dwithin', distance=bound)
        gap, index = min((centerline.distance(centers[i])-hole['r']-vias[i]['drill']/2, i) for i in nearby)
        via = vias[index]
        rows.append({'ref': hole['ref'], 'pad': hole['pin'], 'family': hole['family'],
                     'via_uuid': via['id'], 'via_net': via['net'], 'via_xy_mm': via['a'],
                     'via_drill_mm': via['drill'], 'drill_wall_to_drill_wall_mm': round(gap, 5)})
    return {'basis': 'Finished via bore to finished component bore, XY shortest distance; all nets included.',
            'minimum_by_family': {family:min((row for row in rows if row['family']==family),
                                               key=lambda row:row['drill_wall_to_drill_wall_mm'])
                                  for family in sorted({h['family'] for h in holes})},
            'per_hole': rows}


def check(d):
    report=evaluate(d);hs=list(holes(d))
    traces=d['tracks']; parts=d['parts']
    wires=[axis(t['a'],t['b']) for t in traces];tree=STRtree(wires)
    smd=report['smd'];pairs=report['pairs']
    zone_min={};zone_j={};hrows=[];stray=[];intrinsic=[];zones=[]
    for z in d['zones']:
        for l,polys in z['fill'].items():
            if not polys:continue
            zones.append((z['name'],z['net'],l,make_valid(poly(polys))))
    allowed={'mount':2.5,'locator':1.75,'leg':1.80,'usb':1.0,'usb_guide':.20}
    allowed={key:value for key,value in allowed.items() if any(h['family']==key for h in hs)}
    for h in hs:
        ref=h['ref']; pin=h['pin'];cat=h['family'];land=h['land']
        closest=(999,None);wall=(999,None);same=[]
        radius=12
        nearby=tree.query(h['axis'],predicate='dwithin',distance=radius)
        for i in nearby:
            t=traces[i];r=t['w']/2;g=wires[i].distance(h['axis'])-r-h['r']
            e=wires[i].distance(land)-r if land is not None else g
            if t['net']==h['net'] and h['net']:
                if e<allowed[cat]+.002:same.append((i,e))
                continue
            closest=min(closest,(e,t['id']));wall=min(wall,(g,t['id']))
        # Count only the conductors connected to this land within the protected area.
        # A disconnected same-net via or passing segment still fails.
        if same:
            reach=land.buffer(allowed[cat]+.005)
            geom={i:wires[i].buffer(traces[i]['w']/2,quad_segs=18).intersection(reach) for i,_ in same}
            active={i for i,_ in same if geom[i].intersects(land)}
            while True:
                grow={i for i,_ in same if i not in active and any(
                    copper_layers(traces[j]) & copper_layers(traces[i])
                    and geom[i].intersects(geom[j]) for j in active)}
                if not grow:break
                active.update(grow)
            for i,e in same:
                if i not in active:stray.append(dict(ref=ref,pin=pin,net=traces[i]['net'],uuid=traces[i]['id'],gap_mm=round(e,5)))
            intrinsic.extend((ref,pin,traces[i]['id']) for i in active)
        for name,net,l,geom in zones:
            if h['net'] and net==h['net']:continue
            wall_gap=geom.distance(h['axis'])-h['r']
            land_gap=geom.distance(land) if land is not None else wall_gap
            k=name+'|'+cat
            for table,gap in ((zone_min,land_gap),(zone_j,wall_gap)):
                if k not in table or gap<table[k][0]:table[k]=[round(gap,5),ref,pin,int(l)]
        hrows.append(dict(ref=ref,pin=pin,family=cat,xy=h['a'],copper_edge_to_ring_or_bore_mm=round(closest[0],5),copper_edge_to_bore_mm=round(wall[0],5),nearest_uuid=closest[1]))
    surface={}
    for cat in allowed:
        all_=[r for r in smd if r[-1]==cat]
        surface[cat]=dict(nearest=all_[0],nearest_excluding_fixed_J1=next(r for r in all_ if r[2]!='J1'))
    counts = Counter(h['family'] for h in hs)
    metrics={'pcb_sha256':d['hash'],'units':'mm','surface_geometry':'Union in XY of the exterior mask opening, land and worst-case package envelope; USB receptacle includes its row of solder lands and plated shield anchors. Unnumbered plated alignment rings on J1 are electrically isolated. Mechanical CAD measures the shield.',
      'reference':'Plated rings measured to actual top solder-mask opening. Nonplated holes measured from the finished wall. Trace/via widths and all four copper layers included.',
      'surface_to_hole':surface,'switch_solder_lands':counts['leg'],'locators':counts['locator'],'mounts':counts['mount'],'usb_slots':counts['usb'],'usb_plated_guides':counts['usb_guide'],
      'led_to_own_resistor':profile([r[0] for r in pairs]),'led_resistor_by_key':pairs,
      'surface_to_switch_ring':sorted(r for r in smd if r[-1]=='leg' and r[0]<7),
      'nearest_other_footprints_by_assembly_envelope':report['near_parts'][:16],
      'per_hole':hrows,'connected_own_pad_departure_items':len(intrinsic),'same_net_unrelated_in_clearance':stray,
      'zone_setback_by_fill_and_hole_type':zone_min,'zone_to_drill_wall':zone_j,
      'routing_setback_per_hole':{c:{k:profile([r[k] for r in hrows if r['family']==c and r[k]<999]) for k in ('copper_edge_to_ring_or_bore_mm','copper_edge_to_bore_mm')} for c in allowed},
      'limits':{'component_to_switch_ring':2.10,'each_LED_to_own_resistor':5.00,'foreign_copper_to_switch_ring':1.78,'routing_to_locator':1.75,'routing_to_mount':2.50,'foreign_routing_to_USB_shell_pad':1.0,'routing_to_isolated_USB_guide_ring':.20},
    }
    errors=[]
    if surface['leg']['nearest'][0]<2.1:errors.append('SMT/switch ring')
    if pairs[0][0]<5:errors.append('LED/resistor')
    for row in hrows:
        c=row['family'];v=row['copper_edge_to_ring_or_bore_mm']
        if v<{'leg':1.78,'mount':2.5,'locator':1.75,'usb':1.0,'usb_guide':.20}[c]-.001:errors.append(row)
    for k,record in zone_min.items():
        cat=k.rsplit('|',1)[1]
        if cat=='usb':continue
        if record[0]<{'leg':1.77,'locator':1.75,'mount':2.5,'usb_guide':.12}[cat]-.002:errors.append(['zone',k,record])
    if stray:errors.append(['unrelated same-net copper',len(stray)])
    metrics['failures']=errors
    vias = [t for t in traces if t['drill']]
    if vias:
        metrics['routing_via_drills'] = via_drill_clearances(vias, hs)
    return metrics
if __name__=='__main__':
    d=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    out=check(d)
    Path(sys.argv[2]).write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
    print('gaps',out['routing_setback_per_hole'],'stray',out['same_net_unrelated_in_clearance'][:9],'fail',out['failures'][:10])
