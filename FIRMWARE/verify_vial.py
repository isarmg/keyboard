"""Replay the shipped Cortex-M Vial protocol and persistent flash keymaps."""
import hashlib
import json
import lzma
import struct

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP


FLASH = 0x08000000
SECTOR = FLASH + 0x4000
SECTOR_SIZE = 0x4000
RAM = 0x20000000
PACKET = RAM + 0x1F000


def check(condition, message):
    if not condition:
        raise ValueError(message)


class Replay:
    """Run the shipping code, substituting the HID host, timer and flash controller."""
    def __init__(self, firmware, symbol, saved=None):
        self.cpu = cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.symbol = symbol
        cpu.mem_map(FLASH, 0x80000)
        cpu.mem_map(RAM, 0x20000)
        cpu.mem_map(0x40020000, 0x1000)  # GPIO A-D, including Caps Lock LED on PC2
        cpu.mem_write(FLASH, bytes(firmware))
        start, end = symbol("__data_base__"), symbol("__data_end__")
        cpu.mem_write(start, bytes(cpu.mem_read(symbol("__textdata_base__"), end - start)))
        if saved is not None:
            cpu.mem_write(SECTOR, saved)
        self.clock = 1
        self.pressed = set()
        self.reports = []
        self.packet = None
        self.unlocked_flash = False
        self.writes = 0
        self.erases = 0
        def intercept(name, handler):
            def invoke(_cpu, _address, _size, _data):
                result = handler(cpu.reg_read(UC_ARM_REG_R0), cpu.reg_read(UC_ARM_REG_R1))
                if result is not None:
                    cpu.reg_write(UC_ARM_REG_R0, result)
                cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))
            pc = symbol(name) & ~1
            cpu.hook_add(UC_HOOK_CODE, invoke, begin=pc, end=pc)
        intercept("FLASH_Unlock", lambda a, b: setattr(self, "unlocked_flash", True))
        intercept("FLASH_Lock", lambda a, b: setattr(self, "unlocked_flash", False))
        intercept("FLASH_ErasePage", self.erase)
        intercept("FLASH_ProgramHalfWord", self.program)
        intercept("timer_read", lambda a, b: self.clock & 0xFFFF)
        intercept("timer_read32", lambda a, b: self.clock)
        # ChibiOS sleep is a hardware-timer/scheduler boundary (100 kHz system ticks).
        intercept("chThdSleep", lambda ticks, _: setattr(self, "clock", self.clock + (ticks + 99) // 100))
        intercept("matrix_is_on", lambda row, col: int((row, col) in self.pressed))
        intercept("raw_hid_send", lambda address, size: setattr(self, "packet", bytes(cpu.mem_read(address, size))))
        intercept("host_keyboard_send", lambda address, b: self.reports.append(bytes(cpu.mem_read(address, 8))))
        self.call("eeprom_driver_init")
        self.call("vial_init")
        self.call("via_init")

    def erase(self, address, unused):
        check(self.unlocked_flash and address == SECTOR, "Unexpected flash erase")
        self.cpu.mem_write(SECTOR, b"\xff" * SECTOR_SIZE)
        self.erases += 1
        return 5  # pinned ChibiOS FLASH_COMPLETE

    def program(self, address, data):
        check(self.unlocked_flash and SECTOR <= address < SECTOR + SECTOR_SIZE and address % 2 == 0,
              f"Out-of-sector or locked halfword write at {address:#x}")
        old = int.from_bytes(self.cpu.mem_read(address, 2), "little")
        word = data & 0xFFFF
        check(old & word == word, "Flash attempted to change zero to one without erasing")
        self.cpu.mem_write(address, word.to_bytes(2, "little"))
        self.writes += 1
        return 5

    def call(self, name, r0=0, r1=0):
        cpu = self.cpu
        guard = FLASH + 0x7FFFC
        cpu.reg_write(UC_ARM_REG_SP, RAM + 0x1FF00)
        cpu.reg_write(UC_ARM_REG_LR, guard | 1)
        cpu.reg_write(UC_ARM_REG_R0, r0)
        cpu.reg_write(UC_ARM_REG_R1, r1)
        cpu.emu_start(self.symbol(name) | 1, guard, count=4_000_000)
        check(cpu.reg_read(UC_ARM_REG_PC) == guard, f"ARM replay did not return from {name}")
        return cpu.reg_read(UC_ARM_REG_R0)

    def command(self, *data):
        self.packet = None
        self.cpu.mem_write(PACKET, bytes(data).ljust(32, b"\0"))
        self.call("raw_hid_receive", PACKET, 32)
        check(self.packet is not None and len(self.packet) == 32, "Missing 32-byte Raw HID response")
        return self.packet

    def key(self, layer, row, col):
        return int.from_bytes(self.command(4, layer, row, col)[4:6], "big")

    def event(self, row, col, pressed):
        # keyevent_t (col, row, time, type=KEY_EVENT, pressed); ARM passes two registers.
        self.clock += 1
        self.call("action_exec", (self.clock << 16) | (row << 8) | col, 1 | (pressed << 8))


    def advance(self, milliseconds):
        self.clock += milliseconds
        # QMK MAKE_TICK_EVENT. This expires an LT tapping term even without another key.
        self.call("action_exec", (self.clock & 0xFFFF) << 16, 0)


def hid_report(usages=()):
    return bytes((0, 0, *usages)).ljust(8, b"\0")


def expect_tap(board, key, usage):
    board.reports.clear()
    board.event(*key, True)
    check(board.reports == [hid_report((usage,))], f"{key}: unexpected key-down HID reports {board.reports}")
    board.event(*key, False)
    check(board.reports == [hid_report((usage,)), hid_report()], f"{key}: unexpected key-up HID reports")
    return [r.hex(" ") for r in board.reports]


def expect_overlap(board, first, second):
    board.reports.clear()
    for key, down in ((first, True), (second, True), (first, False), (second, False)):
        board.event(*key, down)
    contents = [(r[0], tuple(u for u in r[2:] if u)) for r in board.reports]
    check(contents == [(0,(0x3A,)), (0,(0x3A,0x3B)), (0,(0x3B,)), (0,())],
          f"Held F1/F2 overlap did not preserve the remaining key: {contents}")
    return [r.hex(" ") for r in board.reports]


def verify_vial(firmware, symbol, definition):
    check(firmware[0x4000:0x8000] == b"\xff" * SECTOR_SIZE, "Factory BIN preprograms the EEPROM sector")
    board = Replay(firmware, symbol)
    uid = bytes.fromhex("6a7c4b8c98fda1fd")
    identity = board.command(0xFE, 0)
    check(identity[:12] == struct.pack("<I", 6) + uid, "Unexpected Vial protocol/UID")
    size = int.from_bytes(board.command(0xFE, 1)[:4], "little")
    check(0 < size < 8192, "Invalid embedded Vial definition size")
    chunks = [board.command(0xFE, 2, *page.to_bytes(4, "little")) for page in range((size + 31) // 32)]
    check(json.loads(lzma.decompress(b"".join(chunks)[:size])) == json.loads(definition),
          "Raw HID keyboard definition differs from the supplied Vial file")
    check(board.command(0x11)[1] == 4, "Wrong dynamic layer count")
    check(board.command(0xFE, 0x0D, 0)[1] == 0, "Unexpected dynamic Combo slots")
    status = board.command(0xFE, 5)
    check(status[:6] == bytes([0, 0, 0, 0, 4, 14]), "Expected secure Esc+Right physical unlock")
    board.command(0xFE, 6)
    board.clock += 150
    check(board.command(0xFE, 7)[0] == 0, "Host unlocked without physical keys")
    board.pressed = {(0, 0), (4, 14)}
    for _ in range(50):
        board.clock += 101
        status = board.command(0xFE, 7)
    check(status[0] == 1 and status[1] == 0, "Esc+Right failed to unlock")
    board.pressed.clear()
    board.command(0xFE, 8)
    check(board.command(0xFE, 5)[0] == 0, "Vial relock failed")
    check([board.key(0, 4, col) for col in (5, 6, 7)] == [0x2C, 0x4B, 0x4E],
          "Incorrect Space, PgUp or PgDn physical mapping")
    check(board.key(2, 4, 5) == 1 and board.key(3, 4, 5) == 1, "Spare layers must pass through")

    fn, space, j = (4, 3), (4, 5), (2, 8)
    one, two = (0, 2), (0, 3)
    check(board.key(0, *fn) == 0x5221, "Factory Fn position must momentarily select layer 1")
    board.event(*fn, True)
    board.advance(3500)
    top_row = {}
    for index, legend in enumerate("1234567890-="):
        key = (0, 2 + index)
        top_row[legend] = {"output": f"F{index + 1}", "reports_hex": expect_tap(board, key, 0x3A + index)}
    overlapping = expect_overlap(board, one, two)
    board.event(*fn, False)
    base_top = [0x1E + i for i in range(10)] + [0x2D, 0x2E]
    for index, usage in enumerate(base_top):
        expect_tap(board, (0, 2 + index), usage)

    assignments = [(1, *two, 0x41), (0, *space, 0x422C), (2, *j, 0x50), (3, 4, 7, 0x3A)]
    for layer, row, col, keycode in assignments:
        board.command(5, layer, row, col, keycode >> 8, keycode & 0xFF)
        check(board.key(layer, row, col) == keycode, "Raw HID keymap write failed")
    saved = bytes(board.cpu.mem_read(SECTOR, SECTOR_SIZE))
    check(saved != b"\xff" * SECTOR_SIZE and board.writes > 0, "No programming of persistent flash")
    cold = Replay(firmware, symbol, saved)
    for layer, row, col, keycode in assignments:
        check(cold.key(layer, row, col) == keycode, "Raw HID keymap assignment lost at cold boot")
    check(cold.command(0xFE, 5)[0] == 0, "Device did not relock on cold boot")
    cold.event(*fn, True)
    cold.advance(3500)
    for _ in range(2):
        fn_2 = expect_tap(cold, two, 0x41)
    expect_tap(cold, one, 0x3A)
    cold.event(*fn, False)
    plain_2 = expect_tap(cold, two, 0x1F)

    cold.reports.clear()
    cold.event(*space, True)
    cold.advance(35)
    cold.event(*space, False)
    check(cold.reports == [hid_report((0x2C,)), hid_report()], f"Space tap emitted {cold.reports}")
    space_tap = [r.hex(" ") for r in cold.reports]
    for held in (3500, 15):
        cold.reports.clear()
        cold.event(*space, True)
        cold.advance(held)
        check(not cold.reports, "Holding LT emitted a premature Space")
        for _ in range(2):
            space_j = expect_tap(cold, j, 0x50)
        cold.reports.clear()
        cold.event(*space, False)
        check(all(r == hid_report() for r in cold.reports), "LT release emitted a stray tap")
        plain_j = expect_tap(cold, j, 0x0D)

    # Native VIA factory reset restores all edits, including the user-defined prefix.
    cold.command(6)
    reset = Replay(firmware, symbol, bytes(cold.cpu.mem_read(SECTOR, SECTOR_SIZE)))
    check([reset.key(layer, row, col) for layer, row, col, _ in assignments] == [0x3B, 0x2C, 1, 1],
          "Factory keymap reset did not survive reboot")
    return {"method": "Release Cortex-M image executes Raw HID, wear leveling, physical key events and timer ticks; host transport, timer and flash controller are simulated",
            "protocol": 6, "uid_wire_hex": uid.hex(), "dynamic_layers": 4, "dynamic_combo_slots": 0,
            "physical_unlock": "Esc + Right", "host_only_unlock_rejected": True,
            "definition_decompressed_from_device": True, "layer_3_edit_survives_cold_boot": True,
            "factory_fn_layer": {"held_ms": 3500, "top_row": top_row, "overlapping_f1_f2_reports_hex": overlapping,
                                 "all_top_row_base_usages_restored": True},
            "prefix_layers_after_cold_boot": {
                "fn_hold_ms": 3500, "fn_2": "F8", "fn_2_reports_hex": fn_2, "fn_1": "F1",
                "release_fn_then_2_reports_hex": plain_2, "space_keycode": "0x422C",
                "space_tap_ms": 35, "space_tap_reports_hex": space_tap, "space_hold_j": "Left",
                "space_hold_ms": [3500, 15], "target_presses_per_hold": 2,
                "space_j_reports_hex": space_j, "release_space_then_j_reports_hex": plain_j,
                "raw_hid_reset_restores_defaults_after_reboot": True},
            "wear_leveling_flash_sector": 1, "flash_start": hex(SECTOR), "flash_reserved_bytes": SECTOR_SIZE,
            "logical_eeprom_bytes": 4096, "simulated_flash_halfword_writes": board.writes,
            "post_edit_flash_sha256": hashlib.sha256(saved).hexdigest()}
