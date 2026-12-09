"""Review every pair in the native KiCad courtyard DRC against its installed STEP geometry."""
from collections import Counter
from hashlib import sha256
import json
import re

import cadquery as cq
import pcbnew

import hardware_design as design


def probe_face(fp):
    pad, = fp.Pads()
    if (pad.GetShape() != pcbnew.PAD_SHAPE_CIRCLE or
            pcbnew.F_Cu not in pad.GetLayerSet().Seq() or pad.GetSize().x != pad.GetSize().y):
        raise ValueError(f'Unsupported probe land on {fp.GetReference()}')
    pos = pad.GetPosition()
    x,y = design.pcb_to_case(pcbnew.ToMM(pos.x),pcbnew.ToMM(pos.y))
    z = design.PCB_SEAT_Z + design.BOARD_THICKNESS
    circle = cq.Wire.makeCircle(pcbnew.ToMM(pad.GetSize().x)/2,(x,y,z),(0,0,1))
    return cq.Face.makeFromWires(circle)


def check(parts, board_path, drc_path):
    findings = json.loads(drc_path.read_text())['violations']
    native_hash = sha256(drc_path.read_bytes()).hexdigest()
    provenance = json.loads(drc_path.with_name(drc_path.name + '.provenance.json').read_text())
    board_hash = sha256(board_path.read_bytes()).hexdigest()
    if (provenance['report_sha256'] != native_hash or
            provenance['input_sha256'][board_path.name] != board_hash):
        raise ValueError('Native DRC and board provenance do not match')
    board = pcbnew.LoadBoard(str(board_path))
    pads = {fp.GetReference(): probe_face(fp) for fp in board.GetFootprints()
            if re.fullmatch(r'TP\d+',fp.GetReference())}
    socket = cq.Compound.makeCompound([v for k,v in parts.items() if k.startswith('J1_')])
    bodies = {**parts, **pads, 'J1': socket}
    reviews = []
    for warning in findings:
        if warning['type'] != 'courtyards_overlap':
            continue
        refs = [i['description'].removeprefix('Footprint ') for i in warning['items']]
        left, right = sorted(refs)
        item = {'components':[left,right], 'minimum_mm':round(bodies[left].distance(bodies[right]),6)}
        switch = next((ref for ref in refs if re.fullmatch(r'SW\d+',ref)),None)
        if switch:
            other = right if switch==left else left
            physical = bodies[other]
            plastic = []
            blades = []
            for solid in parts[switch].Solids():
                b = solid.BoundingBox()
                if b.zmin < design.PCB_SEAT_Z and max(b.xlen,b.ylen) < 1.:
                    blades.append(solid)
                else:
                    plastic.append(solid)
            if len(blades) != 2:
                raise ValueError(f'{switch} has {len(blades)} electrical blades')
            item['switch_plastic_to_other_mm'] = round(min(v.distance(physical) for v in plastic),6)
            item['switch_electrical_blades_to_other_mm'] = round(min(v.distance(physical) for v in blades),6)
            item['kind'] = 'switch / exposed probe land' if other in pads else 'switch / package'
        else:
            item['kind'] = 'package / package'
        reviews.append(item)
    return {
        'native_drc_sha256': native_hash,
        'procedure':'Minimum Euclidean boundary distance of installed STEP geometry for every reported pair. A test point is an exposed front-copper disk at the actual PCB position with no populated body. Switch electrical blades are measured separately from the plastic housing, center guide and stem.',
        'pairs':len(reviews), 'counts':dict(Counter(i['kind'] for i in reviews)),
        'minimum_mm': min((i['minimum_mm'] for i in reviews),default=None), 'details':reviews}
