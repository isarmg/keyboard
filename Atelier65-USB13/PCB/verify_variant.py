"""Cross-check the 13-key routed board against its own QMK configuration."""
import csv
import json
from pathlib import Path

import pcbnew

ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def main():
    board = pcbnew.LoadBoard(str(ROOT / "PCB/Atelier65-USB13.kicad_pcb"))
    footprints = {part.GetReference(): part for part in board.GetFootprints()}
    qmk = json.loads((ROOT / "FIRMWARE/atelier65_usb13/keyboard.json").read_text())
    with (ROOT / "PCB/key-pin-map.csv").open(newline="") as src:
        rows = list(csv.DictReader(src))
    keys = {key["label"]: key for key in qmk["layouts"]["LAYOUT"]["layout"]}
    switches = {ref for ref in footprints if ref.startswith("SW")}
    leds = {ref for ref in footprints if ref.startswith("LED")}
    require(len(rows) == len(keys) == len(switches) == len(leds) == 13,
            "Expected 13 switch, LED, pin-map and QMK entries")
    require({r["switch"] for r in rows} == switches, "Pin-map / board switch mismatch")
    require({r["base"] for r in rows} == keys.keys(), "Pin-map / QMK key-name mismatch")

    def net(ref, number):
        pad = footprints[ref].FindPadByNumber(number)
        require(pad is not None, f"Missing pad: {ref}/{number}")
        return pad.GetNetname()

    direct = qmk["matrix_pins"]["direct"]
    seen = set()
    for row in rows:
        ref, sig = row["switch"], row["net"]
        key = keys[row["base"]]
        r, c = (int(row[s]) for s in ("matrix_row", "matrix_col"))
        require(key["matrix"] == [r, c] and direct[r][c] == row["gpio"].removeprefix("P"),
                f"{ref}: QMK matrix or GPIO mismatch")
        require(key.get("w", 1) == float(row["width_u"]), f"{ref}: wrong key width")
        require(net(ref, row["signal_pad"]) == sig == net("U1", row["ball"]),
                f"{ref}: MCU ball and switch do not share {sig}")
        require(net(ref, row["ground_pad"]) == "GND", f"{ref}: missing ground")
        led = f"LED{100 + int(ref[2:])}"
        require(net(led, "2") == f"KEY_LED_A_{int(ref[2:]):02}" and net(led, "1") == "GND",
                f"{ref}: LED assignment mismatch")
        require((r, c) not in seen, f"{ref}: duplicate matrix cell")
        seen.add((r, c))
    require({(r, c) for r, row in enumerate(direct) for c, pin in enumerate(row) if pin}
            == seen, "Extra or missing QMK inputs")
    require(keys["Space"]["matrix"] == [2, 1] and keys["Space"]["w"] == 3
            and direct[2][:3] == [None, "B9", None], "Wrong left 3U spacebar")
    for ref, signal in {"TP3": "SWDIO", "TP4": "SWCLK", "TP5": "NRST",
                        "TP6": "BOOT0", "TP8": "3V3", "TP9": "GND"}.items():
        require(net(ref, "1") == signal, f"{ref}: expected {signal}")
    for ref, signal in [("R1", "CC1"), ("R2", "CC2")]:
        require(net(ref, "1") == signal and net(ref, "2") == "GND",
                f"{signal}: incorrect pull-down nets")
    require(net("U1", "B11") == net("U5", "3") == "BL_EN", "Backlight control mismatch")
    print(f"13 GPIOs, 13 LEDs, left 3U, SWD pads, CC nets and BL_EN: OK. "
          f"J1: {footprints['J1'].GetValue()}; BOOT1 net: {net('U1', 'J5') or '(none)'}.")


if __name__ == "__main__":
    main()
