"""Inspect the low board's screened switch/socket stack and its flat base deck."""
from math import sqrt

import cadquery as cq
import pcbnew
from shapely.geometry import Polygon

import hardware_design as design
from .geometry import near, require
from .installation import obround


def _solder_envelopes(board_path):
    board = pcbnew.LoadBoard(str(board_path))
    fp = board.FindFootprintByReference('J1')
    envelopes = {}
    for pad in fp.Pads():
        if pad.GetAttribute() != pcbnew.PAD_ATTRIB_PTH:
            continue
        polygon = pad.GetEffectivePolygon(pcbnew.B_Cu)
        require(polygon.OutlineCount()==1, 'Unexpected disconnected backside anchor/locator pad')
        chain = polygon.COutline(0)
        ring = [design.pcb_to_case(pcbnew.ToMM(v.x), pcbnew.ToMM(v.y))
                for v in (chain.CPoint(i) for i in range(chain.PointCount()))]
        # Worst radial growth covers the 0.15 mm solder spread plus independent
        # ±0.10 mm XY registration. Buffer chords are conservatively enlarged.
        profile = Polygon(ring).buffer(.15+sqrt(2)*.10+.001,quad_segs=32)
        allowance = design.BASE_RELIEFS
        loss = (allowance.board_thickness_error + allowance.seat_error + allowance.board_deflection
                + allowance.floor_machining_error + allowance.installed_base_flush_error)
        height = design.USB.finished_stake_solder_height
        lowest = design.PCB_SEAT_Z - height - loss
        x=pcbnew.ToMM(pad.GetPosition().x)
        name = pad.GetNumber() or ('locator_left' if x<design.USB.x else 'locator_right')
        envelopes[name] = (cq.Workplane('XY',origin=(0,0,lowest))
                                     .polyline(list(profile.exterior.coords)[:-1]).close()
                                     .extrude(height).val())
    require(len(envelopes)==6, 'Expected four shell anchors and two independent plated alignment holes')
    return envelopes


def low_board_fit(parts, board_path, source_gauge):
    u = design.USB
    rel = design.BASE_RELIEFS
    shell = cq.Compound.makeCompound([s for n,s in parts.items() if n.startswith('J1_')])
    base = parts['Base']
    gauge_width, gauge_height, radius, y0, y1 = source_gauge
    down_error = rel.board_deflection + .04 + rel.floor_machining_error + rel.installed_base_flush_error
    maximum = obround(gauge_width+.20,gauge_height,radius,y0-.10,y1+.10,
                      center_z=u.shell_gauge_center_z-down_error)
    base_gap = maximum.distance(base)
    tolerance = u.machined_profile_tolerance
    loaded_shell = obround(gauge_width + 2*(.10+tolerance),
                           gauge_height + 2*(rel.board_deflection+.04+tolerance),
                           radius+tolerance, y0-.10-tolerance, y1+.10+tolerance,
                           center_z=u.shell_gauge_center_z)
    loaded_upper_gap = loaded_shell.distance(parts['Upper'])
    require(loaded_upper_gap>1e-5, 'Loaded and registered maximum socket hits the machined sidewall')
    solders = {ref: round(envelope.distance(base),6)
               for ref,envelope in _solder_envelopes(board_path).items()}
    require(min(base_gap,*solders.values()) > .05, 'USB solder or shell reaches the flat base with loaded tolerances')
    sleeve_xy = shell.BoundingBox()
    paired = {}
    for name in ('SW7','SW8'):
        switch = parts[name]
        def is_body(solid):
            extent=solid.BoundingBox()
            return near(extent.xlen,15.) and near(extent.ylen,15.)
        body, = [s for s in switch.Solids() if is_body(s)]
        projections = [s.BoundingBox() for s in switch.Solids() if s.BoundingBox().zmin < body.BoundingBox().zmin-.05]
        # The locating post and both feet extend below the switch housing. For
        # these solids prove XY separation over the whole ±0.10 mm window.
        independent = [sqrt(max(0,b.xmin-sleeve_xy.xmax-.10,sleeve_xy.xmin-b.xmax-.10)**2
                            +max(0,b.ymin-sleeve_xy.ymax-.10,sleeve_xy.ymin-b.ymax-.10)**2) for b in projections]
        minimum = body.BoundingBox().zmin - sleeve_xy.zmax
        nominal = shell.distance(switch)
        require(len(projections)==3 and min(independent)>.05 and minimum>=u.minimum_paired_switch_gap-1e-6,
                f'Nominal purchased geometry fails the paired first-article gauge at {name}')
        paired[name] = {'nominal_body_to_shield_vertical_mm':round(minimum,6),
                        'nominal_all_material_distance_mm':round(nominal,6),
                        'minimum_post_or_terminal_XY_bound_after_registration_mm':round(min(independent),6)}
    return {'flat_base_top_z_mm':design.BASE_TOP,'under_connector_pocket_depth_mm':0.,
            'nominal_complete_socket_to_base_mm':round(shell.distance(base),6),
            'maximum_registered_and_loaded_barrel_to_base_mm':round(base_gap,6),
            'maximum_registered_and_loaded_barrel_to_upper_mm':round(loaded_upper_gap,6),
            'maximum_solder_envelope_to_base_mm':solders,'maximum_finished_peak_mm':u.finished_stake_solder_height,
            'socket_registration_each_XY_mm':.10,'solder_spread_mm':.15,'body_down_stack_mm':down_error,
            'paired_switches':paired,'minimum_actual_paired_gap_before_load_mm':u.minimum_paired_switch_gap,
            'allowable_upward_board_motion_mm':rel.board_deflection,'combined_pair_gauging_uncertainty_mm':u.paired_measurement_uncertainty,
            'guaranteed_gap_for_measured_accepted_pairs_mm':round(u.minimum_paired_switch_gap-rel.board_deflection-u.paired_measurement_uncertainty,5),
            'first_article':'Measure both installed switch undersides against the highest actual metal over their overlap including the XY placement window. Confirm the measured unloaded gap meets the recorded first-article minimum. CAD establishes nominal fit; this incoming and assembly screening is required.'}
