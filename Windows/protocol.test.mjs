import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { Keyboard, RawHID, mapIndex } from "./web/protocol.mjs";

class Device {
  map = new Uint16Array(300);
  calls = [];
  async exchange(req) {
    assert.equal(req.length, 32);
    this.calls.push([...req]);
    const res = req.slice(),
      data = new DataView(res.buffer);
    const [cmd, sub, row, col] = req;
    if (cmd === 0xfe && sub === 0) {
      res.set([6, 0, 0, 0, 0x6a, 0x7c, 0x4b, 0x8c, 0x98, 0xfd, 0xa1, 0xfd]);
    } else if (cmd === 0x11) res[1] = 4;
    else if (cmd === 0x12) {
      const off = data.getUint16(1),
        count = req[3];
      assert.ok(count <= 28 && off + count <= 600);
      for (let i = 0; i < count; i += 2) data.setUint16(4 + i, this.map[(off + i) / 2]);
    } else if (cmd === 4 || cmd === 5) {
      const i = mapIndex(sub, { row, col });
      if (cmd === 4) data.setUint16(4, this.map[i]);
      else this.map[i] = data.getUint16(4);
    } else if (cmd === 6) this.map.fill(0);
    else assert.fail("Unexpected command");
    return res;
  }
}

test("reads all four layers and verifies both held-only and tap/hold prefix encodings", async () => {
  const device = new Device(),
    keyboard = new Keyboard(device);
  assert.deepEqual(await keyboard.connect(), { map: Array(300).fill(0) });
  const prefix = { row: 4, col: 1 },
    target = { row: 0, col: 2 };
  await keyboard.setKey(0, prefix.row, prefix.col, 0x5221); // MO(1)
  await keyboard.setKey(1, target.row, target.col, 0x003a); // Fn+1 -> F1
  await keyboard.setKey(0, 2, 3, 0x4216); // LT(2,S)
  await keyboard.setKey(2, 4, 14, 0x004c);
  const { map } = await new Keyboard(device).connect();
  assert.equal(map[mapIndex(0, prefix)], 0x5221);
  assert.equal(map[mapIndex(1, target)], 0x003a);
  assert.equal(map[mapIndex(0, { row: 2, col: 3 })], 0x4216);
  assert.equal(map[mapIndex(2, { row: 4, col: 14 })], 0x004c);
  assert.deepEqual(await keyboard.reset(), { map: Array(300).fill(0) });
});

test("wrong identity, incompatible layer count, wrong block address, failed writes and disconnect reject", async () => {
  for (const [failing, corrupt, error] of [
    [0xfe, (r) => r[4]++, /70 键/],
    [0x11, (r) => r[1]--, /四个/],
    [0x12, (r) => r[2]++, /地址/],
  ]) {
    const device = new Device();
    const kb = new Keyboard({
      exchange: async (req) => {
        const reply = await device.exchange(req);
        if (req[0] === failing) corrupt(reply);
        return reply;
      },
    });
    await assert.rejects(kb.connect(), error);
    await assert.rejects(kb.setKey(0, 0, 0, 6));
    assert.ok(!device.calls.some(([cmd]) => cmd === 5));
  }
  const device = new Device(),
    kb = new Keyboard(device);
  await kb.connect();
  const exchange = device.exchange.bind(device);
  for (const operation of [5, 4]) {
    device.exchange = async (req) => {
      const reply = await exchange(req);
      if (req[0] === operation) reply[5] ^= 1;
      return reply;
    };
    await assert.rejects(kb.setKey(1, 2, 3, 0x4104), /未确认|读回/);
  }
  device.exchange = async () => {
    throw new Error("断开");
  };
  await assert.rejects(kb.setKey(1, 2, 3, 0x4104), /断开/);
  await assert.rejects(kb.reset(), /断开/);
});
test("WebHID subscribes before sending and supports sliced DataViews", async () => {
  const ev = new EventTarget();
  Object.assign(ev, {
    opened: true,
    close: async () => {
      ev.opened = false;
    },
    sendReport: async (id, packet) => {
      assert.equal(id, 0);
      const data = new Uint8Array(37);
      data.set(packet, 4);
      const event = Object.assign(new Event("inputreport"), {
        reportId: 0,
        data: new DataView(data.buffer, 4, 32),
      });
      ev.dispatchEvent(event);
    },
  });
  const usb = new RawHID(ev);
  assert.equal((await usb.exchange(new Uint8Array(32).fill(7)))[0], 7);
  await usb.close();
  await assert.rejects(usb.exchange(new Uint8Array(32)), /断开/);
});
test("all 70 editable coordinates match the actual production pin map", () => {
  const art = JSON.parse(fs.readFileSync(new URL("./web/layout.json", import.meta.url)));
  const csv = fs
    .readFileSync(new URL("../PCB/key-pin-map.csv", import.meta.url), "utf8")
    .trim()
    .split(/\r?\n/);
  const hw = new Map(
    csv.slice(1).map((s) => {
      // The only quoted key legend in the schedule is the comma key.
      const [ref, name, row, col] = s.replace('","', "Comma").split(",");
      return [ref, { legend: name === "Comma" ? "," : name, row: +row, col: +col }];
    }),
  );
  assert.equal(new Set(art.map((k) => k.row + ":" + k.col)).size, 70);
  for (const { ref, ...k } of art) assert.deepEqual(k, hw.get(ref));
  assert.deepEqual(
    art.slice(60, 65).map((k) => k.legend),
    ["Space", "PgUp", "PgDn", "Home", "End"],
  );
});

test("removing a tap/hold prefix preserves a layer reachable through another layer's toggle", async () => {
  const { clearPrefix } = await import("./web/layers.mjs");
  const space = { ref: "SW69", row: 4, col: 5 };
  const j = { ref: "SW36", row: 2, col: 7 };
  const map = new Array(300).fill(1);
  map[mapIndex(0, space)] = 0x422c;
  map[mapIndex(1, j)] = 0x5262;
  map[mapIndex(2, j)] = 0x50;
  const board = {
    read: async () => ({ map: [...map] }),
    setKey: async (layer, row, col, code) => {
      map[mapIndex(layer, { row, col })] = code;
    },
  };
  await clearPrefix(board, [space, j], space);
  assert.equal(map[mapIndex(0, space)], 0x2c);
  assert.equal(map[mapIndex(2, j)], 0x50);
});

test("new prefix survives disconnect before or after either write without stranding a layer", async () => {
  const { saveBinding } = await import("./web/layers.mjs");
  const keys = JSON.parse(fs.readFileSync(new URL("./web/layout.json", import.meta.url), "utf8"));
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
