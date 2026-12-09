import { Keyboard, RawHID, deviceFilter, mapIndex } from "./protocol.mjs";
import { groups, codeName } from "./keycodes.mjs";
import { prefixLayer, planPrefix, saveBinding, clearPrefix, inheritance } from "./layers.mjs";

const el = (id) => document.getElementById(id);
const keys = await (await fetch("./layout.json")).json();
const factoryFn = keys.find((k) => k.legend === "Fn");
const digits = keys.slice(1, 13);
let hid = null,
  board = null,
  data = null,
  mode = "fn",
  busy = false;
let prefix = factoryFn,
  selected = digits[0];
const buttons = new Map();
const legend = (k) =>
  ({
    LShift: "Shift",
    RShift: "Shift",
    RCtrl: "Ctrl",
    RAlt: "Alt",
    Left: "←",
    Right: "→",
    Down: "↓",
    Up: "↑",
    Grave: "`",
  })[k.legend] ?? k.legend;
const valueAt = (layer, k) => data.map[mapIndex(layer, k)];
const factoryFnValues = new Map(digits.map((k, i) => [k.ref, 58 + i]));
for (const [name, keycode] of [
  ["Home", 70],
  ["End", 73],
  ["L", 0x7e00],
]) {
  const key = keys.find((k) => k.legend === name);
  if (key) factoryFnValues.set(key.ref, keycode);
}
function info(text, error = false) {
  el("message").textContent = text;
  el("message").classList.toggle("error", error);
}
for (const [group, items] of groups) {
  const g = document.createElement("optgroup");
  g.label = group;
  for (const [code, name] of items) g.append(new Option(name, String(code)));
  el("code").append(g);
}
for (const k of keys) {
  el("prefix").add(new Option(k.legend, k.ref));
  const b = document.createElement("button");
  b.type = "button";
  b.className = "key";
  b.onclick = () => {
    if (!busy) {
      selected = k;
      info("");
      draw();
    }
  };
  buttons.set(k.ref, b);
  el("keyboard").append(b);
}
el("prefix").value = prefix.ref;
function describe(code) {
  const layer = prefixLayer(code);
  return layer ? "Fn " + layer : codeName(code);
}
function view() {
  if (mode === "single") return { layer: 0 };
  if (!data) return { layer: 1 };
  try {
    return planPrefix(data.map, keys, prefix);
  } catch (e) {
    return { layer: null, error: e.message };
  }
}
function draw() {
  const fn = mode === "fn",
    config = view();
  for (const k of keys) {
    const b = buttons.get(k.ref),
      face = legend(k),
      isPrefix = fn && k === prefix;
    let caption = face,
      changed = false;
    if (data) {
      const base = valueAt(0, k);
      const overlay = fn && config.layer !== null ? valueAt(config.layer, k) : inheritance;
      changed = fn && overlay !== inheritance && !isPrefix;
      caption = changed ? describe(overlay) : prefixLayer(base) ? face : describe(base);
    } else if (fn && prefix === factoryFn && factoryFnValues.has(k.ref)) {
      caption = codeName(factoryFnValues.get(k.ref));
      changed = true;
    }
    const title = document.createElement("span");
    title.textContent = caption;
    b.replaceChildren(title);
    if (changed && caption !== face) {
      const sub = document.createElement("small");
      sub.textContent = face;
      b.append(sub);
    }
    b.title = k.ref + " · " + k.legend + (changed ? " → " + caption : "");
    b.setAttribute("aria-label", b.title);
    b.classList.toggle("active", k === selected);
    b.classList.toggle("prefix-key", isPrefix);
    b.setAttribute("aria-pressed", String(selected === k));
  }
  el("state").textContent = data ? "已连接 · Atelier65 / 70 键" : "未连接 · 出厂布局预览";
  el("connect").textContent = data ? "断开键盘" : "连接键盘";
  el("selection").textContent = fn ? prefix.legend + " + " + selected.legend : selected.legend;
  el("hint").textContent = fn
    ? (config.error ??
      (prefix === selected
        ? "在键盘图上选择随后按的那颗键。"
        : config.fresh
          ? "写入后，单点 " +
            prefix.legend +
            " 保留原键值，按住它再按 " +
            selected.legend +
            " 会发送所选输出。"
          : "按住 " + prefix.legend + " 时生效；松开后恢复单键输入。"))
    : "在键盘图上选择要修改的键，再选择它的输出。";
  el("prefix-row").hidden = !fn;
  el("inherit").hidden = !fn;
  el("clear-prefix").hidden = !fn || !data || (valueAt(0, prefix) & 0xf000) !== 0x4000;
  el("save").disabled = busy || !data || (fn && (config.error || prefix === selected));
  for (const id of ["connect", "mapping", "chords", "code", "prefix", "inherit", "clear-prefix"])
    el(id).disabled = busy;
  for (const id of ["reset", "refresh"]) el(id).disabled = busy || !data;
  for (const [id, on] of [
    ["mapping", !fn],
    ["chords", fn],
  ]) {
    el(id).classList.toggle("selected", on);
    el(id).setAttribute("aria-pressed", String(on));
  }
  const code = data
    ? config.layer === null
      ? inheritance
      : valueAt(config.layer, selected)
    : fn
      ? (factoryFnValues.get(selected.ref) ?? inheritance)
      : 0;
  el("code").querySelector("[data-extra]")?.remove();
  if (![...el("code").options].some((o) => Number(o.value) === code)) {
    const opt = new Option(describe(code), String(code));
    opt.dataset.extra = "1";
    el("code").add(opt);
  }
  el("code").value = String(code);
}
function forget() {
  data = null;
  board = null;
  hid = null;
  draw();
}
async function run(job) {
  if (busy) return;
  busy = true;
  // Capture editor values before callers enter this operation; drawing restores device state.
  info("");
  draw();
  try {
    await job();
  } catch (e) {
    if (hid?.closed) forget();
    info(e.name === "NotFoundError" ? "已取消选择设备。" : e.message, true);
  } finally {
    busy = false;
    draw();
  }
}
el("connect").onclick = () =>
  run(async () => {
    if (hid) {
      await hid.close();
      forget();
      return;
    }
    if (!navigator.hid) throw new Error("请使用 Windows 版 Microsoft Edge 或 Google Chrome。");
    const [device] = await navigator.hid.requestDevice({ filters: [deviceFilter] });
    if (!device) return;
    if (
      !device.collections.some(
        (c) => c.usagePage === deviceFilter.usagePage && c.usage === deviceFilter.usage,
      )
    )
      throw new Error("所选 HID 接口不匹配。");
    await device.open();
    hid = new RawHID(device);
    board = new Keyboard(hid);
    try {
      data = await board.connect();
      info("已从键盘读取当前配置。");
    } catch (e) {
      await hid?.close();
      forget();
      throw e;
    }
  });
navigator.hid?.addEventListener("disconnect", (e) => {
  if (hid?.device === e.device) {
    hid.close();
    forget();
    info("键盘已拔出。");
  }
});
el("refresh").onclick = () =>
  run(async () => {
    data = await board.read();
    info("已重新读取键盘。");
  });
for (const [id, name] of [
  ["mapping", "single"],
  ["chords", "fn"],
]) {
  el(id).onclick = () => {
    mode = name;
    info("");
    draw();
  };
}
el("prefix").onchange = () => {
  prefix = keys.find((k) => k.ref === el("prefix").value);
  info("");
  draw();
};
el("inherit").onclick = () => {
  el("code").value = String(inheritance);
};
el("save").onclick = () => {
  const code = Number(el("code").value);
  return run(async () => {
    if (mode === "fn") {
      data = await saveBinding(board, keys, prefix, selected, code);
    } else {
      await board.setKey(0, selected.row, selected.col, code);
      data = await board.read();
    }
    info("已写入键盘并读回核对。");
  });
};
el("clear-prefix").onclick = () =>
  run(async () => {
    if (!confirm("清除 " + prefix.legend + " 的自定义前缀并恢复它的单点键值？")) return;
    data = await clearPrefix(board, keys, prefix);
    prefix = factoryFn;
    el("prefix").value = prefix.ref;
    info("已清除自定义前缀。");
  });
el("reset").onclick = () =>
  run(async () => {
    if (!confirm("恢复出厂单键和 Fn 组合？四层自定义映射将被覆盖。")) return;
    data = await board.reset();
    prefix = factoryFn;
    el("prefix").value = prefix.ref;
    info("已恢复并重新读取出厂键位。");
  });
el("exit").onclick = async () => {
  if (busy) return;
  await hid?.close();
  await fetch("/exit", { method: "POST" });
  window.close();
};
draw();
