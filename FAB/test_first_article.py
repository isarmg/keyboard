"""Regression tests for the input bindings and the validated first-article ZIP."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

if __package__:
    from . import cam_connectivity, first_article as app
else:
    import cam_connectivity
    import first_article as app


def encoded(data):
    return json.dumps(data, sort_keys=True).encode()


def board_inputs(finding="courtyards_overlap"):
    files = {path: path.encode() for path in app.DRC_INPUTS}
    files.update({app.PINS: b"pinout", app.PURCHASING: b"parts and tolerances"})
    raw = {"source": Path(app.BOARD).name, "included_severities": ["error", "warning", "exclusion"],
           "unconnected_items": [], "schematic_parity": [], "violations": [
               {"type": finding, "severity": "warning", "items": [{"description": "Footprint R1"}, {"description": "Footprint SW1"}]}]}
    files["PCB/drc.json"] = encoded(raw)
    sha = app.Snapshot(files).sha
    provenance = {"input_sha256": {Path(p).name: sha[p] for p in app.DRC_INPUTS},
                  "report_sha256": sha["PCB/drc.json"], "schematic_parity_enabled": True}
    files["PCB/drc.json.provenance.json"] = encoded(provenance)
    files["PCB/verification.json"] = encoded({"drc_source": provenance, "drc_severities": {"warning": 1},
        "drc_unconnected": 0, "controller": {"pinout_sha256": sha[app.PINS], "ball_count": 144}})
    reviewed = {"native_drc_sha256": sha["PCB/drc.json"], "pairs": 1,
                "details": [{"components": ["SW1", "R1"], "minimum_mm": .24}]}
    files[app.CAD_REPORT] = encoded({"projected_courtyard_review": reviewed})
    return files


class FirstArticle(unittest.TestCase):
    def test_same_name_and_change_after_validation(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            names = ["PCB/verification.json", "FAB/verification.json"]
            originals = dict(zip(names, (b"native", b"fab")))
            for name, data in originals.items():
                path = root / name
                path.parent.mkdir()
                path.write_bytes(data)

            def change_originals(snapshot):
                for name, data in originals.items():
                    snapshot.match(name, sha256(data).hexdigest())
                    (root / name).write_bytes(b"changed after validation")
                with self.assertRaises(TypeError):
                    snapshot.files[names[0]] = b"other"
                return "a" * 64

            output = root / "article.zip"
            with patch.object(app, "ROOT", root), patch.object(app, "CONTENTS", tuple(names)), \
                    patch.object(app, "digital_inputs", lambda snapshot, **_: change_originals(snapshot)):
                app.bundle(output, review_only=True)
            with ZipFile(output) as delivered:
                sums = delivered.read("SHA256SUMS.txt").decode().splitlines()
                for name, data in originals.items():
                    self.assertEqual(delivered.read(name), data)
                    self.assertIn(f"{sha256(data).hexdigest()}  {name}", sums)

    def test_valid_board_and_input_mutations(self):
        files = board_inputs()
        app.check_board(app.Snapshot(files))
        for path in (*app.DRC_INPUTS, app.PINS):
            with self.subTest(path=path), self.assertRaises(ValueError):
                app.check_board(app.Snapshot({**files, path: files[path] + b"stale"}))
        provenance = json.loads(files["PCB/drc.json.provenance.json"])
        provenance["schematic_parity_enabled"] = False
        with self.assertRaisesRegex(ValueError, "omitted schematic parity"):
            app.check_board(app.Snapshot({**files, "PCB/drc.json.provenance.json": encoded(provenance)}))

    def test_warning_and_reviewed_pair_must_match(self):
        with self.assertRaisesRegex(ValueError, "track_dangling"):
            app.check_board(app.Snapshot(board_inputs("track_dangling")))
        files = board_inputs()
        path = app.CAD_REPORT
        record = json.loads(files[path])
        record["projected_courtyard_review"]["details"][0]["components"] = ["SW2", "R1"]
        files[path] = encoded(record)
        with self.assertRaisesRegex(ValueError, "courtyard pairs"):
            app.check_board(app.Snapshot(files))

    def test_review_ignores_no_base_input_and_manufacturing_fails_closed(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            output = root / "manufacturing.zip"
            with patch.object(app, "ROOT", root), self.assertRaisesRegex(ValueError, "on hold"):
                app.bundle(output)
            self.assertFalse(output.exists())

    def test_current_cad_cannot_reuse_a_stale_board_or_case(self):
        files = {p: p.encode() for p in (app.BOARD, app.UPPER, app.BASE, app.BARE)}
        sha = app.Snapshot(files).sha
        files[app.CAD_REPORT] = encoded({"pcb_sha256": sha[app.BOARD],
            "source_sha256": {Path(name).name: sha[name] for name in (app.UPPER, app.BASE, app.BARE)}})
        for path in (app.BOARD, app.UPPER, app.BASE, app.BARE):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "digest|stale"):
                app.check_mechanical(app.Snapshot({**files, path: b"another revision"}))

    def test_passing_cam_claim_cannot_override_extraction(self):
        zip_data = BytesIO()
        with ZipFile(zip_data, "w") as archive:
            archive.writestr("board.d356", "from actual nested ZIP")
        files = {p: b"test" for p in (app.BOARD, app.FIRMWARE, app.PCBA_ZIP, app.PURCHASING)}
        files[app.FAB_ZIP] = zip_data.getvalue()
        drawing = "Atelier65-USB-soldering.pdf"
        pinout = "Atelier65-USB-pinout.pdf"
        assembly = BytesIO()
        with ZipFile(assembly, "w") as archive:
            archive.writestr(drawing, b"original drawing")
            archive.writestr(pinout, b"pin table")
        files[app.PCBA_ZIP] = assembly.getvalue()
        sha = app.Snapshot(files).sha
        files[app.REVIEW + drawing] = b"original drawing"
        files[app.REVIEW + pinout] = b"pin table"
        archives = {Path(p).name: sha[p] for p in (app.FAB_ZIP, app.PCBA_ZIP)}
        files["FAB/verification.json"] = encoded({"archives": archives, "firmware_sha256": sha[app.FIRMWARE]})
        cam = {"open_nets": {}, "shorted_nets": [], "ipc_sites_mapped": 3, "named_nets": 2}
        files["FAB/release-check.json"] = encoded({"file_comparison_passed": True, "errors": {}, "open_items": [],
            "inputs_sha256": {Path(p).name: digest for p, digest in sha.items()},
            "checks": {"cam_connectivity": cam, "ipc_d356": {"named_nets": 2},
                       "order_instructions": {"usb_soldering_drawing_sha256": sha256(b"original drawing").hexdigest(),
                                              "usb_pinout_drawing_sha256": sha256(b"pin table").hexdigest()}}})

        def altered_result(archive, ipc_data):
            self.assertEqual(ipc_data, "from actual nested ZIP")
            return {**cam, "shorted_nets": [["VDD", "GND"]]}

        with patch.object(cam_connectivity, "connectivity", altered_result), self.assertRaisesRegex(ValueError, "CAM report"):
            app.check_cam(app.Snapshot(files))


if __name__ == "__main__":
    unittest.main()
