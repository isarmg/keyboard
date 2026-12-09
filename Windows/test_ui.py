"""Drive the shipping configurator through Chromium into the built Vial ARM image."""
import argparse
import csv
from hashlib import sha256
from functools import cache
from pathlib import Path
import json
import mimetypes
import sys

from playwright.sync_api import sync_playwright, expect

HERE = Path(__file__).resolve().parent
FW = HERE.parent / 'FIRMWARE'
sys.path.insert(0, str(FW))
from verify_build import elf_symbol, flash_bytes
from verify_vial import Replay, SECTOR, SECTOR_SIZE

WEBHID = """
const dev = new EventTarget();
Object.assign(dev, {vendorId:0xfeed, productId:0x676d, opened:false,
  collections:[{usagePage:0xff60,usage:0x61}],
  async open(){this.opened=true}, async close(){this.opened=false},
  async sendReport(reportId,data){
    if (!this.opened || reportId!==0 || data.byteLength!==32) throw Error('Invalid host HID frame');
    const reply=Uint8Array.from(await window.firmwareReport(Array.from(data)));
    this.dispatchEvent(Object.assign(new Event('inputreport'),{reportId:0,data:new DataView(reply.buffer)}));
  }});
const hid = new EventTarget();
hid.requestDevice = async ({filters}) => {
  const f=filters[0];
  if(f.vendorId!==dev.vendorId || f.productId!==dev.productId || f.usagePage!==0xff60 || f.usage!==0x61) throw Error('Invalid HID picker filter');
  return [dev];
};
Object.defineProperty(navigator,'hid',{value:hid});
"""

def digest(file):
    return sha256(file.read_bytes()).hexdigest()

def run(elf, binary, chromium, screenshot):
    firmware = binary.read_bytes()
    image = elf.read_bytes()
    assert flash_bytes(image) == firmware, 'ELF and shipped BIN differ'

    @cache
    def address(name):
        return elf_symbol(image, name, address_only=True)

    sim = Replay(firmware, address)
    transfers = 0

    def transact(data):
        nonlocal transfers
        transfers += 1
        return list(sim.command(*data))

    def serve(route):
        path = route.request.url.removeprefix('http://127.0.0.1:18376/').split('?', 1)[0]
        file = HERE / 'web' / (path or 'index.html')
        if not file.is_file() or file.parent != HERE / 'web':
            return route.abort()
        route.fulfill(body=file.read_bytes(), content_type=mimetypes.guess_type(file.name)[0] or 'application/octet-stream')

    with (HERE.parent / 'PCB/key-pin-map.csv').open(newline='') as stream:
        by_key = {row['base']: row for row in csv.DictReader(stream)}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chromium, args=['--disable-dev-shm-usage'])
        browser_version = browser.version
        page = browser.new_page(viewport={'width': 1310, 'height': 920})
        page.route('http://127.0.0.1:18376/**', serve)
        page.expose_function('firmwareReport', transact)
        page.add_init_script(WEBHID)
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('dialog', lambda d: d.accept())
        page.goto('http://127.0.0.1:18376/')
        expect(page.locator('.key')).to_have_count(70)
        expect(page.locator('#save')).to_be_disabled()
        page.click('#connect')
        expect(page.locator('#state')).to_contain_text('已连接')
        button = lambda label: page.locator(f'button[aria-label^="{by_key[label]["switch"]} ·"]')
        def position(name):
            row=by_key[name]
            return int(row['matrix_row']), int(row['matrix_col'])
        def event(label, down):
            sim.event(*position(label), down)
        def tap(label, usage):
            sim.reports.clear()
            event(label, True)
            event(label, False)
            assert any(usage in r[2:] for r in sim.reports), (label,usage,sim.reports)
            assert sim.reports[-1]==bytes(8), (label,sim.reports[-1])

        expect(page.locator('#selection')).to_have_text('Fn + 1')
        expect(page.locator('#code')).to_have_value('58')
        event('Fn',True)
        sim.clock+=3200
        top = list('1234567890-=')
        for i,key in enumerate(top):
            tap(key,58+i)
            expect(button(key)).to_contain_text(f'F{i+1}')
        event('Fn',False)
        tap('1',30)
        if screenshot:
            page.screenshot(path=screenshot,full_page=True)

        button('2').click()
        page.select_option('#code','65') # F8
        page.click('#save')
        expect(page.locator('#message')).to_contain_text('读回核对')
        assert sim.key(1,*position('2'))==65

        page.select_option('#prefix',by_key['Space']['switch'])
        button('J').click()
        page.select_option('#code','80') # Left
        page.click('#save')
        expect(page.locator('#message')).to_contain_text('读回核对')
        assert sim.key(0,*position('Space'))==0x422c
        assert sim.key(2,*position('J'))==80

        page.click('#connect')
        expect(page.locator('#state')).to_contain_text('未连接')
        sim=Replay(firmware,address,bytes(sim.cpu.mem_read(SECTOR,SECTOR_SIZE)))
        page.click('#connect')
        expect(page.locator('#state')).to_contain_text('已连接')
        expect(page.locator('#code')).to_have_value('80')
        event('Fn',True)
        tap('2',65)
        event('Fn',False)
        tap('2',31)
        tap('Space',44)
        sim.clock+=1000
        event('Space',True)
        sim.clock+=1200
        tap('J',80)
        tap('J',80)
        event('Space',False)
        tap('J',13)
        page.click('#clear-prefix')
        expect(page.locator('#message')).to_contain_text('清除')
        assert sim.key(0,*position('Space'))==44 and sim.key(2,*position('J'))==1
        page.click('#reset')
        expect(page.locator('#message')).to_contain_text('恢复')
        assert sim.key(1,*position('2'))==59
        page.click('#mapping')
        button('PgUp').click()
        page.select_option('#code','41')
        page.click('#save')
        expect(page.locator('#message')).to_contain_text('读回核对')
        tap('PgUp',41)
        page.click('#reset')
        expect(page.locator('#message')).to_contain_text('恢复')
        tap('PgUp',75)
        assert not errors, errors
        browser.close()

    return {'status':'pass','browser':'Chromium '+browser_version,
            'method':'Shipping web UI; simulated WebHID, flash controller and matrix events; actual release ARM code and independent HID output checks.',
            'firmware_sha256':sha256(firmware).hexdigest(),'elf_sha256':digest(elf),
            'web_sha256':{p.name:digest(p) for p in sorted((HERE/'web').iterdir()) if p.is_file()},
            'raw_hid_transactions':transfers,'physical_positions':len(by_key),
            'circuit_power_cycle_simulated':True,'fn_top_row_hid_usages':list(range(58,70)),
            'prefix_layers_after_cold_boot':{'Fn+2':'F8','Space+J':'Left','Space tap':'Space'},
            'restored_factory_layout':True,
            'physical_windows_host_and_usb_keyboard_tested':False}

if __name__ == '__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--elf',type=Path,required=True)
    cli.add_argument('--bin', type=Path, default=FW/'Atelier65-F446-1k-Backlight.bin')
    cli.add_argument('--chromium',required=True)
    cli.add_argument('--screenshot',type=Path)
    cli.add_argument('--output',type=Path,default=HERE/'ui-check.json')
    args=cli.parse_args()
    result=run(args.elf,args.bin,args.chromium,args.screenshot)
    args.output.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
    print(f"{result['raw_hid_transactions']} Raw HID exchanges passed.")
