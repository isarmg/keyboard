"""Check board/schematic parity and the independent USB receptacle pin contract."""
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

if __package__:
    from . import verify_schematic as verifier
else:
    import verify_schematic as verifier


def copy_project(staging):
    for name in verifier.SOURCES:
        dest = staging / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes((verifier.HERE / name).read_bytes())


class SchematicParity(unittest.TestCase):
    def test_swapped_keyboard_signals(self):
        cli = os.environ.get("KICAD_CLI", "kicad-cli")
        with TemporaryDirectory() as tmp:
            staging = Path(tmp)
            copy_project(staging)
            verifier.compare_netlist(verifier.read_netlist(cli, staging), staging / verifier.BOARD)
            sheet = staging / "keys-01-34.kicad_sch"
            text, count = re.subn(r'(\(global_label\s+")KEY_(01|02)"',
                                  lambda m: m[1] + ("KEY_02" if m[2] == "01" else "KEY_01") + '"',
                                  sheet.read_text(encoding="utf-8"))
            self.assertEqual(count, 2, "Expected one native label for each switch")
            sheet.write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, r"SW[12]\.1 schematic 'KEY_0[12]', PCB 'KEY_0[12]'"):
                verifier.compare_netlist(verifier.read_netlist(cli, staging), staging / verifier.BOARD)

    def test_one_usb_orientation_reversed_in_both_designs(self):
        import pcbnew

        cli = os.environ.get("KICAD_CLI", "kicad-cli")
        with TemporaryDirectory() as tmp:
            staging = Path(tmp)
            copy_project(staging)
            xml = verifier.read_netlist(cli, staging)
            board_path = staging / verifier.BOARD
            board = pcbnew.LoadBoard(str(board_path))
            receptacle = next(fp for fp in board.GetFootprints() if fp.GetReference() == "J1")
            # Reverse the A-side differential pair in both records. The two designs
            # continue to agree, but this receptacle would only work in one orientation.
            reversed_nets = {"A6": "PORT_DN", "A7": "PORT_DP"}
            for pad in receptacle.Pads():
                if pad.GetNumber() in reversed_nets:
                    pad.SetNet(board.FindNet(reversed_nets[pad.GetNumber()]))
            pcbnew.SaveBoard(str(board_path), board)
            for node in xml.findall("nets/net/node[@ref='J1']"):
                if node.get("pin") in reversed_nets:
                    node.set("pin", "A7" if node.get("pin") == "A6" else "A6")
            with self.assertRaisesRegex(ValueError, "J1 contact functions disagree with the USB pin contract"):
                verifier.compare_netlist(xml, board_path)

    def test_mirrored_copper_lands_with_unchanged_net_names(self):
        import pcbnew

        cli = os.environ.get("KICAD_CLI", "kicad-cli")
        with TemporaryDirectory() as tmp:
            staging = Path(tmp)
            copy_project(staging)
            xml = verifier.read_netlist(cli, staging)
            board_path = staging / verifier.BOARD
            board = pcbnew.LoadBoard(str(board_path))
            connector = next(fp for fp in board.GetFootprints() if fp.GetReference() == "J1")
            axis = connector.GetPosition().x
            for pad in connector.Pads():
                if pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
                    position = pad.GetPosition()
                    pad.SetPosition(pcbnew.VECTOR2I(2 * axis - position.x, position.y))
            pcbnew.SaveBoard(str(board_path), board)
            with self.assertRaisesRegex(ValueError, "front-copper tail order"):
                verifier.compare_netlist(xml, board_path)

    def test_wrong_customer_tail_table_with_matching_copper_and_netlist(self):
        cli = os.environ.get("KICAD_CLI", "kicad-cli")
        with TemporaryDirectory() as tmp:
            staging = Path(tmp)
            copy_project(staging)
            table = staging / verifier.CUSTOMER_PINOUT
            data = table.read_text()
            self.assertEqual(data.count("3,A5,CC1,A5,CC1"), 1)
            table.write_text(data.replace("3,A5,CC1,A5,CC1", "3,B8,SBU2,B8,NC"))
            with self.assertRaisesRegex(ValueError, "Customer USB land table"):
                verifier.compare_netlist(verifier.read_netlist(cli, staging), staging / verifier.BOARD)

    def test_plated_guide_wrongly_grounded(self):
        import pcbnew

        cli = os.environ.get("KICAD_CLI", "kicad-cli")
        with TemporaryDirectory() as tmp:
            staging = Path(tmp)
            copy_project(staging)
            xml = verifier.read_netlist(cli, staging)
            board_path = staging / verifier.BOARD
            board = pcbnew.LoadBoard(str(board_path))
            receptacle = board.FindFootprintByReference("J1")
            guide = next(pad for pad in receptacle.Pads() if not pad.GetNumber())
            guide.SetNet(board.FindNet("GND"))
            pcbnew.SaveBoard(str(board_path), board)
            with self.assertRaisesRegex(ValueError, "two isolated unnumbered plated guide holes"):
                verifier.compare_netlist(xml, board_path)

    def test_swapped_usb_shell_anchors_with_correct_nets(self):
        import pcbnew

        cli = os.environ.get("KICAD_CLI", "kicad-cli")
        with TemporaryDirectory() as tmp:
            staging = Path(tmp)
            copy_project(staging)
            xml = verifier.read_netlist(cli, staging)
            board_path = staging / verifier.BOARD
            board = pcbnew.LoadBoard(str(board_path))
            connector = next(fp for fp in board.GetFootprints() if fp.GetReference() == "J1")
            anchors = {pad.GetNumber(): pad for pad in connector.Pads() if pad.GetNumber().startswith("SH")}
            front = anchors["SH3"].GetPosition()
            anchors["SH3"].SetPosition(anchors["SH1"].GetPosition())
            anchors["SH1"].SetPosition(front)
            pcbnew.SaveBoard(str(board_path), board)
            with self.assertRaisesRegex(ValueError, "front and rear shell anchors are reversed"):
                verifier.compare_netlist(xml, board_path)


if __name__ == "__main__":
    unittest.main()
