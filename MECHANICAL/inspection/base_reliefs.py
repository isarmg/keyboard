"""Measure every circular floor under the direct-solder switches in the released base."""
import math

from hardware_design import BASE_RELIEFS, BASE_TOP, KEY_COUNT, PCB_SEAT_Z, pcb_to_case
from .geometry import circular_edges, near, require


def pocket_floors(base, board_rings):
    relief = BASE_RELIEFS
    source = {kind: {(x, round(y + pcb_to_case(0,0)[1], 5)) for x,y,z,r in board_rings
                     if near(z,0) and near(r,radius)}
              for kind,radius in [('post',2.50),('solder',.60)]}
    require(len(source['post']) == KEY_COUNT and len(source['solder']) == 2*KEY_COUNT,
            'Incomplete native PCB locating holes or switch-terminal apertures')
    circles = circular_edges(base)
    floors = {}
    expected_floor_areas = [math.pi * (diameter/2 - relief.floor_radius)**2
                            for diameter in (relief.post_diameter, relief.solder_diameter)]
    for face in base.Faces():
        b = face.BoundingBox()
        if (face.geomType()=='PLANE' and near(b.zmin,relief.floor_z) and near(b.zmax,relief.floor_z)
                and any(near(face.Area(), area) for area in expected_floor_areas)):
            floors[(round(b.center.x,4),round(b.center.y,4))] = face
    measurements = {}
    for kind, diameter in [('post',relief.post_diameter), ('solder',relief.solder_diameter)]:
        flat_r = round(diameter/2 - relief.floor_radius,4)
        for x,y in source[kind]:
            floor = floors.get((x,y))
            require(floor is not None and near(floor.Area(), math.pi*flat_r**2)
                    and (x,y,relief.floor_z,flat_r) in circles
                    and (x,y,BASE_TOP,diameter/2) in circles,
                    f'Wrong {kind} floor aligned to PCB hole at {(x,y)}')
        measurements[kind] = {'count':len(source[kind]), 'mouth_diameter_mm':diameter,
                              'floor_flat_diameter_mm':round(2*flat_r,4),
                              'PCB_hole_centers_xy_mm':sorted(source[kind])}
    require(len(floors)==3*KEY_COUNT, 'Unexpected blind floors in the base')
    peak = PCB_SEAT_Z - relief.finished_solder_height
    error = relief.board_deflection + relief.floor_machining_error + relief.installed_base_flush_error
    solder_gap = peak - relief.floor_z - error - relief.board_thickness_error - relief.seat_error
    post_gap = 1.60 - relief.floor_z - error
    field_gap = (PCB_SEAT_Z - BASE_TOP - error
                 - relief.board_thickness_error - relief.seat_error)
    require(min(solder_gap, post_gap, field_gap)>0, 'Insufficient aluminium clearance in the tolerance stack')
    return {'native_aligned_pockets':measurements, 'floor_z_mm':relief.floor_z,
            'nominal_remaining_base_stock_mm':relief.floor_z, 'floor_blend_radius_mm':relief.floor_radius,
            'max_solder_below_back_copper_mm':relief.finished_solder_height,
            'nominal_peak_to_local_floor_mm':round(peak-relief.floor_z,4),
            'worst_peak_to_local_floor_mm':round(solder_gap,4), 'worst_post_to_local_floor_mm':round(post_gap,4),
            'worst_back_copper_to_flat_field_mm':round(field_gap,4),
            'relative_deflection_allowance_mm':relief.board_deflection,
            'floor_machining_and_installed_flush_mm':[relief.floor_machining_error,relief.installed_base_flush_error],
            'board_thickness_and_seat_error_mm':[relief.board_thickness_error,relief.seat_error],
            'minimum_post_tip_z_mm':1.60, 'scope':'Insulation films are user-made and are not represented in these dimensions. The 0.20 mm relative excursion is a first-article limit, not an FEA prediction.'}
