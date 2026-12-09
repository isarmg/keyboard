"""Resolve the native board and the STEP products of one mechanical build."""
import argparse
from dataclasses import dataclass
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from hardware_design import ROOT


@dataclass(frozen=True)
class AssemblyFiles:
    mechanical: Path = ROOT / 'MECHANICAL'
    board: Path = ROOT / 'PCB/Atelier65-F446-1k.kicad_pcb'

    @property
    def review(self):
        return self.mechanical / 'review'

    @property
    def housing(self):
        return self.mechanical / 'STP'


def inspect_cli(measure, filename):
    parser = argparse.ArgumentParser(description=measure.__doc__)
    parser.add_argument('--mechanical', type=Path, default=AssemblyFiles.mechanical,
                        help='Build directory containing STP/ and review/.')
    parser.add_argument('--board', type=Path, default=AssemblyFiles.board)
    args = parser.parse_args()
    files = AssemblyFiles(args.mechanical.resolve(), args.board.resolve())
    result = measure(files)
    with NamedTemporaryFile(mode='w', encoding='utf-8', dir=files.review, delete=False) as stream:
        json.dump(result, stream, indent=2)
        stream.write('\n')
    Path(stream.name).replace(files.review / filename)
    return 0 if result['status'] == 'pass' else 1
