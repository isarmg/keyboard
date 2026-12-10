"""Publish current 70-key digital review evidence, not a CNC approval."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import cadquery as cq

from .inspection import courtyards
from .inspection.geometry import require
from .verify_assembly import step_parts, summarize_step
from .verify_case import HERE, PCB, inspect

MODELS = ('Atelier65-Assembly.step', 'Atelier65-Populated-PCB.step')
ZIP = 'Atelier65-current-assembly.zip'
REPORT = 'current-review.json'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def review(model_dir, shell_dir, board, output):
    output.mkdir(parents=True, exist_ok=True)
    bare = model_dir / 'Atelier65-Bare-PCB.step'
    result = inspect(shell_dir, bare, board)
    # Both STEP products are independently reopened; a display with missing
    # switch, cap, case or PCB leaves must not be published.
    full, populated = (step_parts(model_dir / name) for name in MODELS)
    keys = {f'SW{i}' for i in range(1, 71)}
    require(set(full) == {*populated, 'Upper', 'Base', *keys, *(f'Keycap {k}' for k in keys)},
            'Assembly differs from populated PCB and the 70-key layout')
    for ref in ('PCB', 'Upper', 'Base'):
        require(full[ref].isValid() and len(full[ref].Solids()) == 1, f'{ref} is not a valid single display body')
    result['projected_courtyard_review'] = courtyards.check(full, board, board.with_name('drc.json'))
    result['assembly'] = {
        name: summarize_step(model_dir / name, cq.Compound.makeCompound(list(parts.values())))
        for name, parts in zip(MODELS, (full, populated), strict=True)
    }
    result['assembly_leaf_count'] = len(full)
    result['m2_hardware_modeled'] = False
    with ZipFile(output / ZIP, 'w', compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for name in MODELS:
            item = ZipInfo(name)
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            archive.writestr(item, (model_dir / name).read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(output / ZIP) as archive:
        require(archive.testzip() is None and all(
            sha256(archive.read(n)).hexdigest() == digest(model_dir / n) for n in MODELS),
            'STEP archive failed readback')
    result['model_zip_sha256'] = digest(output / ZIP)
    (output / REPORT).write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--model-dir', type=Path, required=True)
    parser.add_argument('--stp', type=Path, default=HERE / 'STP')
    parser.add_argument('--board', type=Path, default=PCB)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = review(args.model_dir, args.stp, args.board, args.output)
    print(f"{result['assembly_leaf_count']} CAD leaves; {len(result['fasteners'])} current mounting holes")


if __name__ == '__main__':
    main()
