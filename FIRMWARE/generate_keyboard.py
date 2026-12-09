"""Build the QMK hardware definition from this revision's PCB key-pin map."""

import argparse
import csv
import json
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
KEYBOARD = "atelier65_f446_1k_backlight"
RESERVED = {"PA9", "PA11", "PA12", "PA13", "PA14", "PC2", "PH0", "PH1"}


def layouts():
    return json.loads((HERE / "layout-reference.json").read_text(encoding="utf-8-sig"))


def backlight_gpio():
    config = (HERE / KEYBOARD / "config.h").read_text(encoding="utf-8")
    pin = re.search(r"^#define BACKLIGHT_ENABLE_PIN ([A-H](?:[0-9]|1[0-5]))$", config, re.M)
    if not pin:
        raise ValueError("Missing backlight enable pin in QMK config.h")
    gpio = "P" + pin.group(1)
    if gpio in RESERVED:
        raise ValueError(f"Conflict between backlight pin {gpio} and an existing function")
    return gpio


def make_keyboard(pin_map):
    with Path(pin_map).open(encoding="utf-8-sig", newline="") as stream:
        pins = list(csv.DictReader(stream))
    if len(pins) != 70 or {pin["switch"] for pin in pins} != {f"SW{i}" for i in range(1, 71)}:
        raise ValueError("Expected 70 unique switches, SW1–SW70")

    layout = layouts()
    keys = layout["LAYOUT_ortho_70_ansi"]["layout"]
    positions = {tuple(key["matrix"]): key for key in keys}
    direct = [[None] * 15 for _ in range(5)]
    used = RESERVED | {backlight_gpio()}
    for pin in pins:
        row, col = int(pin["matrix_row"]), int(pin["matrix_col"])
        gpio = pin["gpio"].strip().upper()
        if (row, col) not in positions:
            raise ValueError(f"Unexpected matrix position {row},{col} ({pin['switch']})")
        key = positions.pop((row, col))
        if (pin["base"] != key["label"] or
                (float(pin["native_x_mm"]), float(pin["native_y_mm"])) !=
                (12 + 19 * key["x"], 12 + 19 * key["y"])):
            raise ValueError(f"{pin['switch']}: layout label or physical position differs from PCB")
        if not re.fullmatch(r"P[A-GH](?:[0-9]|1[0-5])", gpio) or gpio in used:
            raise ValueError(f"Invalid, duplicated or reserved GPIO {gpio} ({pin['switch']})")
        used.add(gpio)
        direct[row][col] = gpio[1:]
    if positions:
        raise ValueError(f"Unmapped key positions {sorted(positions)}")

    return {
        "keyboard_name": "Atelier 65 F446 70-key",
        "manufacturer": "Private Prototype",
        "maintainer": "atelier65",
        "processor": "STM32F446",
        "bootloader": "stm32-dfu",
        "board": "GENERIC_STM32_F446XE",
        "usb": {"vid": "0xFEED", "pid": "0x676D", "device_version": "0.5.0",
                "max_power": 250, "polling_interval": 1},
        "indicators": {"caps_lock": "C2"},
        "features": {"bootmagic": True, "nkro": True},
        "host": {"default": {"nkro": True}},
        "matrix_pins": {"direct": direct},
        "build": {"debounce_type": "sym_defer_pk"},
        "layouts": layout,
    }


def vial_definition(keyboard):
    positions = keyboard["layouts"]["LAYOUT_ortho_70_ansi"]["layout"]
    rows = [[f"{k['matrix'][0]},{k['matrix'][1]}" for k in sorted(positions, key=lambda k: k["x"])
             if k["y"] == row] for row in range(5)]
    if any(len(row) != 14 for row in rows) or any(k.get("w", 1) != 1 for k in positions):
        raise ValueError("Vial layout must describe five rows of 14 single-unit positions")
    return {"name": keyboard["keyboard_name"], "vendorId": keyboard["usb"]["vid"],
            "productId": keyboard["usb"]["pid"], "lighting": "none",
            "matrix": {"rows": 5, "cols": 15}, "layouts": {"keymap": rows},
            "customKeycodes": [{"name": "BL_TOGGLE", "title": "Toggle all key backlights",
                               "shortName": "BL Toggle"}]}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--pins", type=Path, default=HERE.parent / "PCB" / "key-pin-map.csv")
    cli.add_argument("--out", type=Path, default=HERE / KEYBOARD / "keyboard.json")
    cli.add_argument("--vial", type=Path, default=HERE / KEYBOARD / "keymaps/default/vial.json")
    args = cli.parse_args()
    board = make_keyboard(args.pins)
    for output, data in [(args.out, board), (args.vial, vial_definition(board))]:
        output.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
                          newline="\r\n" if output == args.out else "\n")
