"""Export the bare board, populated board and keyboard assembly from the current design."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import cadquery as cq
import pcbnew

import hardware_design as design
from . import components
from .step import load_shape, model_leaves


ROOT = Path(__file__).resolve().parents[2]
LAYOUT = 'LAYOUT_ortho_70_ansi'
PCB_GREEN = (.04, .34, .20)
PLASTIC = (.14, .16, .17)
SHIELD = (.68, .72, .77)
Z_AXIS = (0, 0, 1)
ORIGIN = (0, 0, 0)


def board_solid(board_path, kicad_cli):
    """Build from the actual routed outline, drills and laminates, including blind bores."""
    with TemporaryDirectory(prefix='atelier65-kicad-') as scratch:
        native = Path(scratch) / 'board.step'
        subprocess.run([str(kicad_cli), 'pcb', 'export', 'step', '--board-only',
                        '--cut-vias-in-body', '--force', '-o', str(native), str(board_path)],
                       check=True)
        body, = load_shape(native).Solids()

    # KiCad's dielectric/inner-copper solid omits the two outside copper surfaces.
    # Extend their real face wires, including the drills, to finished thickness.
    limits = body.BoundingBox()
    finish = (design.BOARD_THICKNESS - limits.zlen) / 2
    if finish < -1e-6:
        raise ValueError(f'Native board is thicker than {design.BOARD_THICKNESS} mm')
    if finish > 1e-6:
        faces = body.Faces()
        skins = []
        for z, dz in ((limits.zmax, finish), (limits.zmin, -finish)):
            options = [f for f in faces if f.geomType() == 'PLANE'
                       and abs(f.BoundingBox().zlen) < 1e-6 and abs(f.Center().z - z) < 1e-6]
            surface = max(options, key=lambda f: f.Area())
            skins.append(cq.Solid.extrudeLinear(surface.outerWire(), surface.innerWires(),
                                                cq.Vector(0, 0, dz)))
        body, = body.fuse(*skins).clean().Solids()
    return body.translate((0, 0, -body.BoundingBox().zmin))


def switch_references():
    """Register the 1u key schedule against the official firmware matrix."""
    with (ROOT / 'PCB/key-pin-map.csv').open(encoding='utf-8-sig', newline='') as stream:
        references = {(int(row['matrix_row']), int(row['matrix_col'])): row['switch']
                      for row in csv.DictReader(stream)}
    layout = json.loads((ROOT / 'FIRMWARE/layout-reference.json').read_text())[LAYOUT]['layout']
    positions = [tuple(key['matrix']) for key in layout]
    if (len(positions) != design.KEY_COUNT or len(set(positions)) != design.KEY_COUNT
            or set(positions) != set(references) or len(set(references.values())) != design.KEY_COUNT):
        raise ValueError('Firmware and PCB must identify all 70 switch positions exactly once')
    if any(key.get('w', 1) != 1 or key.get('h', 1) != 1 for key in layout):
        raise ValueError('Each installed key must occupy one grid position')
    return set(references.values())


def case_position(item):
    point = item.GetPosition()
    return design.pcb_to_case(pcbnew.ToMM(point.x), pcbnew.ToMM(point.y))


def add(assembly, name, shape, rgb):
    assembly.add(shape, name=name, color=cq.Color(*rgb))


def located_usb_parts(footprint, board_path):
    """Register the factory receptacle to the same datum as the native footprint."""
    lib_model, = footprint.Models()
    # Read the model offset once, exactly as it is used by the native board view.
    standoff = design.USB.mount_standoff
    for label, vector, expected in (('offset', lib_model.m_Offset, (0, 0, standoff)),
                                    ('rotation', lib_model.m_Rotation, (0, 0, 0)),
                                    ('scale', lib_model.m_Scale, (1, 1, 1))):
        values = (vector.x, vector.y, vector.z)
        if any(abs(value - target) > 1e-7 for value, target in zip(values,expected)):
            raise ValueError(f'{footprint.GetReference()} needs a model transform for '
                             f'{label} {values}. Its dedicated STEP assumes {label} '
                             f'{expected}.')
    path = Path(str(lib_model.m_Filename).replace('${KIPRJMOD}', str(board_path.parent)))
    if path.name != design.USB.step_filename:
        raise ValueError(f'J1 requires the production {design.USB.mpn} STEP; got {path.name}')
    if not path.is_file():
        raise FileNotFoundError(f'Receptacle model referenced by {board_path}: {path}')
    source = cq.Assembly.importStep(str(path))
    x, y = case_position(footprint)
    front = footprint.GetLayer() == pcbnew.F_Cu
    at_z = design.PCB_SEAT_Z + (design.BOARD_THICKNESS if front else 0)
    for name, shape in model_leaves(source):
        shape = shape.translate((0, 0, lib_model.m_Offset.z))
        if not front:
            shape = shape.rotate(ORIGIN, (1, 0, 0), 180)
        shape = shape.rotate(ORIGIN, Z_AXIS, footprint.GetOrientationDegrees())
        yield name, shape.translate((x, y, at_z))


def add_usb(assembly, footprint, board_path):
    colors = {'J1_shell': SHIELD, 'J1_outer_shell': (.49, .56, .63),
              'J1_fork_left': SHIELD, 'J1_fork_right': SHIELD, 'J1_housing': PLASTIC,
              'J1_front_left': SHIELD, 'J1_front_right': SHIELD,
              'J1_contacts': (.89, .71, .28), 'J1_midplate': SHIELD,
              'J1_emi': (.52, .61, .66), 'J1_locator_left': SHIELD, 'J1_locator_right': SHIELD}
    for name, shape in located_usb_parts(footprint, board_path):
        add(assembly, name, shape, colors[name])


def export_keyboard(board, upper, base, pcba, output):
    """Add switches, keycaps and fasteners to a placed PCB assembly in the case frame."""
    assembly = cq.Assembly(name='Atelier65')
    add(assembly, 'Upper', load_shape(upper), (.56, .58, .60))
    add(assembly, 'Base', load_shape(base), (.41, .43, .45))
    assembly.add(pcba, name='Populated PCB')
    switches = switch_references()
    for fp in sorted(board.GetFootprints(), key=lambda f: f.GetReference()):
        ref = fp.GetReference()
        if ref not in switches or fp.IsDNP():
            continue
        x, y = case_position(fp)
        position = cq.Location((x, y, design.STOCK_TOP))
        legs = []
        for pad in fp.Pads():
            if pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                px, py = case_position(pad)
                legs.append((pad.GetNumber(), px-x, py-y))
        switch = components.switch(fp.GetOrientationDegrees(), legs)
        assembly.add(switch, name=ref, loc=position, color=cq.Color(.30, .34, .38))

        assembly.add(components.keycap(1), name='Keycap '+ref, loc=position,
                     color=cq.Color(.82, .83, .81))
    for i, (x, y) in enumerate(design.screw_sites(), 1):
        assembly.add(components.screw(), name=f'Case screw H{i}',
                     loc=cq.Location((x, y, 0)), color=cq.Color(.64, .66, .69))
    assembly.export(str(output))
    return output


def build_assembly(board_path, upper, base, output_dir, kicad_cli='kicad-cli'):
    """Export three STEP products. Upper and base may be solids or their STEP paths."""
    board_path = Path(board_path).resolve()
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    board = pcbnew.LoadBoard(str(board_path))
    bare = board_solid(board_path, kicad_cli)
    bare_out = output / 'Atelier65-Bare-PCB.step'
    cq.exporters.export(bare, str(bare_out))

    pcba = cq.Assembly(name='Atelier65 Populated PCB')
    add(pcba, 'PCB', bare.translate((0, design.CASE_Y_DATUM, design.PCB_SEAT_Z)), PCB_GREEN)
    from .insulation import build_films
    film_colors = {'Top insulation film': (.82, .56, .16), 'Bottom insulation film': (.19, .57, .69)}
    for name, film in build_films(board_path).items():
        add(pcba, name, film, film_colors[name])
    switch_refs = switch_references()
    for fp in sorted(board.GetFootprints(), key=lambda f: f.GetReference()):
        ref = fp.GetReference()
        name = str(fp.GetFPID().GetLibItemName())
        if fp.IsDNP() or ref in switch_refs or name.startswith(('MountingHole_', 'TestPoint_')):
            continue
        if ref == 'J1':
            add_usb(pcba, fp, board_path)
            continue
        body = components.surface_mount(ref, name)
        front = fp.GetLayer() == pcbnew.F_Cu
        if not front:
            body = body.rotate(ORIGIN, (1, 0, 0), 180)
        z = design.PCB_SEAT_Z + (design.BOARD_THICKNESS if front else 0)
        x, y = case_position(fp)
        body = body.rotate(ORIGIN, Z_AXIS, fp.GetOrientationDegrees()).translate((x, y, z))
        add(pcba, ref, body, (.86, .86, .74) if ref.startswith('LED') else PLASTIC)

    pcba_out = output / 'Atelier65-Populated-PCB.step'
    pcba.export(str(pcba_out))
    assembly_out = export_keyboard(board, upper, base, pcba, output / 'Atelier65-Assembly.step')
    return bare_out, pcba_out, assembly_out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('board', type=Path)
    parser.add_argument('upper', type=Path)
    parser.add_argument('base', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--kicad-cli', default='kicad-cli')
    parser.add_argument('--populated', type=Path,
                        help='Use this already exported PCB assembly in case coordinates and export only the keyboard.')
    args = parser.parse_args()
    if args.populated:
        args.output.mkdir(parents=True, exist_ok=True)
        export_keyboard(pcbnew.LoadBoard(str(args.board)), args.upper, args.base,
                        cq.Assembly.importStep(str(args.populated)), args.output / 'Atelier65-Assembly.step')
    else:
        build_assembly(args.board, args.upper, args.base, args.output, args.kicad_cli)
