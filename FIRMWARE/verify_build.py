"""Verify actual Cortex-M QMK build outputs against the PCB map and USB requirements."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.dont_write_bytecode = True
from generate_keyboard import KEYBOARD, backlight_gpio, make_keyboard, vial_definition


HERE = Path(__file__).resolve().parent
IMAGE = "Atelier65-F446-1k-Backlight"


def elf_symbol(image, expected, *, address_only=False):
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
            if address_only:
                return addr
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
        return 0xFFFFFFFF  # QMK's NO_PIN for the five empty logical positions.
    return (0x40020000 + (ord(gpio[0]) - ord("A")) * 0x400) | int(gpio[1:])


def require(condition, message):
    if not condition:
        raise ValueError(message)


def flash_bytes(elf):
    """Reconstruct the raw STM32 image, including erased-state linker gaps, from ELF load addresses."""
    flash_base, flash_end = 0x08000000, 0x08080000
    header = struct.unpack_from("<I", elf, 28)[0]
    entry_size, count = struct.unpack_from("<HH", elf, 42)
    regions = []
    for i in range(count):
        kind, offset, _, load, size, *_ = struct.unpack_from("<8I", elf, header + i * entry_size)
        if kind == 1 and size:
            require(flash_base <= load < load + size <= flash_end, "ELF load segment outside STM32 flash")
            require(offset + size <= len(elf), "Truncated ELF load segment")
            regions.append((load, elf[offset:offset + size]))
    require(regions and min(load for load, _ in regions) == flash_base, "Missing flash vectors")
    result = bytearray()
    for load, data in sorted(regions):
        gap = load - flash_base - len(result)
        require(gap >= 0, "Overlapping ELF load segments")
        result.extend(b"\xff" * gap)
        result.extend(data)
    return result


def verify_keymaps(image, keyboard):
    # Standard keyboard-page HID usages, with pinned QMK codes for layer switching and the keyboard custom keycode.
    usage = {chr(ord("A") + i): 4 + i for i in range(26)}
    usage.update({label: 0x1E + i for i, label in enumerate("1234567890")})
    usage.update({"Enter": 0x28, "Esc": 0x29, "Bksp": 0x2A, "Tab": 0x2B, "Space": 0x2C,
                  "-": 0x2D, "=": 0x2E, "[": 0x2F, "]": 0x30, "\\": 0x31, ";": 0x33,
                  "'": 0x34, "Grave": 0x35, ",": 0x36, ".": 0x37, "/": 0x38, "Caps": 0x39,
                  "Home": 0x4A, "Del": 0x4C, "PgUp": 0x4B, "PgDn": 0x4E, "End": 0x4D, "Right": 0x4F, "Left": 0x50,
                  "Down": 0x51, "Up": 0x52, "Ctrl": 0xE0, "LShift": 0xE1, "Alt": 0xE2,
                  "Win": 0xE3, "RCtrl": 0xE4, "RShift": 0xE5, "RAlt": 0xE6, "Fn": 0x5221})
    fn_usage = {label: 0x3A + i for i, label in enumerate("1234567890-=")}
    fn_usage.update({"Home": 0x46, "End": 0x49, "L": 0x7E00})
    matrix = keyboard["matrix_pins"]["direct"]
    cols = len(matrix[0])
    n = len(matrix) * cols
    expected = [0] * (2 * n)
    for key in keyboard["layouts"]["LAYOUT_ortho_70_ansi"]["layout"]:
        row, col = key["matrix"]
        index = row * cols + col
        expected[index] = usage[key["label"]]
        expected[n + index] = fn_usage.get(key["label"], 1)  # KC_TRNS
    actual = elf_symbol(image, "keymaps")
    require(actual == struct.pack(f"<{2*n}H", *expected), "Base or Fn keycodes differ from the reference layout")


def current_budget(purchasing, max_ma, matrix):
    with purchasing.open(encoding="utf-8-sig", newline="") as stream:
        parts = {ref.strip(): item for item in csv.DictReader(stream) for ref in item["Designators"].split(",")}
    for i in range(101, 171):
        require(parts[f"LED{i}"]["MPN"] == "LTW-C191DS5" and parts[f"R{i}"]["MPN"] == "RC0402FR-072K7L",
                f"Unexpected backlight components for branch {i - 100}")
    require(parts["R10"]["MPN"] == "RC0402FR-072K2L" and parts["R9"]["MPN"] == "RC0603FR-071KL"
            and parts["R5"]["MPN"] == "RC0402FR-074K7L" and parts["R6"]["MPN"] == "RC0402FR-0710KL",
            "Changed enable pull-down or Caps LED resistor")
    # USB VBUS Max Limit ECN; no minimum forward voltage is assumed at the actual LED current.
    led_ma = 70 * 5500 / (2700 * 0.99)
    # DS10693 Table 56: GPIOs used by SW2 and SW26 have stronger OTG-ID pull-ups.
    pins = [pin for row in matrix for pin in row if pin is not None]
    pullups_ma = sum(3600 / (7000 if pin in ("A10", "B12") else 30000) for pin in pins)
    pulls_ma = 3600 / (2200 * 0.99) + 3600 / (1000 * 0.99)  # BL_EN high, Caps lit
    vbus_divider_ma = 5500 / ((4700 + 10000) * 0.99)
    # Datasheet benchmark envelope (all peripherals clocked, through 85 C), not a board measurement.
    mcu_reference_ma = 65.5
    remaining = max_ma - led_ma - pullups_ma - pulls_ma - vbus_divider_ma - mcu_reference_ma
    require(remaining > 0, "No allocation remains for unmodeled board loads")
    return {"backlight_branches": 70, "series_resistance_ohms": 2700, "resistor_tolerance_percent": 1,
            "vbus_ceiling_v": 5.5, "forward_drop_used_for_bound_v": 0,
            "backlight_upper_bound_ma": round(led_ma, 3), "gpio_pullups_70_held_bound_ma": round(pullups_ma, 3),
            "caps_and_bl_enable_bias_bound_ma": round(pulls_ma, 3), "vbus_sense_upper_bound_ma": round(vbus_divider_ma, 3),
            "core_clock_hz": 90000000, "usb_clock_hz": 48000000, "mcu_run_reference_ma_through_85c": mcu_reference_ma,
            "configured_residual_allocation_ma": round(remaining, 3), "configured_descriptor_ma": max_ma,
            "scope": "Static budget. Regulator, analog/USB PHY, oscillator, leakage and transient loads require whole-board measurement.",
            "purchasing_sha256": hashlib.sha256(purchasing.read_bytes()).hexdigest()}


def verify(elf, binary, map_path, purchasing):
    image = elf.read_bytes()
    firmware = binary.read_bytes()
    code = make_keyboard(map_path)
    saved_definition = json.loads((HERE / KEYBOARD / "keyboard.json").read_text(encoding="utf-8-sig"))
    require(code == saved_definition, "The QMK hardware definition differs from the PCB pin map")
    matrix = code["matrix_pins"]["direct"]
    encoded = b"".join(struct.pack("<I", pal_line(pin)) for row in matrix for pin in row)
    require(elf_symbol(image, "direct_pins") == encoded, "Embedded direct pins differ from the PCB CSV")
    require(flash_bytes(image) == firmware, "BIN differs from ELF flash contents")
    verify_keymaps(image, code)
    from verify_suspend import verify_suspend
    from verify_vial import verify_vial
    def symbol(name):
        return elf_symbol(image, name, address_only=True)
    suspend = verify_suspend(firmware, symbol)
    definition = (HERE / KEYBOARD / "keymaps/default/vial.json").read_bytes()
    require(json.loads(definition) == vial_definition(code), "Vial definition is stale relative to the physical layout")
    vial = verify_vial(firmware, symbol, definition)
    cfg = elf_symbol(image, "ConfigurationDescriptor")
    require(int.from_bytes(cfg[2:4], "little") == len(cfg), "Bad USB configuration descriptor size")
    require(cfg[5] and not (cfg[7] & 0x40) and cfg[8] * 2 == code["usb"]["max_power"] == 250,
            "Expected a bus-powered 250 mA configuration")
    device = elf_symbol(image, "DeviceDescriptor")
    vid, pid = struct.unpack_from("<HH", device, 8)
    require((vid, pid) == (int(code["usb"]["vid"], 16), int(code["usb"]["pid"], 16)),
            "USB identity differs from keyboard.json")
    require(elf_symbol(image, "RawReport") == bytes.fromhex(
        "0660ff0961a1010962150026ff009520750881020963150026ff00952075089102c0"),
        "Raw HID must have usage page FF60, usage 61, and 32-byte input/output")
    require(cfg[7] & 0x20 and int.from_bytes(device[12:14], "little") == 0x0050,
            "70-key image must advertise remote wake and bcdDevice 0.5.0")
    hid_class = 0
    boot_keyboard = False
    endpoints = []
    out_endpoints = []
    for descriptor in descriptors(cfg):
        if descriptor[1] == 4:
            hid_class = descriptor[5]
            boot_keyboard |= descriptor[5:8] == bytes([3, 1, 1])
        if descriptor[1] == 5 and hid_class == 3 and not (descriptor[2] & 0x80) and descriptor[3] & 3 == 3:
            out_endpoints.append((descriptor[2], int.from_bytes(descriptor[4:6], "little"), descriptor[6]))
        if descriptor[1] == 5 and hid_class == 3 and descriptor[2] & 0x80 and descriptor[3] & 3 == 3:
            endpoints.append({"address": f"0x{descriptor[2]:02X}", "interval_ms": descriptor[6],
                              "max_packet_bytes": int.from_bytes(descriptor[4:6], "little")})
    require([(e["address"], e["max_packet_bytes"]) for e in endpoints] == [("0x81", 8), ("0x82", 32), ("0x83", 32)]
            and out_endpoints == [(2, 32, 1)], "Expected boot, Raw HID and shared HID endpoints")
    endpoint_intervals = [entry["interval_ms"] for entry in endpoints]
    require(endpoint_intervals and all(value == 1 for value in endpoint_intervals), "Expected 1 ms HID IN")
    require(boot_keyboard and elf_symbol(image, "KeyboardReport"), "Boot keyboard descriptor missing")
    require(b"\x85\x06" in elf_symbol(image, "SharedReport"), "QMK NKRO report ID 6 missing")
    stack, entry = struct.unpack_from("<II", firmware)
    require(0x20000000 <= stack <= 0x20020000 and entry & 1 and 0x08000001 <= entry < 0x08000000 + len(firmware),
            "Unexpected stack or reset vector")

    return {
        "vial_qmk_commit": "dd43959ae5c08d8a28d38a1acf7b04e86b14a344",
        "raw_hid": {"interface": 1, "usage_page": "0xFF60", "usage": "0x61", "in": "0x82", "out": "0x02",
                    "payload_bytes": 32, "report_id": 0},
        "power_budget": current_budget(purchasing, cfg[8] * 2, matrix),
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
        "flash_matches_elf_byte_for_byte": True,
        "verified_base_and_fn_positions_each": sum(pin is not None for row in matrix for pin in row),
        "usb_identity_hex": f"{vid:04X}:{pid:04X}",
        "usb_device_release_bcd": f"0x{int.from_bytes(device[12:14], 'little'):04X}",
        "usb_bus_powered": True,
        "usb_remote_wakeup_advertised": bool(cfg[7] & 0x20),
        "hid_interrupt_in_endpoints": endpoints,
        "initial_stack_pointer": f"0x{stack:08X}",
        "reset_vector": f"0x{entry:08X}",
        "usb_suspend_replay": suspend,
        "vial_definition_sha256": hashlib.sha256(definition).hexdigest(),
        "vial_protocol_replay": vial,
        "bench_tested": False,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--elf", type=Path, default=HERE / f"{IMAGE}.elf")
    cli.add_argument("--bin", type=Path, default=HERE / f"{IMAGE}.bin")
    cli.add_argument("--pins", type=Path, default=HERE.parent / "PCB" / "key-pin-map.csv")
    cli.add_argument("--report", type=Path, default=HERE / "verification.json")
    cli.add_argument("--purchasing", type=Path, default=HERE.parent / "FAB/sources/purchasing.csv")
    args = cli.parse_args()
    result = verify(args.elf, args.bin, args.pins, args.purchasing)
    text = json.dumps(result, indent=2) + "\n"
    args.report.write_text(text, encoding="utf-8")
    print(text, end="")
