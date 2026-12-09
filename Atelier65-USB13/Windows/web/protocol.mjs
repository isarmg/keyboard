// VIA's 16-bit dynamic keymap values are sent big endian in 32-byte Raw HID reports.
export const deviceFilter = { vendorId: 0xfeed, productId: 0x677d, usagePage: 0xff60, usage: 0x61 };
const uid = [0x6e, 0x7d, 0x5c, 0x23, 0xa1, 0x13, 0x9b, 0x40];
const rows = 3, columns = 5;
const same = (a, b) => a.length === b.length && a.every((v, i) => v === b[i]);
const range = (x, max) => Number.isInteger(x) && x >= 0 && x < max;

export class RawHID {
  constructor(device) {
    this.device = device;
    this.pending = null;
    this.closed = false;
    this.receive = (event) => {
      if (!this.pending || event.reportId !== 0 || event.data.byteLength !== 32) return;
      const bytes = new Uint8Array(event.data.buffer, event.data.byteOffset, 32).slice();
      this.pending.resolve(bytes);
    };
    device.addEventListener("inputreport", this.receive);
  }
  async exchange(request) {
    if (this.closed || !this.device.opened) throw new Error("键盘已断开，请重新连接。");
    if (this.pending) throw new Error("上一个 USB 请求尚未完成。");
    let timer;
    const response = new Promise((resolve, reject) => {
      this.pending = { resolve, reject };
      timer = setTimeout(() => reject(new Error("键盘响应超时，请重新连接并读取实际配置。")), 1800);
    });
    try {
      const [, reply] = await Promise.all([this.device.sendReport(0, request), response]);
      return reply;
    } catch (e) {
      await this.close();
      throw e;
    } finally {
      clearTimeout(timer);
      this.pending = null;
    }
  }
  async close() {
    if (this.closed) return;
    this.closed = true;
    this.device.removeEventListener("inputreport", this.receive);
    this.pending?.reject(new Error("键盘已断开。"));
    if (this.device.opened) await this.device.close().catch(() => {});
  }
}

export const mapIndex = (layer, key) => (layer * rows + key.row) * columns + key.col;

export class Keyboard {
  constructor(transport) {
    this.transport = transport;
    this.layers = 0;
  }
  async send(...bytes) {
    const frame = new Uint8Array(32);
    frame.set(bytes);
    return this.transport.exchange(frame);
  }
  async connect() {
    this.layers = 0;
    const id = await this.send(0xfe, 0);
    if (id.length !== 32 || new DataView(id.buffer, id.byteOffset, id.byteLength).getUint32(0, true) !== 6 ||
        !same(uid, [...id.slice(4, 12)]))
      throw new Error("请选择已刷入 Atelier65 USB13 Vial 固件的键盘。");
    const layer = await this.send(0x11);
    if (layer[0] !== 0x11 || layer[1] !== 4)
      throw new Error("固件未提供此版工具需要的四个键位层。");
    this.layers = layer[1];
    try {
      return await this.read();
    } catch (error) {
      this.layers = 0;
      throw error;
    }
  }
  async read() {
    if (!this.layers) throw new Error("请先连接键盘。");
    const map = [], length = rows * columns * this.layers * 2;
    for (let offset = 0; offset < length; offset += 28) {
      const count = Math.min(28, length - offset);
      const args = [0x12, offset >> 8, offset & 255, count];
      const data = await this.send(...args);
      if (data.length !== 32 || !same(args, [...data.slice(0, 4)]))
        throw new Error("键位数据块的地址不匹配，请重新读取。");
      for (let i = 4; i < 4 + count; i += 2) map.push(data[i] * 256 + data[i + 1]);
    }
    return {map};
  }
  async setKey(layer, row, col, code) {
    if (!range(layer, this.layers) || !range(row, rows) || !range(col, columns) || !range(code, 65536) ||
        (row === 2 && (col === 0 || col === 2)))
      throw new Error("键位或键码超出范围。");
    const args = [layer, row, col, code >> 8, code & 255];
    const written = await this.send(0x05, ...args);
    if (!same([0x05, ...args], [...written.slice(0, 6)]))
      throw new Error("键盘未确认写入该键位。");
    const out = await this.send(0x04, layer, row, col);
    if (!same([0x04, ...args], [...out.slice(0, 6)]))
      throw new Error("键盘读回的键值不符，请重新读取。");
  }
  async reset() {
    if (!this.layers) throw new Error("请先连接键盘。");
    const ack = await this.send(0x06);
    if (ack[0] !== 0x06) throw new Error("键盘未确认恢复默认键位。");
    return this.read();
  }
}
