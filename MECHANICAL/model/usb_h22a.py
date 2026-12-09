"""YWF PTCFW-H22A-132, reconstructed from P-TCF-200 A0, 2020-12-15.

Coordinates are in mm. Y=0 is the exterior plug entrance and the tongue tip is
recessed 1.75 mm. Board F.Cu, bottom of solder tails = Z0. The mating axis is
Z+0.35. The manufacturer does not provide the concealed lead-frame geometry.
"""
from pathlib import Path

import cadquery as cq

ROOT=Path(__file__).resolve().parents[2]
MPN="YWF-PTCFW-H22A-132"
TIP,CENTER=1.75,.35
STOP,LIP=4.45,4.45
COLORS={"steel":(.74,.76,.79),"over":(.60,.64,.68),"plastic":(.13,.14,.15),
        "gold":(.81,.61,.23),"plate":(.70,.72,.72),"emi":(.56,.65,.71)}


def y(depth):
    return -TIP-depth


def rect(width, height, radius, x, depth, z):
    """Closed rounded rectangle in a section normal to the insertion axis."""
    wp = cq.Workplane("XZ", origin=(x,y(depth),z))
    if radius == 0:
        return wp.rect(width,height).val()
    u,v,r = width/2,height/2,radius
    return (wp.moveTo(-u+r,-v).lineTo(u-r,-v).radiusArc((u,-v+r),-r)
            .lineTo(u,v-r).radiusArc((u-r,v),-r).lineTo(-u+r,v)
            .radiusArc((-u,v-r),-r).lineTo(-u,-v+r)
            .radiusArc((-u+r,-v),-r).close().val())


def loft(stations):
    return cq.Solid.makeLoft(stations,ruled=True)


def body(stations):
    return loft([rect(w,h,r,0,d,CENTER) for d,w,h,r in stations])


def block(x0,x1,d0,d1,z0,z1):
    return cq.Solid.makeBox(x1-x0,d1-d0,z1-z0,(x0,y(d1),z0))


def exposed_contacts():
    # Sheet 1 gives the exposed 0.25-mm contacts on the 0.50-mm interface grid.
    # Keep exposed mating strips and solder tails separate: no internal artwork
    # is shown connecting a particular intermediate tail to a tongue face.
    pieces=[]
    for sign in (1,-1):
        for number in (1,4,5,6,7,8,9,12):
            x=sign*(6.5-number)*.50
            begin=.35 if number in (1,4,9,12) else .90
            points=[(begin,CENTER+sign*.303,.19),(begin+.09,CENTER+sign*.31,.25),
                    (2.72,CENTER+sign*.31,.25),(2.94,CENTER+sign*.52,.23),
                    (4.42,CENTER+sign*.52,.23),(4.77,CENTER+sign*.47,.23)]
            pieces.append(loft([rect(w,.10,0,x,d,z) for d,z,w in points]))
    # Sheet 1 bottom view, solder tails; numerical widths 0.25 are called
    # out on all eight central tails, four pairs fall on 0.65-mm shared pads.
    # Outer-pair centre 3.27; the next centre is 0.85 further in.
    # A 0.60-wide pair comprises two approximately 0.20-wide tails.
    for sign in (-1,1):
        for col in (.25,.75,1.25,1.75,2.22,2.62,3.07,3.47):
            x=sign*col
            w=.25 if col<=1.75 else .20
            pieces.append(loft([rect(w,.25,0,x,d,z) for d,z in
                         ((5.76,.40),(6.05,.29),(6.27,.125),(7.29,.125))]))
    return cq.Compound.makeCompound(pieces)


def shields():
    # The steel encloses the reinforced root. Its leading edge is at the
    # illustrated mating stop, unlike conventional full-depth receiver sleeves.
    def section(d,w,h,r,z):
        return rect(w,h,r,0,d,z)
    innerblank=loft([section(d,8.74,1.63,.38,.35) for d in (LIP,6.18)])
    bore=loft([section(d,8.34,1.23,.20,.35) for d in (LIP-.01,6.19)])
    shell=innerblank.cut(bore)
    capblank=loft([section(d,9.40,2.23,.55,.355) for d in (LIP,7.50)])
    inner=loft([section(d,8.70,1.63,.30,.355) for d in (LIP-.01,7.51)])
    cap=capblank.cut(inner).cut(innerblank).intersect(block(-4.71,4.71,LIP,7.50,.025,1.47))
    # Top view: roof returns down both sides but leaves the solder row visible.
    cap=cap.cut(block(-3.54,3.54,6.08,7.51,.88,1.50))
    for side in (-1,1):
        a,b=sorted((side*3.52,side*3.85))
        cap=cap.cut(block(a,b,6.20,7.51,.92,1.50))
    for x,d in ((-2.73,5.14),(-2.47,5.53),(-2.22,5.14),
                (2.73,5.14),(2.47,5.53),(2.22,5.14),(0,5.16),(0,5.81)):
        cap=cap.cut(cq.Solid.makeCylinder(.16,.04,(x,y(d),1.44)))
    # The four laser marks on the underside are separate from the eight
    # visible in the opposite plan. Their small recesses represent the marks.
    for x in (-2.05,-1.48,1.48,2.05):
        shell=shell.cut(cq.Solid.makeCylinder(.16,.035,(x,y(5.22),-.47)))
    return shell.clean(),cap.clean()


def stake(side,front):
    x=5.35 if front else 5.65
    d=4.925 if front else 6.85
    length=.95 if front else 1.30
    # The supplier side view shows a short radius on the tip of each tab.
    tab=(cq.Workplane("XZ",origin=(0,y(d-length/2),0))
         .moveTo(4.52,.48).lineTo(4.68,.36)
         .threePointArc((4.73,.32),(4.83,.32)).lineTo(x-.17,.32)
         .threePointArc((x+.06,.23),(x+.15,-.04))
         .lineTo(x+.15,-.60).lineTo(x-.15,-.60).lineTo(x-.15,-.055)
         .threePointArc((x-.16,-.020),(x-.20,.02)).lineTo(4.82,.02)
         .threePointArc((4.59,.08),(4.43,.24)).close().extrude(length).val())
    return tab if side>0 else tab.mirror("YZ")


def locator(side):
    # The two small stamped guides behind the roots of the solder contacts are
    # visible in both the underside drawing and the catalog photograph.
    x=4.10
    section=cq.Workplane("YZ",origin=(x-.10,0,0))
    d=7.15
    # The free sheet above the PCB rises toward the root. Only the guide
    # shank goes below the solder plane; its width/depth are projected,
    # undimensioned values and must be checked on a production sample.
    tab=(section.moveTo(y(5.90),.27).lineTo(y(6.47),.27).lineTo(y(d-.10),.22)
         .lineTo(y(d+.14),.17).lineTo(y(d+.14),-.44)
         .lineTo(y(d+.07),-.60).lineTo(y(d-.07),-.60)
         .lineTo(y(d-.14),-.44).lineTo(y(d-.14),.005)
         .lineTo(y(6.45),.065).lineTo(y(5.90),.065).close().extrude(.20).val())
    return tab if side>0 else tab.mirror("YZ")


def components():
    pins=exposed_contacts()
    inner,cap=shields()
    tongue=body([(0,6.14,.48,.15),(.14,6.46,.70,.18),(.40,6.69,.70,.23),
                 (2.75,6.69,.70,.23),(2.94,6.69,1.20,.21),(STOP,6.69,1.20,.21)])
    # Under the stamped laminations the board-facing plastic root follows the
    # A–A stop and steps up ahead of the projecting rear tails.
    root=loft([rect(8.31,1.20,.19,0,d,.35) for d in (STOP,6.08)])
    back=loft([rect(7.70,.78,.12,0,d,.49) for d in (6.06,6.53)])
    mid=body([(.10,5.99,.20,.045),(.33,6.53,.20,.045),(.65,6.70,.20,.045),
              (1.27,6.70,.20,.045),(1.46,6.42,.20,.045),(4.44,6.42,.20,.045),
              (5.65,7.36,.20,.045)])
    # 0.10-mm EMI plate over and beneath the thicker tongue base; its small
    # faces remain independent material from the 0.20-mm midplate.
    emi=[]
    for s in (-1,1):
        z=CENTER+s*.585
        plate=loft([rect(6.61,.10,0,0,d,z) for d in (3.06,5.72)])
        emi.append(plate.cut(pins).cut(inner))
    shield_emi=cq.Compound.makeCompound(emi)
    plastic=tongue.fuse(root).fuse(back).cut(mid).cut(pins).cut(shield_emi)
    p={"J1_shell":(inner,"steel"),"J1_outer_shell":(cap,"over"),"J1_midplate":(mid,"plate"),
       "J1_emi":(shield_emi,"emi"),"J1_contacts":(pins,"gold")}
    for s,label in ((-1,"left"),(1,"right")):
        for front,n in ((True,"front"),(False,"fork")):
            part=stake(s,front).cut(inner).cut(cap).clean()
            p["J1_"+n+"_"+label]=(part,"steel")
        loc=locator(s).cut(inner).cut(cap).clean()
        p["J1_locator_"+label]=(loc,"steel")
        plastic=plastic.cut(loc)
    p["J1_housing"]=(plastic.cut(inner).cut(cap).clean(),"plastic")
    return p


def export(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    assembly=cq.Assembly(name=MPN)
    for name,(part,material) in components().items():
        assembly.add(part,name=name,color=cq.Color(*COLORS[material]))
    assembly.export(str(path))


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=ROOT/"PCB/3D"/(MPN+".step"))
    export(parser.parse_args().output)
