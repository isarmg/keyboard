"""Verify actual Cortex-M QMK build outputs against the PCB map and USB requirements."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.dont_write_bytecode = True
from generate_keyboard import backlight_gpio, make_keyboard


HERE = Path(__file__).resolve().parent
IMAGE = "Atelier65-F446-1k-Backlight"


def elf_symbol(image, expected):
    if image[:7] != b"\x7fELF\x01\x01\x01" or struct.unpack_from("<H", image, 18)[0] != 40:
        raise ValueError("Expected a little-endian ARM ELF32 image")
    offset = struct.unpack_from("<I", image, 32)[0]
    stride, count = struct.unpack_from("<HH", image, 46)
    sections = [struct.unpack_from("<10I", image, offset + stride * i) for i in range(count)]
    for _, type_, _, _, start, size, link, _, _, symbol_stride in sections:
        if type_ != 2:
            continue
        strings = sections[link][4]
        for i in range(start, start + size, symbol_stride):
            name, addr, length, _, _, index = struct.unpack_from("<IIIBBH", image, i)
            name_end = image.index(0, strings + name)
            if image[strings + name:name_end] != expected.encode("ascii"):
                continue
            _, _, _, base, file_start, *_ = sections[index]
            relative = file_start + addr - base
            return image[relative:relative + length]
    raise ValueError(f"Missing {expected} in QMK ELF")


def descriptors(config):
    i = 0
    while i < len(config):
        n = config[i]
        if n < 2 or i + n > len(config):
            raise ValueError(f"Invalid USB configuration descriptor at index {i}")
        yield config[i:i + n]
        i += n


def pal_line(gpio):
    if gpio is None:
        return 0xFFFFFFFF  # QMK's NO_PIN for the seven empty logical positions.
    return (0x40020000 + (ord(gpio[0]) - ord("A")) * 0x400) | int(gpio[1:])


def verify_led_binding(image, firmware, keyboard):
    keymaps = elf_symbol(image, "keymaps")
    assert keymaps in firmware, "BIN lacks the ELF's keymaps"
    matrix = keyboard["matrix_pins"]["direct"]
    rows, cols = len(matrix), len(matrix[0])
    positions = {key["label"]: key["matrix"] for key in keyboard["layouts"]["LAYOUT_ortho_68_ansi"]["layout"]}

    def keycode(layer, label):
        row, col = positions[label]
        offset = 2 * ((layer * rows + row) * cols + col)
        return struct.unpack_from("<H", keymaps, offset)[0]

    # QMK keycodes for MO(1), KC_L and the first user keycode (SAFE_RANGE).
    assert keycode(0, "Fn") == 0x5221, "Fn no longer activates the Fn layer"
    assert keycode(0, "L") == 0x000F, "Base layer L no longer types L"
    assert keycode(1, "L") == 0x7E40, "Fn+L is missing its backlight toggle binding"


def verify(elf, binary, map_path):
    image = elf.read_bytes()
    firmware = binary.read_bytes()
    code = make_keyboard(map_path)
    matrix = code["matrix_pins"]["direct"]
    encoded = b"".join(struct.pack("<I", pal_line(pin)) for row in matrix for pin in row)
    assert elf_symbol(image, "direct_pins") == encoded, "Embedded direct pin map differs from the PCB CSV"
    assert encoded in firmware, "BIN lacks the ELF's direct pin map"
    verify_led_binding(image, firmware, code)
    cfg = elf_symbol(image, "ConfigurationDescriptor")
    assert int.from_bytes(cfg[2:4], "little") == len(cfg), "Bad configuration descriptor size"
    assert cfg[5] and not (cfg[7] & 0x40) and cfg[8] * 2 == code["usb"]["max_power"] == 250, "Expected a bus-powered 250 mA configuration"
    device = elf_symbol(image, "DeviceDescriptor")
    assert struct.unpack_from("<HH", device, 8) == (int(code["usb"]["vid"], 16), int(code["usb"]["pid"], 16))
    hid_class = 0
    boot_keyboard = False
    endpoint_intervals = []
    for descriptor in descriptors(cfg):
        if descriptor[1] == 4:
            hid_class = descriptor[5]
            boot_keyboard |= descriptor[5:8] == bytes([3, 1, 1])
        if descriptor[1] == 5 and hid_class == 3 and descriptor[2] & 0x80 and (descriptor[3] & 3) == 3:
            endpoint_intervals.append(descriptor[6])
    assert endpoint_intervals and all(value == 1 for value in endpoint_intervals), endpoint_intervals
    assert cfg in firmware, "BIN lacks the ELF's USB configuration descriptor"
    assert boot_keyboard and elf_symbol(image, "KeyboardReport"), "Boot keyboard descriptor missing"
    assert b"\x85\x06" in elf_symbol(image, "SharedReport"), "QMK NKRO report ID 6 missing"
    stack, entry = struct.unpack_from("<II", firmware)
    assert 0x20000000 <= stack <= 0x20020000 and entry & 1 and 0x08000001 <= entry < 0x08080000

    return {
        "pin_map_sha256": hashlib.sha256(map_path.read_bytes()).hexdigest(),
        "binary_sha256": hashlib.sha256(firmware).hexdigest(),
        "elf_sha256": hashlib.sha256(image).hexdigest(),
        "image_address": "0x08000000",
        "binary_size_bytes": len(firmware),
        "verified_direct_gpio_entries": sum(pin is not None for row in matrix for pin in row),
        "verified_hid_interrupt_in_interval_ms": endpoint_intervals,
        "verified_boot_keyboard": boot_keyboard,
        "verified_nkro_report_id": 6,
        "verified_backlight_binding": "Fn+L",
        "backlight_enable_gpio_in_source": backlight_gpio(),
        "verified_usb_max_power_ma": cfg[8] * 2,
        "bench_tested": False,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--elf", type=Path, default=HERE / f"{IMAGE}.elf")
    cli.add_argument("--bin", type=Path, default=HERE / f"{IMAGE}.bin")
    cli.add_argument("--pins", type=Path, default=HERE.parent / "PCB" / "key-pin-map.csv")
    cli.add_argument("--report", type=Path, default=HERE / "verification.json")
    args = cli.parse_args()
    result = verify(args.elf, args.bin, args.pins)
    text = json.dumps(result, indent=2) + "\n"
    args.report.write_text(text, encoding="utf-8")
    print(text, end="")
