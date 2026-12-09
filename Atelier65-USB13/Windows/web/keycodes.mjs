const groups = new Map();
const names = new Map();
function add(group, code, label) {
  if (!groups.has(group)) groups.set(group, []);
  groups.get(group).push([code, label]);
  names.set(code, label);
}
for (let i = 0; i < 26; i++) add("字母", 4 + i, String.fromCharCode(65 + i));
[..."1234567890"].forEach((ch, i) => add("数字与符号", 30 + i, ch));
for (const [k, s] of Object.entries({
  40: "Enter",
  41: "Esc",
  42: "Backspace",
  43: "Tab",
  44: "Space",
  45: "-",
  46: "=",
  47: "[",
  48: "]",
  49: "\\",
  51: ";",
  52: "'",
  53: "`",
  54: ",",
  55: ".",
  56: "/",
  57: "Caps Lock",
  70: "Print Screen",
  71: "Scroll Lock",
  72: "Pause",
  73: "Insert",
  74: "Home",
  75: "PgUp",
  76: "Delete",
  77: "End",
  78: "PgDn",
  79: "→",
  80: "←",
  81: "↓",
  82: "↑",
  101: "Menu",
  224: "左 Ctrl",
  225: "左 Shift",
  226: "左 Alt",
  227: "左 Win",
  228: "右 Ctrl",
  229: "右 Shift",
  230: "右 Alt",
  231: "右 Win",
}))
  add("常用键", Number(k), s);
for (let i = 0; i < 24; i++) add("功能键", i < 12 ? 58 + i : 104 + i - 12, "F" + (i + 1));
for (const [k, s] of [
  [168, "静音"],
  [169, "提高音量"],
  [170, "降低音量"],
  [171, "下一首"],
  [172, "上一首"],
  [174, "播放 / 暂停"],
])
  add("多媒体", k, s);
[
  [0x53, "Num Lock"],
  [0x54, "小键盘 /"],
  [0x55, "小键盘 *"],
  [0x56, "小键盘 -"],
  [0x57, "小键盘 +"],
  [0x58, "小键盘 Enter"],
  ...[1, 2, 3, 4, 5, 6, 7, 8, 9].map((i) => [0x58 + i, "小键盘 " + i]),
  [0x62, "小键盘 0"],
  [0x63, "小键盘 ."],
  [0x67, "小键盘 ="],
].forEach(([k, v]) => add("小键盘", k, v));
add("键盘功能", 0, "禁用");
add("键盘功能", 1, "沿用单键");
for (let l = 0; l < 4; l++) {
  add("键盘功能", 0x5220 + l, "按住层 " + l);
  add("键盘功能", 0x5260 + l, "切换层 " + l);
}
add("键盘功能", 0x7e00, "背光开关");
export { groups };
export function codeName(code) {
  return names.get(code) ?? "0x" + code.toString(16).toUpperCase().padStart(4, "0");
}
