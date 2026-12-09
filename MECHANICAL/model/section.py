"""Cut an actual assembly STEP at a key column and render the resulting CAD faces."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

import cadquery as cq
import numpy as np

import hardware_design as design
from .step import model_leaves


def material(name, solid):
    if name in ('Upper', 'Base', 'PCB'):
        return name.lower()
    if name == 'Top insulation film':
        return 'upper_film'
    if name == 'Bottom insulation film':
        return 'lower_film'
    if name.startswith('Keycap '):
        return 'cap'
    if re.fullmatch(r'SW\d+', name):
        bounds = solid.BoundingBox()
        if bounds.zmax <= design.STOCK_TOP - 2.20 + 1e-5:
            return 'guide' if bounds.xlen > 4 else 'copper'
        return 'stem' if bounds.zmin > design.STOCK_TOP + 1.2 else 'switch'
    if name == 'J1_contacts':
        return 'copper'
    if name in ('J1_shell', 'J1_outer_shell', 'J1_midplate', 'J1_emi', 'J1_locator_left', 'J1_locator_right',
                'J1_fork_left', 'J1_fork_right', 'J1_front_left', 'J1_front_right',
                'Y1') or name.startswith('Case screw'):
        return 'steel'
    if name.startswith('LED'):
        return 'led'
    if name.startswith(('C', 'R', 'FB')):
        return 'passive'
    return 'black'


def cut_mesh(source, section_x, scratch):
    assembly = cq.Assembly.importStep(str(source))
    bounds = assembly.toCompound().BoundingBox()
    if not bounds.xmin < section_x < bounds.xmax:
        raise ValueError(f'Section X={section_x} is outside the assembly.')
    clip = cq.Solid.makeBox(section_x - bounds.xmin + 1, bounds.ylen + 2, bounds.zlen + 2,
                            (bounds.xmin - 1, bounds.ymin - 1, bounds.zmin - 1))
    meshes = defaultdict(lambda: ([], [], [], []))
    clipped = set()
    stems = set()
    for name, part in model_leaves(assembly):
        for solid in part.Solids():
            size = solid.BoundingBox()
            if size.xmin >= section_x - 1e-7:
                continue
            crossed = size.xmax > section_x + 1e-7
            category = material(name, solid)
            section = solid.intersect(clip, tol=1e-7) if crossed else solid
            if crossed and section.Solids():
                clipped.add(name)
                if category == 'stem':
                    stems.add(name)
            points, triangles, cuts, smooth = meshes[category]
            for face in section.Faces():
                b = face.BoundingBox()
                on_plane = crossed and b.xlen < 1e-5 and abs(b.xmax - section_x) < 2e-5
                verts, tris = face.tessellate(.025, .16)
                if not tris or face.Area() < 1e-8:
                    continue
                start = len(points)
                points.extend(tuple(coord * .001 for coord in p.toTuple()) for p in verts)
                triangles.extend(tuple(start + i for i in tri) for tri in tris)
                cuts.extend([on_plane] * len(tris))
                smooth.extend([face.geomType() != 'PLANE'] * len(tris))
    arrays = {}
    for category, (points, triangles, cuts, smooth) in meshes.items():
        arrays.update({category + '_vertices': np.asarray(points, dtype=np.float32),
                       category + '_triangles': np.asarray(triangles, dtype=np.int32),
                       category + '_cut': np.asarray(cuts, dtype=bool),
                       category + '_smooth': np.asarray(smooth, dtype=bool)})
    np.savez_compressed(scratch / 'clipped-assembly.npz', **arrays)
    return {'cut_x_mm': section_x, 'switches_on_section': sorted(stems, key=lambda ref: int(ref[2:])),
            'clipped_components': sorted(clipped)}


def ink_texture(scratch, inkscape):
    art = ET.parse(design.FRONT_LAYOUT).getroot()
    left, top, width, height = map(float, art.attrib['viewBox'].split())
    marks = next(node for node in art if node.get('id') == 'print-marks')
    indicator = next(node for node in art if node.get('id') == 'caps-indicator')
    x = design.INDICATOR.x - (float(indicator.attrib['cx']) - left)
    y = design.INDICATOR.y - (top + height - float(indicator.attrib['cy']))
    legends = ET.Element(art.tag, art.attrib)
    legends.append(marks)
    svg = scratch / 'legends.svg'
    ET.register_namespace('', 'http://www.w3.org/2000/svg')
    ET.ElementTree(legends).write(svg, encoding='utf-8', xml_declaration=True)
    subprocess.run([str(inkscape), '--export-width=3400', '--export-background-opacity=0',
                    '--export-filename=' + str(scratch / 'key-legends.png'), str(svg)], check=True)
    return {'uv_origin_m': (x / 1000, y / 1000), 'uv_size_m': (width / 1000, height / 1000)}


def render_section(assembly_path, output_path, *, section_x=145.0, blender='blender',
                   inkscape='inkscape', threads=4):
    """Produce a 2400 × 892 PNG and return its source STEP and cut-plane metadata."""
    source = Path(assembly_path).resolve()
    output = Path(output_path).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='atelier65-section-') as tmp:
        scratch = Path(tmp)
        report = cut_mesh(source, section_x, scratch)
        inputs = {'output': str(output), 'threads': threads, **ink_texture(scratch, inkscape)}
        (scratch / 'scene.json').write_text(json.dumps(inputs))
        script = Path(__file__).with_name('section_scene.py')
        subprocess.run([str(blender), '--background', '--factory-startup', '--threads', str(threads),
                        '--python-exit-code', '1', '--python', str(script), '--', str(scratch)], check=True)
    report.update(filename=output.name, source_assembly_sha256=sha256(source.read_bytes()).hexdigest(),
                  image_sha256=sha256(output.read_bytes()).hexdigest())
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('assembly', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--section-x', type=float, default=145.0)
    parser.add_argument('--blender', default='blender', help='Blender 4.x executable')
    parser.add_argument('--inkscape', default='inkscape')
    parser.add_argument('--threads', type=int, default=4)
    args = parser.parse_args()
    print(json.dumps(render_section(args.assembly, args.output, section_x=args.section_x,
                                    blender=args.blender, inkscape=args.inkscape, threads=args.threads),
                     indent=2))
