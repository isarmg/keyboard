"""Run the USB12 web UI against its compiled ARM firmware through an emulated USB device."""
import sys
from functools import cache
import argparse
import hashlib
import json
import mimetypes
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT.parents[1] / "FIRMWARE"))
from verify_build import elf_symbol, flash_bytes
from verify_vial import Replay, SECTOR, SECTOR_SIZE

ORIGIN = "http://127.0.0.1:18376/"
MOCK = """
const dev = new EventTarget();
Object.assign(dev, {opened:false, collections:[{usagePage:0xff60,usage:0x61}],
 async open(){this.opened=true}, async close(){this.opened=false},
 async sendReport(reportId,data){
   if(!this.opened||reportId!==0||data.length!==32) throw Error('Bad packet');
   const reply=Uint8Array.from(await window.testReport([...data]));
   this.dispatchEvent(Object.assign(new Event('inputreport'),{reportId:0,data:new DataView(reply.buffer)}));
 }});
const hid=new EventTarget();
hid.requestDevice=async({filters:[f]})=>{
 if(f.vendorId!==0xfeed||f.productId!==0x677d||f.usagePage!==0xff60||f.usage!==0x61) throw Error('Wrong picker');
 return [dev];
};
Object.defineProperty(navigator,'hid',{value:hid});
"""


def run(browser, output, binary, elf, screenshot):
    assets = ROOT / "web"
    keys = json.loads((assets / "layout.json").read_text())
    image, firmware = elf.read_bytes(), binary.read_bytes()
    assert flash_bytes(image) == firmware, "ELF and BIN differ"
    @cache
    def symbol(name):
        return elf_symbol(image, name, address_only=True)
    sim = Replay(firmware, symbol)
    initial = tuple(sim.key(l,k["row"],k["col"]) for l in range(4) for k in keys)
    assert all(v == k["base"] for v,k in zip(initial,keys))
    packets = 0

    def report(req):
        nonlocal packets
        packets += 1
        return list(sim.command(*req))

    def serve(route):
        path = route.request.url.removeprefix(ORIGIN) or "index.html"
        source = assets / path
        if source.parent != assets or not source.is_file():
            route.abort()
        else:
            route.fulfill(body=source.read_bytes(), content_type=mimetypes.guess_type(path)[0] or "application/octet-stream")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=browser, args=["--disable-dev-shm-usage"])
        page = browser.new_page(viewport={"width": 1000, "height": 850})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda dialog: dialog.accept())
        page.route(ORIGIN + "**", serve)
        page.expose_function("testReport", report)
        page.add_init_script(MOCK)
        page.goto(ORIGIN)

        key = lambda ref: page.locator(f'button[aria-label^="{ref} ·"]')
        expect(page.locator(".key")).to_have_count(12)
        expect(page.locator("#selection")).to_have_text("Fn + V")
        expect(page.locator("#code")).to_have_value(str(0x7e00))
        expect(page.locator("#save")).to_be_disabled()
        rect = key("SW18").bounding_box()
        unit = key("SW6").bounding_box()
        assert abs(rect["width"] - unit["width"]) <= 1
        assert abs(rect["x"] - key("SW6").bounding_box()["x"]) <= 1
        page.click("#connect")
        expect(page.locator("#state")).to_contain_text("USB12 / 12 键")
        if screenshot:
            page.screenshot(path=screenshot, full_page=True)
        key("SW22").click()
        page.select_option("#code", "58")
        page.click("#save")
        expect(page.locator("#message")).to_contain_text("读回核对")
        assert sim.key(1,1,2) == 58
        page.select_option("#prefix", "SW18")
        key("SW19").click()
        page.select_option("#code", "80")
        page.click("#save")
        expect(page.locator("#message")).to_contain_text("读回核对")
        assert sim.key(0,2,0) == 0x422c and sim.key(2,1,3) == 80
        page.click("#connect")
        sim = Replay(firmware, symbol, bytes(sim.cpu.mem_read(SECTOR, SECTOR_SIZE)))
        page.click("#connect")
        expect(page.locator("#code")).to_have_value("80")
        page.click("#clear-prefix")
        expect(page.locator("#message")).to_contain_text("清除")
        assert sim.key(0,2,0) == 44 and sim.key(2,1,3) == 1
        page.click("#reset")
        expect(page.locator("#message")).to_contain_text("恢复并重新读取")
        assert tuple(sim.key(l,k["row"],k["col"]) for l in range(4) for k in keys) == initial
        page.click("#connect")
        expect(page.locator("#state")).to_contain_text("未连接")
        expect(page.locator("#save")).to_be_disabled()
        assert not errors, errors
        version = browser.version
        browser.close()
    output.write_text(json.dumps({"browser": version, "hardware": "emulated WebHID + ARM firmware + flash",
          "firmware_sha256": hashlib.sha256(firmware).hexdigest(), "elf_sha256": hashlib.sha256(image).hexdigest(),
          "cold_boot_persisted": True, "physical_windows_keyboard_tested": False, "keys": len(keys),
          "raw_hid_transactions": packets, "visible_1u_spacebar": True,
          "fn_mapping_and_tap_hold_and_reset_passed": True, "web_sha256": {
              p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(assets.iterdir())}},
              indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", help="Chromium / Chrome executable path")
    parser.add_argument("--output", type=Path, default=ROOT / "ui-check.json")
    parser.add_argument("--bin", type=Path, default=ROOT.parent / "FIRMWARE/Atelier65-USB13.bin")
    parser.add_argument("--elf", type=Path, default=ROOT.parent / "FIRMWARE/Atelier65-USB13.elf")
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()
    run(args.browser, args.output, args.bin, args.elf, args.screenshot)
