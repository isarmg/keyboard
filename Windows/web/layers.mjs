import { mapIndex } from "./protocol.mjs";

export const inheritance = 1;
export function prefixLayer(code) {
  if (code > 0x5220 && code <= 0x5223) return code - 0x5220; // MO(n)
  if ((code & 0xf000) === 0x4000) {
    const layer = (code >> 8) & 15; // LT(n, tap)
    if (layer >= 1 && layer <= 3) return layer;
  }
  return 0;
}

function referencesLayer(code, layer) {
  if ((code & 0xf000) === 0x4000) return ((code >> 8) & 15) === layer;
  if (code >= 0x5000 && code <= 0x51ff) return ((code >> 5) & 15) === layer;
  // TO, MO, DF, TG, OSL, TT and PDF select a layer. OSM selects modifiers.
  return code >= 0x5200 && code <= 0x52ff && (code & 0xffe0) !== 0x52a0 && (code & 31) === layer;
}

// A prefix created from a regular key keeps its tap action. Empty layers are
// selected only when both their maps and the references to them are unused.
export function planPrefix(map, keys, prefix) {
  const base = map[mapIndex(0, prefix)];
  const existing = prefixLayer(base);
  if (existing) return { layer: existing, binding: base, fresh: false };
  for (let layer = 1; layer <= 3; layer++) {
    if (
      map.some((code) => referencesLayer(code, layer)) ||
      keys.some((key) => map[mapIndex(layer, key)] !== inheritance)
    )
      continue;
    if (base > 0xff)
      throw new Error("这颗键已有特殊动作。先在「单键」中给它设置普通键值，再设为前缀。");
    return {
      layer,
      binding: base > 1 ? 0x4000 + (layer << 8) + base : 0x5220 + layer,
      fresh: true,
    };
  }
  throw new Error("三个功能层均已使用。请选择已有的前缀，或先清除一组自定义前缀。");
}

export async function saveBinding(board, keys, prefix, target, output) {
  if (prefix.ref === target.ref) throw new Error("按住的键和随后按的键需要不同。");
  const state = await board.read();
  const plan = planPrefix(state.map, keys, prefix);
  if (plan.fresh && output === inheritance) return state;
  const before = state.map[mapIndex(plan.layer, target)];
  await board.setKey(plan.layer, target.row, target.col, output);
  if (plan.fresh) {
    try {
      await board.setKey(0, prefix.row, prefix.col, plan.binding);
    } catch (error) {
      // A response can be lost after the firmware completed the write.
      const now = await board.read().catch(() => null);
      if (
        now &&
        now.map[mapIndex(0, prefix)] !== plan.binding &&
        now.map[mapIndex(plan.layer, target)] === output
      ) {
        await board.setKey(plan.layer, target.row, target.col, before);
      }
      throw error;
    }
  }
  return board.read();
}

// Clear each mapping first and release its prefix last. An interruption leaves
// the remaining mappings reachable, so the user can resume after reconnecting.
export async function clearPrefix(board, keys, prefix) {
  const state = await board.read(),
    base = state.map[mapIndex(0, prefix)];
  const layer = prefixLayer(base);
  if (!layer || (base & 0xf000) !== 0x4000) throw new Error("只能清除保留单点键值的自定义前缀。");
  const prefixIndex = mapIndex(0, prefix);
  const shared = state.map.some(
    (code, index) => index !== prefixIndex && referencesLayer(code, layer),
  );
  if (!shared)
    for (const k of keys) {
      if (state.map[mapIndex(layer, k)] !== inheritance)
        await board.setKey(layer, k.row, k.col, inheritance);
    }
  await board.setKey(0, prefix.row, prefix.col, base & 255);
  return board.read();
}
