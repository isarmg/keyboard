import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { Keyboard, RawHID, deviceFilter, mapIndex } from "./web/protocol.mjs";
import { clearPrefix, saveBinding } from "./web/layers.mjs";

const read = (file) => readFileSync(new URL(file, import.meta.url), "utf8");
const keys = JSON.parse(read("./web/layout.json"));
const byName = (name) => keys.find((key) => key.legend === name);
const firmwareUID = [0x6e,0x7d,0x5c,0x23,0xa1,0x12,0x9b,0x42];

function defaults() {
  const map = new Uint16Array(48);
  for (const k of keys) {
    map[mapIndex(0, k)] = k.base;
    for (let l=1; l<4; l++) map[mapIndex(l,k)] = l===1 && k.legend==="V" ? 0x7e00 : 1;
  }
  return map;
}
class Device {
  map = defaults();
  calls = [];
  uid = firmwareUID;
  async exchange(req) {
    assert.equal(req.length,32);
    this.calls.push([...req]);
    const res=req.slice(), data=new DataView(res.buffer);
    const [cmd,layer,row,col]=req;
    if (cmd===0xfe && layer===0) res.set([6,0,0,0,...this.uid]);
    else if (cmd===0x11) res[1]=4;
    else if (cmd===0x12) {
      const offset=data.getUint16(1);
      assert.ok(col<=28 && offset+col<=96);
      for (let j=0;j<col;j+=2) data.setUint16(4+j,this.map[(offset+j)/2]);
    } else if (cmd===4 || cmd===5) {
      const index=mapIndex(layer,{row,col});
      if (cmd===4) data.setUint16(4,this.map[index]); else this.map[index]=data.getUint16(4);
    } else if (cmd===6) this.map=defaults();
    else assert.fail('Unexpected request');
    return res;
  }
}

test("12 editable positions match the PCB file, all are standard 1U", () => {
  const csv=read("../PCB/key-pin-map.csv").trim().split(/\r?\n/);
  assert.deepEqual(keys.map(({ref,legend,row,col,width})=>[ref,legend,row,col,width]),
    csv.slice(1).map((l)=>{const r=l.split(","); return [r[0],r[1],+r[2],+r[3],+r[12]];}));
  assert.equal(keys.length,12);
  assert.deepEqual(keys.slice(8).map(({legend,col,width})=>[legend,col,width]), [["Space",0,1],["V",1,1],["Del",2,1],["Backspace",3,1]]);
});
test("only USB12 is selected; Vial UID is checked before any map writes", async () => {
  assert.deepEqual(deviceFilter,{vendorId:0xfeed,productId:0x677d,usagePage:0xff60,usage:0x61});
  for (const uid of [[0x6a,0x7c,0x4b,0x8c,0x98,0xfd,0xa1,0xfd],
    [0x6e,0x7d,0x5c,0x23,0xa1,0x13,0x9b,0x40]]) {
    const dev=new Device(); dev.uid=uid;
    const kb=new Keyboard(dev);
    await assert.rejects(kb.connect(),/USB12/);
    await assert.rejects(kb.setKey(0,0,0,4));
    assert.equal(dev.calls.length,1);
  }
});
test("reads four 3×4 layers and rejects out-of-range cells", async () => {
  const dev=new Device(), kb=new Keyboard(dev);
  assert.deepEqual((await kb.connect()).map,[...defaults()]);
  assert.deepEqual(dev.calls.filter(([c])=>c===0x12).map((p)=>[p[2],p[3]]),[[0,28],[28,28],[56,28],[84,12]]);
  for (let layer=0;layer<4;layer++) {
    await assert.rejects(kb.setKey(layer,2,4,4));
    await assert.rejects(kb.setKey(layer,3,0,4));
  }
  assert.equal(dev.calls.filter(([c])=>c===5).length,0);
  await kb.setKey(1,1,2,58);
  assert.equal((await kb.read()).map[mapIndex(1,byName("1"))],58);
  assert.deepEqual((await kb.reset()).map,[...defaults()]);
});
test("tap Space, hold Space+C; clearing restores both without touching Fn+V", async () => {
  const dev=new Device(), kb=new Keyboard(dev); await kb.connect();
  const space=byName("Space"), c=byName("C");
  const saved=await saveBinding(kb,keys,space,c,80);
  assert.equal(saved.map[mapIndex(0,space)],0x422c);
  assert.equal(saved.map[mapIndex(2,c)],80);
  assert.equal(saved.map[mapIndex(1,byName("V"))],0x7e00);
  assert.deepEqual((await clearPrefix(kb,keys,space)).map,[...defaults()]);
});
test("checks write echo/readback and retires a disconnected WebHID transport", async () => {
  const dev=new Device(), kb=new Keyboard(dev); await kb.connect();
  const original=dev.exchange.bind(dev);
  dev.exchange=async(req)=>{const r=await original(req); if(req[0]===4) r[5]^=1; return r;};
  await assert.rejects(kb.setKey(0,0,0,41),/读回/);
  const ev=new EventTarget(); Object.assign(ev,{opened:true,close:async()=>{ev.opened=false;},async sendReport(id,packet){
    assert.equal(id,0); const data=new Uint8Array(37); data.set(packet,3);
    ev.dispatchEvent(Object.assign(new Event("inputreport"),{reportId:0,data:new DataView(data.buffer,3,32)}));
  }});
  const raw=new RawHID(ev); assert.equal((await raw.exchange(new Uint8Array(32).fill(42)))[0],42);
  await raw.close(); await assert.rejects(raw.exchange(new Uint8Array(32)),/断开/);
});

test("new prefix survives disconnect before or after either write without stranding a layer", async () => {
  const { saveBinding } = await import("./web/layers.mjs");
  const keys = JSON.parse(readFileSync(new URL("./web/layout.json", import.meta.url), "utf8"));
  const prefix = keys.find((key) => key.legend === "Space");
  const target = keys.find((key) => key.legend === "C");
  const fn = keys.find((key) => key.legend === "Fn");
  const value = 0x50; // Left.
  for (const interruption of [1, 2]) {
    for (const committed of [false, true]) {
      const device = new Device();
      device.map.fill(1);
      device.map[mapIndex(0, prefix)] = 0x2c;
      device.map[mapIndex(0, fn)] = 0x5221;
      device.map[mapIndex(1, target)] = 0x3a;
      const initial = [...device.map];
      let writes = 0, disconnected = false;
      const keyboard = new Keyboard({
        async exchange(request) {
          if (disconnected) throw Error("USB unplugged");
          if (request[0] !== 5 || ++writes !== interruption) return device.exchange(request);
          if (committed) await device.exchange(request);
          disconnected = true;
          throw Error("USB unplugged");
        },
      });
      await keyboard.connect();
      await assert.rejects(saveBinding(keyboard, keys, prefix, target, value), /USB unplugged/);
      const prefixOnDevice = interruption === 2 || committed;
      const expected = [...initial];
      if (prefixOnDevice) expected[mapIndex(0, prefix)] = 0x422c;
      if (interruption === 2 && committed) expected[mapIndex(2, target)] = value;
      assert.deepEqual([...device.map], expected);

      const reconnect = new Keyboard(device);
      await reconnect.connect();
      expected[mapIndex(0, prefix)] = 0x422c;
      expected[mapIndex(2, target)] = value;
      assert.deepEqual((await saveBinding(reconnect, keys, prefix, target, value)).map, expected);
    }
  }
});
