"""Measure the new deck, squares and finished solder against reopened USB13 solids."""
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import cadquery as cq
import pcbnew
from shapely import union_all
from shapely.affinity import translate
from shapely.geometry import Point, Polygon, box

import case_parts as s
from FAB.cam_connectivity import image
from MECHANICAL.inspection.geometry import openings_by_center, require, rounded_rectangle, section_at
from MECHANICAL.inspection.installation import obround
from MECHANICAL.inspection.usb_low_board import _solder_envelopes
from MECHANICAL.model.step import exact_bounds


def planar(face):
    def points(w):
        return [(p.x,p.y) for p in w.sample(.00025)[0]]
    return Polygon(points(face.outerWire()),[points(w) for w in face.innerWires()])


def rounded(x0,x1,y0,y1,r):
    return box(x0+r,y0+r,x1-r,y1-r).buffer(r,quad_segs=128)


def fields(base,z):
    return union_all([planar(f) for f in section_at(base,z).Faces()])


def deck_and_pockets(up,base,board,board_path,sites,j1,back):
    shape=pcbnew.SHAPE_POLY_SET()
    require(board.GetBoardPolygonOutlines(shape,False) and shape.OutlineCount()==1,'PCB outline')
    bb=shape.BBox()
    pcb_xy=[pcbnew.ToMM(n) for n in (bb.GetWidth(),bb.GetHeight())]
    require(all(abs(a-b)<.001 for a,b in zip(pcb_xy,(70.94,51.2))) and max(pcb_xy)<=100,'PCB size')
    require(not [fp for fp in board.GetFootprints() if not fp.IsDNP() and fp.GetLayer()==pcbnew.B_Cu],
            'A fitted part is present on the back of the PCB')
    # Measure the actual outlines just below and above the switch seat, not the tooling specs.
    openings=openings_by_center(section_at(up,s.SWITCH_SEAT_Z-.03).Faces())
    for label,x,y,_ in sites:
        rounded_rectangle(openings[(x,y)],14.2,14.2,1.,label)
    clips = openings_by_center(section_at(up, s.main.CLIP_SEAT_Z-.03).Faces())
    for label,x,y,axis in sites:
        extent = clips[(x,y)].BoundingBox()
        dims = (extent.xlen, extent.ylen)
        expected = (15.2,14.2) if axis=='X' else (14.2,15.2)
        require(all(abs(a-b)<1e-4 for a,b in zip(dims,expected)), f'{label}: wrong snap recess axis')
    deck=[f for f in up.Faces() if f.Area()>1000 and abs(f.Center().z-s.EXTERIOR_TOP)<1e-5]
    require(len(deck)==1 and len(deck[0].innerWires())==13,'12 switch openings and one indicator')
    ub,bb=exact_bounds(up),exact_bounds(base)
    require(abs(ub.zmax-s.EXTERIOR_TOP)<1e-6 and abs(ub.zmin-s.CASE_BOTTOM)<1e-6 and abs(bb.zmin-s.CASE_BOTTOM)<1e-6,'7.00 mm enclosure from the underside')
    skirt_gap=s.components.KEYCAP_SKIRT_Z-3.05
    require(abs(skirt_gap-1.85)<1e-6,'skirt clearance')
    area=rounded(*s.FIELD_BOUNDS,.9)
    sq={}; margins=[]; groups=list(s.switch_groups(board,sites)); centres=s.full_pocket_sites(sites)
    for name,g in groups:
        x,y=centres[name]
        q=rounded(x-7.10,x+7.10,y-7.10,y+7.10,1.)
        require(area.covers(q),f'{name}: square opens into perimeter')
        for px,py,r in g:
            margins.append(q.boundary.distance(Point(px,py))-r)
        sq[name]=q
    require(len(sq)==12 and len(margins)==36 and min(margins)>=.049,'native hole envelopes')
    # Read actual material around the pocket floors, including the coplanar perimeter.
    outer = planar(cq.Face.makeFromWires(s.base_outline()))
    section_errors={}
    for z in (s.SQUARE_FLOOR-.02,s.SQUARE_FLOOR+.02,s.BASE_FIELD_Z-.02):
        holes=list(sq.values()) if z>s.SQUARE_FLOOR else []
        holes+=[Point(x,y).buffer(s.BASE_BORE_D/2,quad_segs=128) for x,y in s.SEATS]
        target=outer.difference(union_all(holes))
        actual=fields(base,z)
        delta=actual.symmetric_difference(target).area
        require(delta<.10, f'Unexpected material at Z{z:.2f}: {delta:.4f} mm²')
        section_errors[round(z,2)]=round(delta,5)
    # Every one of the twelve recesses has its own uninterrupted floor.
    floors=[f for f in base.Faces() if f.geomType()=='PLANE' and f.BoundingBox().zlen<1e-5
            and abs(f.Center().z-s.SQUARE_FLOOR)<1e-5]
    require(len(floors)==12 and all(any(q.covers(Point(f.Center().x,f.Center().y)) for q in sq.values()) for f in floors),
            'Square floor location')
    floor_z=min(round(f.Center().z,5) for f in floors)
    fillet=[f for f in base.Faces() if f.geomType()=='TORUS' and f.BoundingBox().zmin<s.SQUARE_FLOOR+.001]
    require(not fillet,'Unexpected radius at a bottom pocket floor')
    with TemporaryDirectory() as work:
        subprocess.run(['kicad-cli','pcb','export','gerbers','--layers','B.Mask,B.Cu',
                        '--output',work+'/',str(board_path)], check=True, stdout=subprocess.DEVNULL)
        def bottom_layer(suffix):
            gerber, = Path(work).glob('*.'+suffix)
            return translate(image(gerber.read_bytes()),yoff=s.main.CASE_Y_DATUM)
        mask,copper=bottom_layer('gbs'),bottom_layer('gbl')
    # NPTH apertures expose laminate, not copper; do not mistake them for solder lands.
    mounts=union_all([Point(x,y).buffer(s.BASE_BORE_D/2+.002,quad_segs=128) for x,y in s.SEATS])
    mask_space=actual.distance(mask.difference(mounts))
    mount_to_copper=mask.intersection(mounts).distance(copper)
    # Hold the same minimum distance from the screw axis when the bore grows.
    require(mask_space>.001 and mount_to_copper+s.BASE_BORE_D/2>3.49
            and actual.intersection(mask).intersection(copper).area<1e-8,
            'bottom exposed copper overlaps deck or mechanical hole')
    solder={key:round(env.distance(back),5) for key,env in _solder_envelopes(board_path).items()}
    u=s.main.USB; loss=.20+.04+.03+.03
    shell=cq.Compound.makeCompound([j1['J1_shell'],j1['J1_outer_shell']])
    b=exact_bounds(shell)
    gauge=obround(u.maximum_shell_width+.20,u.maximum_shell_height,u.minimum_gauge_radius,
                  b.ymin-.10,b.ymax+.10,center_z=u.shell_gauge_center_z-loss)
    usb_clear=round(gauge.distance(back),5)
    require(min(usb_clear,*solder.values())>.05,'J1 loaded shell or solder touches the base')
    field=round(exact_bounds(base).zmax,4)
    gap=round(s.main.PCB_SEAT_Z-field,4)
    require(gap==.30 and round(field-floor_z,3)==.50,'back clearance/floor')
    return {'native_pcb_outline_mm':pcb_xy,'exterior_top_z_mm':s.EXTERIOR_TOP,'switch_seat_z_mm':s.SWITCH_SEAT_Z,
            'case_bottom_z_mm':s.CASE_BOTTOM,'case_height_mm':round(ub.zmax-ub.zmin,3),
            'original_switch_opening_xy_radius_mm':[14.2,14.2,1.],'fully_pressed_cap_skirt_to_deck_mm':round(skirt_gap,4),
            'switch_reliefs':{'count':len(sq),'square_xy_radius_mm':[14.20,14.20,1.0],'flat_floor_z_mm':floor_z,
                             'depth_mm':round(field-floor_z,4),'min_native_post_and_solder_envelope_xy_margin_mm':round(min(margins),5),
                             'minimum_stock_under_switch_pocket_mm':round(floor_z-s.CASE_BOTTOM,4),
                             'square_centres_xy_mm':{k:[round(q.centroid.x,4),round(q.centroid.y,4)] for k,q in sq.items()},
                             'pocket_floor_faces':len(floors),
                             'polygonised_section_symmetric_difference_mm2':section_errors},
            'bare_back_to_ordinary_field_nominal_mm':gap,
            'bottom_nonmount_mask_openings_to_field_xy_min_mm':round(mask_space,5),
            'mount_to_bottom_copper_xy_min_mm':round(mount_to_copper,5),
            'J1_maximum_registered_and_loaded_barrel_to_base_mm':usb_clear,'J1_loaded_solder_envelopes_to_base_mm':solder,
            'first_article_stack_budget_mm':{'worst_closing_stack':.34,'field_residual':round(gap-.34,3),
                'nominal_residual_at_0p50_solder_peak':round(s.main.PCB_SEAT_Z-.50-floor_z,3),
                'worst_residual_at_0p50_solder_peak':round(s.main.PCB_SEAT_Z-.50-floor_z-.34,3),
                'max_solder_peak_for_0p05_residual_under_full_stack':round(s.main.PCB_SEAT_Z-floor_z-.34-.05,3)}}
