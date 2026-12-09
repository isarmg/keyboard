"""Trace the stock KRCONN connector’s 16 terminals and four shell tabs into the native PCB."""
import argparse
from hashlib import sha256
from itertools import combinations
from math import hypot
import json
from pathlib import Path

import cadquery as cq
import pcbnew
from shapely.geometry import Polygon

import hardware_design as design
from MECHANICAL.model.step import exact_bounds, model_leaves
from .geometry import near, require, section_at, volume
from .usb_tails import solder_lands

ROOT=Path(__file__).resolve().parents[2]


def ring(chain, origin):
    return [(pcbnew.ToMM(p.x-origin.x), -pcbnew.ToMM(p.y-origin.y))
            for p in (chain.CPoint(i) for i in range(chain.PointCount()))]


def sections(shape, z):
    result=[]
    for f in section_at(shape,z).Faces():
        require(not f.innerWires(),"Unexpected hollow steel leg")
        pts=f.outerWire().sample(.0001)[0]
        result.append(Polygon([(p.x,p.y) for p in pts]))
    return result


def register_footprint(board, model):
    fp=board.FindFootprintByReference("J1")
    require(fp and fp.GetValue()==design.USB.mpn and not fp.IsFlipped() and near(fp.GetOrientationDegrees(),0),
            "The KRCONN connector must occupy the specified front-side orientation")
    models=list(fp.Models())
    require(len(models)==1 and Path(models[0].m_Filename).name==model.name,"Incorrect native J1 STEP reference")
    transform=models[0]
    for vector,value in ((transform.m_Offset,0),(transform.m_Rotation,0),(transform.m_Scale,1)):
        require(all(near(a,value) for a in (vector.x,vector.y,vector.z)),"Unexpected model transform")
    xy=design.pcb_to_case(*(pcbnew.ToMM(a) for a in fp.GetPosition()))
    require(near(xy[0],design.USB.x) and near(xy[1],design.USB.outer_y) and
            near(design.BOARD_TOP_Z,design.USB.center_z) and near(design.USB.mount_standoff,0) and
            near(design.BOARD_TOP_Z-design.PCB_SEAT_Z,design.BOARD_THICKNESS),
            "Stock KRCONN socket axis and solder tails must register on the front copper")
    return fp,(*xy,design.BOARD_TOP_Z)


def stakes(board,fp,parts):
    origin=fp.GetPosition()
    pads={p.GetNumber():p for p in fp.Pads() if p.GetNumber().startswith("SH")}
    require(set(pads)=={"SH1","SH2","SH3","SH4"},"Expected four independently named shell lands")
    result={"front_stakes":{},"rear_stakes":{}}
    for group in ("front","rear"):
        front=group=="front"
        native_slot=(.70,1.65) if front else (.65,.90)
        factory_slot=(.60,1.50) if front else (.60,.80)
        hw,hl=(.30,1.20) if front else (.30,.40)
        expected_depth=.65 if front else .60
        for side,label in ((-1,"left"),(1,"right")):
            name=("SH3" if side<0 else "SH4") if front else ("SH1" if side<0 else "SH2")
            pad=pads[name]
            require(pad.GetAttribute()==pcbnew.PAD_ATTRIB_PTH and pad.GetNetname()=="GND" and
                    pad.IsOnLayer(pcbnew.F_Cu) and pad.IsOnLayer(pcbnew.B_Cu),"Unplated or floating anchor")
            sw,sl=(pcbnew.ToMM(v) for v in pad.GetDrillSize())
            require(near(sw,native_slot[0]) and near(sl,native_slot[1]),"Unexpected production finished slot")
            cut=pcbnew.SHAPE_POLY_SET()
            pad.GetEffectiveHoleShape().TransformToPolygon(cut,100,pcbnew.ERROR_INSIDE)
            slot=Polygon(ring(cut.COutline(0),origin))
            leaf=parts[("J1_front_" if front else "J1_fork_")+label]
            projection=sections(leaf,-.35)
            depth=-exact_bounds(leaf).zmin
            require(len(projection)==1 and near(depth,expected_depth),"Wrong steel tab count or length")
            blade=projection[0]
            xlo,ylo,xhi,yhi=blade.bounds
            require(near(xhi-xlo,hw) and near(yhi-ylo,hl) and slot.covers(blade),
                    f"{name} original stock steel intersects its native PCB aperture")
            hole_x,hole_y=(pcbnew.ToMM(v) for v in pad.GetPosition()-origin)
            require(near(hole_x,side*(5.82 if front else 4.32)) and
                    near(hole_y,5.34 if front else 8.95),"Wrong plate slot station")
            # A capsule is a line segment plus a disk. The corner of a maximum
            # tab, independently displaced in X/Y, must still lie in the minimum
            # finished capsule. The 11.65/11.64-mm span mismatch is retained.
            dx=abs(blade.centroid.x-hole_x)
            dy=abs(blade.centroid.y+hole_y)
            diameter, length=sw-.05,sl-.05
            short_axis=(hw+.05)/2+dx+.05
            long_axis=max(0,(hl+.05)/2+dy+.05-(length-diameter)/2)
            worst=diameter/2-hypot(short_axis,long_axis)
            require(worst>.018,f"Insufficient worst-case {name} corner clearance ({worst:.6f} mm)")
            copper=pcbnew.SHAPE_POLY_SET()
            pad.TransformShapeToPolygon(copper,pcbnew.F_Cu,0,100,pcbnew.ERROR_INSIDE)
            land=Polygon(ring(copper.COutline(0),origin))
            require(land.covers(slot),"Finished plated slot cuts into bare substrate outside its land")
            result[group+"_stakes"][label]={"native_pad":name,"net":"GND","blades":1,
                "center_local_xy_mm":[round(hole_x,5),round(-hole_y,5)],
                "supplier_recommended_finished_slot_mm":list(factory_slot),
                "project_finished_slot_mm":[round(sw,5),round(sl,5)],
                "nominal_steel_section_xy_mm":[round(xhi-xlo,5),round(yhi-ylo,5)],
                "nominal_steel_to_slot_wall_mm":round(blade.distance(slot.boundary),6),
                "nominal_copper_ring_minimum_mm":round(slot.distance(land.boundary),6),
                "radial_clearance_at_max_steel_min_slot_and_xy_displacement_mm":round(worst,6),
                "insertion_from_front_copper_mm":round(depth,5),
                "depth_above_pcb_back_mm":round(design.BOARD_THICKNESS-depth,5)}
    return result


def inspect(board_path,model_path):
    parts=dict(model_leaves(cq.Assembly.importStep(str(model_path))))
    expect={"J1_shell","J1_outer_shell","J1_housing","J1_midplate","J1_contacts",
            "J1_front_left","J1_front_right","J1_fork_left","J1_fork_right"}
    require(set(parts)==expect and all(s.isValid() for s in parts.values()),"Invalid KRCONN part hierarchy")
    board=pcbnew.LoadBoard(str(board_path))
    fp,placement=register_footprint(board,model_path)
    tip=exact_bounds(parts["J1_housing"]).ymax
    shell=exact_bounds(parts["J1_shell"])
    cap=exact_bounds(parts["J1_outer_shell"])
    exposed=tip-max(shell.ymax,cap.ymax)
    require(near(-tip,1.75) and near(exposed,2.45) and near(cap.zmax-shell.zmin,3.46),
            "Wrong setback, exposed tongue, or stock shield height")
    pin_map=solder_lands(board_path,parts["J1_contacts"].translate(placement),parts["J1_housing"].translate(placement))
    pins=parts["J1_contacts"].Solids()
    require(len(pins)==16 and pin_map["contact_count"]==16 and pin_map["land_count"]==12,"Expected 16 individual tails on 12 lands")
    pairs=list(combinations(pins,2))
    require(all(volume(a.intersect(b))<1e-7 for a,b in pairs),"Overlapping electrically distinct conductors")
    rows=pin_map["pins"]
    pads={p.GetNumber():p for p in fp.Pads() if p.GetAttribute()==pcbnew.PAD_ATTRIB_SMD}
    # From the supplier's bottom/contact drawing, the four common lands
    # contain two physical tails. Their exposed centres are separately resolved.
    xs={"A1":3.36,"B12":3.04,"A4":2.56,"B9":2.25,"A5":1.75,"A6":1.25,"A7":.75,"A8":.25,
        "B8":-.25,"B7":-.75,"B6":-1.25,"B5":-1.75,"B4":-2.25,"A9":-2.56,"B1":-3.04,"A12":-3.36}
    for p in pins:
        mate=cq.Workplane("XZ",origin=(0,tip-1.25,0)).newObject([p]).section().val()
        c=exact_bounds(mate).center
        row="A" if c.z>0 else "B"
        number=round(6.5+2*c.x*(1 if row=="B" else -1))
        pin=row+str(number)
        r=rows[pin]
        end_face=cq.Workplane("XZ",origin=(0,-8.997,0)).newObject([p]).section().val()
        dims=exact_bounds(end_face)
        end=-exact_bounds(p).ymin
        require(near(dims.xlen,.18) and near(dims.center.x,xs[pin]) and near(dims.zmin,0)
                and near(end,9.00) and near(r["mean_area_on_land_mm2"],.108),
                f"Incorrect solder tail position or overlap at {pin}")
        pad=pads[r["land"]]
        px,py=[pcbnew.ToMM(v) for v in pad.GetPosition()-fp.GetPosition()]
        w,h=[pcbnew.ToMM(v) for v in pad.GetSize()]
        require(pad.GetShape()==pcbnew.PAD_SHAPE_RECT,"Expected the supplier's rectangular signal land")
        min_width=.18-.05
        widths=[min(px+w/2,x+min_width/2)-max(px-w/2,x-min_width/2)
                for x in (xs[pin]-.05,xs[pin]+.05)]
        shortest=end-.15-.05
        min_length=min(shortest,py+h/2)-max(8.10+.05,py-h/2)
        require(min(widths)>.129 and min_length>.399,"Insufficient projected solder-tail area at tolerance limits")
        r.update(solder_tail_x_mm=round(xs[pin],5),end_y_mm=round(-end,5),
                 width_mm=round(dims.xlen,5),bottom_above_front_copper_mm=round(dims.zmin,5),
                 nominal_contact_overlap_xy_mm=[.18,.60],
                 minimum_projected_overlap_xy_mm=[round(min(widths),5),round(min_length,5)])
    return {"status":"pass","pass":True,"board_sha256":sha256(board_path.read_bytes()).hexdigest(),
            "model_sha256":sha256(model_path.read_bytes()).hexdigest(),"manufacturer":design.USB.manufacturer_source,
            "model":"Dimensioned reconstruction; stock component installed directly",
            "tongue_tip_setback_from_case_mm":round(-tip,5),"exposed_tongue_in_front_of_shield_mm":round(exposed,5),
            "tolerance_case":{"finished_slot_width_and_length_mm":.05,"tab_width_and_length_mm":.05,
                "relative_tail_or_tab_to_its_land_or_slot_each_xy_axis_mm":.05,
                "flat_tail_protrusion_from_rear_shell_mm":[.75,1.05]},
            "front_copper_world_z_mm":design.BOARD_TOP_Z,"back_copper_world_z_mm":design.PCB_SEAT_Z,
            "mounted_axis_world_z_mm":round(placement[2],4),
            "axis_below_enclosure_midplane_mm":round(design.STOCK_TOP/2-placement[2],4),
            "stock_steel_bottom_world_z_mm":round(placement[2]+shell.zmin,4),
            "stock_steel_top_world_z_mm":round(placement[2]+cap.zmax,4),
            "solder_tails":rows,"conductor_pairs_without_solid_overlap":len(pairs),**stakes(board,fp,parts),
            "physical_acceptance":"Check copper wetting, finished plated slots, tab fill, placement against the 0.05-mm relative tolerance budget, stock shield strength and two-orientation USB enumeration on the first article."}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board",type=Path,default=ROOT/"PCB/Atelier65-F446-1k.kicad_pcb")
    parser.add_argument("--model",type=Path,help="Stock KRCONN STEP (defaults to the PCB directory's 3D folder)")
    parser.add_argument("--output",type=Path,default=ROOT/"MECHANICAL/review/usb-solder-check.json")
    args=parser.parse_args()
    model=args.model or args.board.resolve().parent/"3D"/design.USB.step_filename
    result=inspect(args.board,model)
    args.output.write_text(json.dumps(result,indent=2)+"\n")
    print(result["status"],len(result["solder_tails"]),len(result["rear_stakes"]),len(result["front_stakes"]))


if __name__=="__main__":
    main()
