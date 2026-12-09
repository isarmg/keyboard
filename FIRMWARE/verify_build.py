"""Verify actual Cortex-M QMK build outputs against the PCB map and USB requirements."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.dont_write_bytecode = True
from generate_keyboard import KEYBOARD, backlight_gpio, make_keyboard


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
        return 0xFFFFFFFF  # QMK's NO_PIN for the seven empty logical positions.
    return (0x40020000 + (ord(gpio[0]) - ord("A")) * 0x400) | int(gpio[1:])


def require(condition, message):
    if not condition:
        raise ValueError(message)


def flash_bytes(elf):
    """Reconstruct the raw STM32 image, including zero-filled linker gaps, from ELF load addresses."""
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
        result.extend(bytes(gap))
        result.extend(data)
    return result


def verify_keymaps(image, keyboard):
    # Standard keyboard-page HID usages, with pinned QMK codes for layer switching and SAFE_RANGE.
    usage = {chr(ord("A") + i): 4 + i for i in range(26)}
    usage.update({label: 0x1E + i for i, label in enumerate("1234567890")})
    usage.update({"Enter": 0x28, "Esc": 0x29, "Bksp": 0x2A, "Tab": 0x2B, "Space": 0x2C,
                  "-": 0x2D, "=": 0x2E, "[": 0x2F, "]": 0x30, "\\": 0x31, ";": 0x33,
                  "'": 0x34, "Grave": 0x35, ",": 0x36, ".": 0x37, "/": 0x38, "Caps": 0x39,
                  "Home": 0x4A, "Del": 0x4C, "End": 0x4D, "Right": 0x4F, "Left": 0x50,
                  "Down": 0x51, "Up": 0x52, "Ctrl": 0xE0, "LShift": 0xE1, "Alt": 0xE2,
                  "Win": 0xE3, "RCtrl": 0xE4, "RShift": 0xE5, "RAlt": 0xE6, "Fn": 0x5221})
    fn_usage = {label: 0x3A + i for i, label in enumerate("1234567890-=")}
    fn_usage.update({"Home": 0x46, "End": 0x49, "L": 0x7E40})
    matrix = keyboard["matrix_pins"]["direct"]
    cols = len(matrix[0])
    n = len(matrix) * cols
    expected = [0] * (2 * n)
    for key in keyboard["layouts"]["LAYOUT_ortho_68_ansi"]["layout"]:
        row, col = key["matrix"]
        index = row * cols + col
        expected[index] = usage[key["label"]]
        expected[n + index] = fn_usage.get(key["label"], 1)  # KC_TRNS
    actual = elf_symbol(image, "keymaps")
    require(actual == struct.pack(f"<{2*n}H", *expected), "Base or Fn keycodes differ from the reference layout")


def verify(elf, binary, map_path):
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
    suspend = verify_suspend(firmware, lambda name: elf_symbol(image, name, address_only=True))
    cfg = elf_symbol(image, "ConfigurationDescriptor")
    require(int.from_bytes(cfg[2:4], "little") == len(cfg), "Bad USB configuration descriptor size")
    require(cfg[5] and not (cfg[7] & 0x40) and cfg[8] * 2 == code["usb"]["max_power"] == 250,
            "Expected a bus-powered 250 mA configuration")
    device = elf_symbol(image, "DeviceDescriptor")
    vid, pid = struct.unpack_from("<HH", device, 8)
    require((vid, pid) == (int(code["usb"]["vid"], 16), int(code["usb"]["pid"], 16)),
            "USB identity differs from keyboard.json")
    hid_class = 0
    boot_keyboard = False
    endpoints = []
    for descriptor in descriptors(cfg):
        if descriptor[1] == 4:
            hid_class = descriptor[5]
            boot_keyboard |= descriptor[5:8] == bytes([3, 1, 1])
        if descriptor[1] == 5 and hid_class == 3 and descriptor[2] & 0x80 and descriptor[3] & 3 == 3:
            endpoints.append({"address": f"0x{descriptor[2]:02X}", "interval_ms": descriptor[6],
                              "max_packet_bytes": int.from_bytes(descriptor[4:6], "little")})
    endpoint_intervals = [entry["interval_ms"] for entry in endpoints]
    require(endpoint_intervals and all(value == 1 for value in endpoint_intervals), "Expected 1 ms HID IN")
    require(boot_keyboard and elf_symbol(image, "KeyboardReport"), "Boot keyboard descriptor missing")
    require(b"\x85\x06" in elf_symbol(image, "SharedReport"), "QMK NKRO report ID 6 missing")
    stack, entry = struct.unpack_from("<II", firmware)
    require(0x20000000 <= stack <= 0x20020000 and entry & 1 and 0x08000001 <= entry < 0x08000000 + len(firmware),
            "Unexpected stack or reset vector")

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
