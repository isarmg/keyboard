"""Export the assembled board's front and mirrored back copper and silkscreen views."""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]


def render(board, side, work, kicad_cli, inkscape):
    back = side == "bottom"
    face = "B" if back else "F"
    svg = work / f"{side}.svg"
    png = work / f"board-{side}.png"
    subprocess.run([kicad_cli, "pcb", "export", "svg", "--mode-single", "--fit-page-to-board",
                    "--exclude-drawing-sheet", *(["--mirror"] if back else []),
                    "--layers", f"{face}.Cu,{face}.Silkscreen,Edge.Cuts", "-o", svg, board], check=True)
    subprocess.run([inkscape, "--export-width=1800", "--export-background=white",
                    "--export-background-opacity=1", f"--export-filename={png}", svg], check=True)
    return png


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board", type=Path, default=ROOT / "PCB/Atelier65-F446-1k.kicad_pcb")
    parser.add_argument("--output", type=Path, default=ROOT / "progress")
    parser.add_argument("--kicad-cli", default="kicad-cli")
    parser.add_argument("--inkscape", default="inkscape")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output) as scratch:
        images = [render(args.board, side, Path(scratch), args.kicad_cli, args.inkscape)
                  for side in ("top", "bottom")]
        for image in images:
            image.replace(args.output / image.name)


if __name__ == "__main__":
    main()
