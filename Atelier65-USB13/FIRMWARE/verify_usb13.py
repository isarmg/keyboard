"""Check the shipped USB13 ARM image and replay its behavior; no hardware is accessed."""

import argparse
import csv
import hashlib
import json
import lzma
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
# Share the 70-key board's low-level ELF, USB and Cortex-M replay machinery.
shared = HERE.parents[1] / "FIRMWARE"
sys.path.insert(0, str(shared if (shared / "verify_build.py").is_file() else HERE / "shared"))
from verify_build import descriptors, elf_symbol, flash_bytes, pal_line, require
from verify_suspend import verify_suspend
from verify_vial import Replay, SECTOR, SECTOR_SIZE, expect_tap, hid_report
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0

PINNED = "dd43959ae5c08d8a28d38a1acf7b04e86b14a344"
UID = bytes.fromhex("6e7d5c23a1139b40")
CODE = {"Tab": 0x2b, "Win": 0xe3, "Shift": 0xe1, "Fn": 0x5221, "Caps": 0x39,
        "V": 0x19, "Esc": 0x29, "Enter": 0x28, "1": 0x1e, "C": 0x06,
        "Space": 0x2c, "Del": 0x4c, "Backspace": 0x2a}


def read_layout(root, pin_map):
    board = json.loads((root / "keyboard.json").read_bytes())
    vial = json.loads((root / "keymaps/default/vial.json").read_bytes())
    with pin_map.open(encoding="utf-8-sig", newline="") as f:
        switches = list(csv.DictReader(f))
    require(len(switches) == 13 and {k["base"] for k in switches} == set(CODE), "13 switch legends")
    require({k["gpio"] for k in switches}.isdisjoint({"PA9","PA11","PA12","PA13","PA14","PC2","PC10","PH0","PH1"})
            and len({k["gpio"] for k in switches}) == 13, "Reserved or duplicate direct input")
    require(board["indicators"] == {"caps_lock":"C2"}, "Host Caps indicator must drive PC2")
    direct = [[None] * 5 for _ in range(3)]
    positions, layout = {}, []
    keydefs = [[], [], []]
    for k in sorted(switches, key=lambda v: (int(v["matrix_row"]), int(v["matrix_col"]))):
        r, c = int(k["matrix_row"]), int(k["matrix_col"])
        w, name = int(k["width_u"]), k["base"]
        require(0 <= r < 3 and 0 <= c < 5 and direct[r][c] is None, "Matrix position")
        require((w == 3 if name == "Space" else w == 1)
                and float(k["native_x_mm"]) == 69 + 19*c
                and float(k["native_y_mm"]) == 12 + 19*r, "Physical position")
        label = f"{r},{c}"
        if w != 1:
            keydefs[r].append({"w": w})
        keydefs[r].append(label)
        layout.append({"label": name, "matrix": [r,c], "x": c - (w-1)//2, "y": r, "w": w})
        direct[r][c] = k["gpio"][1:]
        positions[name] = (r,c)
    require(direct == board["matrix_pins"]["direct"] and layout == board["layouts"]["LAYOUT"]["layout"],
            "QMK direct GPIO/layout differs from PCB key-pin-map.csv")
    require(vial["matrix"] == {"rows": 3, "cols": 5} and vial["layouts"]["keymap"] == keydefs
            and vial["productId"] == "0x677D" and vial["vendorId"] == "0xFEED",
            "Vial layout differs from PCB or prototype USB identity")
    return direct, positions, vial


def test_rollover(blob, symbol, keys):
    board = Replay(blob,symbol)
    board.call("eeconfig_init")
    board.call("eeconfig_read_keymap",symbol("keymap_config"))
    board.call("protocol_post_init")
    board.call("usb_device_state_set_protocol",1)  # Report protocol, not boot protocol.
    frames = []
    def capture(cpu, _address, _size, _data):
        frames.append(bytes(cpu.mem_read(cpu.reg_read(UC_ARM_REG_R0),32)))
        cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))
    pc=symbol("send_nkro") & ~1
    board.cpu.hook_add(UC_HOOK_CODE,capture,begin=pc,end=pc)
    names=("Tab","V","Esc","Enter","1","C","Space")
    held=set()
    for down, sequence in ((True,names),(False,names[::-1])):
        for name in sequence:
            (held.add if down else held.remove)(CODE[name])
            board.event(*keys[name],down)
            require(len(frames)==1,"Expected exactly one new NKRO report")
            report=frames.pop()
            active={i for i in range(240) if report[2 + i//8] & (1 << (i%8))}
            require(report[:2]==bytes([6,0]) and active==held, f"NKRO report after {name}")
    return 7


def test_vial(blob, symbol, definition, keys):
    require(blob[0x4000:0x8000] == b"\xff"*SECTOR_SIZE, "EEPROM is not erased in the first-flash image")
    board = Replay(blob, symbol)
    require(board.command(0xfe, 0)[:12] == struct.pack("<I",6) + UID, "Vial identity")
    size = int.from_bytes(board.command(0xfe, 1)[:4], "little")
    require(0 < size < 8192, "Vial definition size")
    raw = b"".join(board.command(0xfe, 2, *n.to_bytes(4,"little")) for n in range((size+31)//32))
    require(json.loads(lzma.decompress(raw[:size])) == definition, "Device's embedded layout differs")
    require(board.command(0x11)[1] == 4, "Dynamic layers")
    require(board.command(0xfe, 5)[:6] == bytes([0,0,*keys["Esc"],*keys["Backspace"]]), "Unlock keys")
    board.command(0xfe,6)
    board.pressed = {keys["Esc"], keys["Backspace"]}
    for _ in range(50):
        board.clock += 101
        answer = board.command(0xfe,7)
    require(answer[:2] == b"\1\0", "Physical unlock")
    board.pressed.clear()
    board.command(0xfe,8)
    require(board.command(0xfe,5)[0] == 0, "Physical relock")

    for name, pos in keys.items():
        require([board.key(i,*pos) for i in range(4)] == [CODE[name], 0x7e00 if name=="V" else 1, 1, 1],
                f"Incorrect factory map: {name}")
    for name, code in CODE.items():
        if name not in {"Fn","Win","Shift"}:
            expect_tap(board,keys[name],code)
    board.call("keyboard_pre_init_user")
    board.call("usb_device_state_init")
    board.call("usb_device_state_set_configuration",1,1)
    lights = []
    def capture(_cpu, _access, address, _size, value, _arg):
        value <<= 8*(address - 0x40020818)
        if value & (1<<10):
            lights.append(True)
        if value & (1<<26):
            lights.append(False)
    board.cpu.hook_add(UC_HOOK_MEM_WRITE, capture, begin=0x40020818,end=0x4002081b)
    board.cpu.ctl_flush_tb()
    board.event(*keys["Fn"],True)
    for _ in range(2):
        board.event(*keys["V"],True)
        board.event(*keys["V"],False)
    board.event(*keys["Fn"],False)
    require(lights == [True,False], "Physical Fn+V must switch PC10 on and off")
    # Exercise the compiled host-to-Caps path in a separate cold CPU. BSRR captures
    # the halfword written at SET/RESET; its electrical effect is a bench check.
    indicator = Replay(blob,symbol)
    indicator.call("protocol_post_init")
    for host_bits, expected_write in ((2,4),(0,4<<16)):
        indicator.call("usb_device_state_set_leds",host_bits)
        indicator.cpu.mem_write(0x40020818, bytes(4))
        indicator.call("led_task")
        require(int.from_bytes(indicator.cpu.mem_read(0x40020818,4),"little")==expected_write,
                "Host Caps status must write the matching level to PC2")
    expect_tap(board,keys["V"],CODE["V"])
    changes = ((1, keys["1"], 0x41), (0, keys["Space"], 0x422c),
               (2, keys["C"], 0x50), (3, keys["Tab"], 0x3a))
    for layer, pos, code in changes:
        board.command(5,layer,*pos,code>>8,code&255)
        require(board.key(layer,*pos) == code, "Write/read Raw HID")
    saved = bytes(board.cpu.mem_read(SECTOR, SECTOR_SIZE))
    cold = Replay(blob,symbol,saved)
    require(all(cold.key(layer,*pos)==code for layer,pos,code in changes), "Mappings lost on cold reset")
    cold.event(*keys["Fn"],True)
    expect_tap(cold, keys["1"],0x41)
    cold.event(*keys["Fn"],False)
    expect_tap(cold, keys["1"],CODE["1"])
    cold.reports.clear()
    cold.event(*keys["Space"],True); cold.advance(35); cold.event(*keys["Space"],False)
    require(cold.reports == [hid_report((CODE["Space"],)),hid_report()], "3u space tap")
    for delay in (15,3500):
        cold.event(*keys["Space"],True); cold.advance(delay)
        expect_tap(cold,keys["C"],0x50)
        cold.reports.clear()
        cold.event(*keys["Space"],False)
        require(all(r == hid_report() for r in cold.reports), "Stray space after hold")
        expect_tap(cold,keys["C"],CODE["C"])
    cold.command(6)
    reset = Replay(blob,symbol,bytes(cold.cpu.mem_read(SECTOR,SECTOR_SIZE)))
    require([reset.key(layer,*pos) for layer,pos,_ in changes]==[1,0x2c,1,1],"Factory reset")
    return {"protocol":6, "uid_wire_hex":UID.hex(), "layers":4, "embedded_definition_read":True,
            "physical_unlock":"Esc + Backspace","fn_v_gpio_toggled":True,"host_caps_pc2_replayed":True,
            "remap_persists_after_cold_boot":True,"tap_hold_test_ms":[15,35,3500],"factory_reset_replayed":True}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--elf", type=Path, default=HERE/"Atelier65-USB13.elf")
    p.add_argument("--bin", type=Path, default=HERE/"Atelier65-USB13.bin")
    p.add_argument("--write-report",action="store_true")
    args=p.parse_args()
    root=HERE/"atelier65_usb13"; pins=HERE.parent/"PCB/key-pin-map.csv"
    direct, positions, vial = read_layout(root,pins)
    image, binfile=args.elf.read_bytes(), args.bin.read_bytes()
    symbol=lambda n: elf_symbol(image,n,address_only=True)
    require(flash_bytes(image)==binfile,"ELF flash does not match BIN")
    require(elf_symbol(image,"direct_pins")==b"".join(struct.pack("<I",pal_line(pin)) for row in direct for pin in row),
            "Flash GPIO table differs from PCB")
    km=[0]*30
    for name,(r,c) in positions.items():
        km[r*5+c]=CODE[name]; km[15+r*5+c]=0x7e00 if name=="V" else 1
    require(elf_symbol(image,"keymaps")==struct.pack("<30H",*km),"Flash default keymap")
    device,config=elf_symbol(image,"DeviceDescriptor"),elf_symbol(image,"ConfigurationDescriptor")
    require(struct.unpack_from("<HHH",device,8)==(0xfeed,0x677d,0x0020),"Prototype device identity/version")
    require(int.from_bytes(config[2:4],"little")==len(config) and config[4]==3 and config[8]*2==250,
            "Configuration descriptor")
    ds=list(descriptors(config)); eps=[(d[2],int.from_bytes(d[4:6],"little"),d[6]) for d in ds if d[1]==5]
    require(eps==[(0x81,8,1),(0x82,32,1),(0x02,32,1),(0x83,32,1)],"USB HID endpoints")
    require(any(d[1]==4 and d[5:8]==bytes([3,1,1]) for d in ds) and b"\x85\x06" in elf_symbol(image,"SharedReport"),
            "Boot HID and NKRO")
    digest=lambda data: hashlib.sha256(data).hexdigest()
    report={"vial_qmk_commit":PINNED,"flash_address":"0x08000000","binary_bytes":len(binfile),
            "binary_sha256":digest(binfile),"elf_sha256":digest(image),"pin_map_sha256":digest(pins.read_bytes()),
            "pcb_sha256":digest((pins.parent/"Atelier65-USB13.kicad_pcb").read_bytes()),
            "usb_device":{"vid":"0xFEED","pid":"0x677D","bcdDevice":"0x0020","interrupt_endpoints":[
                {"address":hex(a),"max_packet_bytes":b,"interval_ms":t} for a,b,t in eps],"configured_max_ma":250},
            "nkro_simultaneous_ordinary_keys":test_rollover(binfile,symbol,positions),
            "gpio_count":len(positions),"matrix_rows":3,"matrix_cols":5,"space_width_u":3,"backlight_enable_pin":"PC10","caps_indicator_pin":"PC2",
            "vial_replay":test_vial(binfile,symbol,vial,positions),"usb_suspend_replay":verify_suspend(binfile,symbol),
            "verified_elf_flash_image_matches_bin":True, "hardware_tested":False}
    if args.write_report:
        (HERE/"verification.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    else:
        require(report==json.loads((HERE/"verification.json").read_bytes()),"Checked-in verification record differs")
    print(f"USB13 OK: {len(binfile)} bytes, 13 GPIO, four layers, Fn+V, Raw HID, suspend and cold-reset replay.")
if __name__=="__main__":
    main()
