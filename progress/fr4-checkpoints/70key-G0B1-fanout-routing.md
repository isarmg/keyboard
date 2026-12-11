# 70-key matrix: controller and switch-area routing review

Engineering source checkpoint. Apply the accompanying patch after `70key-G0B1-plane-and-route-audit.patch.gz`. It does not replace released production files.

- Base board SHA-256: `1526356657bc54869555638e1573392a0d5dfebbda86da3b2af34c0e9c43dc66`. Result: `994189dc6b67356601b07cb809d3d434d012067e1afa27728c22e167ab8a5502`.
- Reworked 14 routing stretches in the controller box and 39 around the switch array. Moved elbows toward continuous straight and 45-degree routes where clearance allowed. 2,550 → 2,492 straight segments. Existing vias, switch positions, outline, stack, signal widths, backlight power traces and sampled USB return copper are unchanged. The acute junction count did not change; these are routing improvements, not a complete reroute.
- KiCad: 0 errors, 0 unconnected, 0 schematic parity differences, same 207 warnings. Gerber/Excellon against IPC-D-356: 178 named nets, no shorts or opens. Board photos, electrical tests and factory approval are not covered.
