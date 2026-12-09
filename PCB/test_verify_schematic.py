"""Prove native netlist parity rejects a valid but electrically swapped pair of key inputs."""
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

if __package__:
    from . import verify_schematic as verifier
else:
    import verify_schematic as verifier


class SchematicParity(unittest.TestCase):
    def test_swapped_keyboard_signals(self):
        cli = os.environ.get("KICAD_CLI", "kicad-cli")
        with TemporaryDirectory() as tmp:
            staging = Path(tmp)
            for name in verifier.SOURCES:
                dest = staging / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes((verifier.HERE / name).read_bytes())
            verifier.compare_netlist(verifier.read_netlist(cli, staging), staging / verifier.BOARD)
            sheet = staging / "keys-01-34.kicad_sch"
            text, count = re.subn(r'(\(global_label\s+")KEY_(01|02)"',
                                  lambda m: m[1] + ("KEY_02" if m[2] == "01" else "KEY_01") + '"',
                                  sheet.read_text(encoding="utf-8"))
            self.assertEqual(count, 2, "Expected one native label for each switch")
            sheet.write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, r"SW[12]\.1 schematic 'KEY_0[12]', PCB 'KEY_0[12]'"):
                verifier.compare_netlist(verifier.read_netlist(cli, staging), staging / verifier.BOARD)


if __name__ == "__main__":
    unittest.main()
