"""Reconstruction from KRCONN TCR31-16121602-01 drawing C-DWG-TCR31-01 Rev. B.

Local +Y faces the plug. Distances along the connector are measured back from
its tongue tip. Z zero is the raw connector's solder-tail plane/mating axis.
See PCB/3D/KRCONN-TCR31-16121602-01-model.md for datums and measured approximations.
"""
from pathlib import Path

import cadquery as cq

ROOT = Path(__file__).resolve().parents[2]
MPN = "KRCONN-TCR31-16121602-01"
TIP, LIP, BACK, TAIL = 1.75, 2.45, 6.35, 7.25
CENTER = 0
COLORS = {"steel": (.72,.74,.76), "over": (.59,.64,.68),
          "plastic": (.16,.17,.18), "gold": (.81,.61,.23), "plate": (.72,.72,.71)}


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


def contacts():
    # Bottom view and recommended PCB pattern establish the tail columns.
    # Each buried path connects its physical endpoints inside the nylon. Its
    # bends are representative, since the vendor does not publish a lead frame.
    rows = ((1,{1:3.36,4:2.56,5:1.75,6:1.25,7:.75,8:.25,9:-2.56,12:-3.36}),
            (-1,{1:-3.04,4:-2.25,5:-1.75,6:-1.25,7:-.75,8:-.25,9:2.25,12:3.04}))
    pins = []
    for side,tails in rows:
        for number,tail in tails.items():
            mating = (6.5-number)*.5*side
            start = .55 if number in (1,4,9,12) else 1.05
            stations = [(start,mating,side*.31,.19),(start+.09,mating,side*.32,.24),
                        (2.83,mating,side*.32,.24),(3.17,mating,side*.45,.21),
                        (4.55,mating,side*.45,.18),(5.03,mating,side*.47,.18),
                        (5.85,tail,side*.47,.18),(6.24,tail,.05,.18),(TAIL,tail,.05,.18)]
            pins.append(loft([rect(w,.10,0,x,d,z) for d,x,z,w in stations]))
    return cq.Compound.makeCompound(pins)


def shields():
    blank = body([(LIP,8.94,3.16,1.22),(BACK,8.94,3.16,1.22)])
    bore = body([(LIP-.01,8.46,2.68,1.01),(LIP+.15,8.34,2.56,.97),
                 (BACK+.01,8.34,2.56,.97)])
    shell = blank.cut(bore)
    # Pertinent openings at the rear of the underside are visible in the
    # manufacturer's bottom view. The first 2.45 mm of tongue remains bare.
    for s in (-1,1):
        lo,hi=sorted((s*3.02,s*4.58))
        shell=shell.cut(block(lo,hi,5.21,BACK+.01,-1.70,-.42))
        lo,hi=sorted((s*1.73,s*2.81))
        shell=shell.cut(block(lo,hi,4.43,4.78,-1.70,-1.23))
    shell=shell.cut(block(-1.70,1.70,5.04,5.26,-1.70,-1.22))
    cap_blank=body([(LIP,9.54,3.76,1.52),(BACK,9.54,3.76,1.52)])
    cap=cap_blank.cut(blank).intersect(block(-4.9,4.9,LIP,BACK,0,1.89))
    # Front outline steps in before the shoulder turns out to the lateral ear.
    for s in (-1,1):
        lo,hi=sorted((s*4.48,s*4.9))
        cap=cap.cut(block(lo,hi,LIP-.01,2.98,0,1.89))
    cap=cap.cut(block(-1.21,1.21,5.79,BACK+.01,1.49,2.))
    for sign in (-1,1):
        # Outboard turned ledge, behind the short front lip. Its shallow side
        # forming rides above the PCB. The two through-board tabs are separate.
        lo,hi=sorted((sign*4.40,sign*5.53))
        shelf=(cq.Workplane("XY").box(hi-lo,3.36,.30).edges("|Z").fillet(.18)
               .translate(((lo+hi)/2,y(4.67),.205)).val())
        cap=cap.fuse(shelf.cut(blank))
    for x,d in ((-2.68,3.50),(2.68,3.50),(-2.68,5.30),(2.68,5.30),
                (-1.20,4.73),(1.20,4.73),(0,4.00)):
        cap=cap.cut(cq.Solid.makeCylinder(.29,.04,(x,y(d),1.85)))
    return shell.clean(),cap.clean()


def rear_stake(side):
    # Side view dimensions the 0.40 mm-long straight shank and 0.60 mm
    # projection below the contact-tail plane. Root joins the rear shell.
    x=4.32
    wp=cq.Workplane("YZ",origin=(x-.15,0,0))
    a,b,c=y(6.10),y(6.72),y(7.20)
    formed=(wp.moveTo(a,.73).lineTo(b,.60)
            .threePointArc((c+.02,.47),(c-.20,.12)).lineTo(c-.20,-.51)
            .radiusArc((c-.11,-.60),-.09).lineTo(c+.11,-.60)
            .radiusArc((c+.20,-.51),-.09).lineTo(c+.20,.10)
            .threePointArc((c+.27,.19),(b,.27)).lineTo(a,.40)
            .close().extrude(.30).val())
    return formed if side>0 else formed.mirror("YZ")


def front_stake(side):
    # Stock front pair: 11.65-mm metal centre spacing, sheet .30, length 1.20,
    # 1.14 behind the front of the shield, and 0.65 below the solder tail plane.
    tab=(cq.Workplane("XZ",origin=(0,y(LIP+1.14-.60),0))
         .moveTo(4.47,.62).lineTo(4.64,.43)
         .threePointArc((4.76,.35),(4.93,.35)).lineTo(5.57,.35)
         .threePointArc((5.86,.23),(5.975,-.09))
         .lineTo(5.975,-.65).lineTo(5.675,-.65).lineTo(5.675,-.09)
         .threePointArc((5.65,.02),(5.57,.05)).lineTo(4.93,.05)
         .threePointArc((4.62,.11),(4.44,.28)).close().extrude(1.20).val())
    return tab if side>0 else tab.mirror("YZ")


def components():
    shell,over=shields()
    pins=contacts()
    tongue=body([(0,5.98,.47,.16),(.18,6.33,.70,.20),(.66,6.59,.70,.21),
                 (2.82,6.59,.70,.21),(3.08,6.59,1.20,.26),(4.45,6.59,1.20,.26)])
    root=body([(4.45,7.44,1.96,.52),(4.65,8.28,2.50,.90),(BACK,8.28,2.50,.90)])
    mid=body([(.12,6.04,.15,.04),(.53,6.53,.15,.04),(.71,6.59,.15,.04),
              (1.25,6.59,.15,.04),(1.33,6.40,.15,.04),(4.41,6.40,.15,.04),
              (4.59,7.18,.15,.04),(5.83,7.18,.15,.04)])
    plastic=tongue.fuse(root).cut(mid).cut(pins).clean()
    result={"J1_shell":(shell,"steel"),"J1_outer_shell":(over,"over"),
            "J1_housing":(plastic,"plastic"),"J1_midplate":(mid,"plate"),
            "J1_contacts":(pins,"gold")}
    for s,label in ((-1,"left"),(1,"right")):
        result["J1_front_"+label]=(front_stake(s).cut(shell).cut(over).clean(),"over")
        result["J1_fork_"+label]=(rear_stake(s).cut(shell).cut(over).clean(),"steel")
    return result


def export(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    assembly=cq.Assembly(name=MPN)
    for name,(part,material) in components().items():
        assembly.add(part,name=name,color=cq.Color(*COLORS[material]))
    assembly.export(str(path))


if __name__ == "__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=ROOT/"PCB/3D"/(MPN+".step"))
    export(parser.parse_args().output)
