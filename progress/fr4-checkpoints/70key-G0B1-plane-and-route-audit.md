# 70-key G0B1 matrix: route and plane audit

Engineering source checkpoint only. Do not fabricate from this checkpoint or use the legacy production Gerbers. The 4×4 sample is unchanged.

Apply `70key-G0B1-plane-and-route-audit.patch.gz` after the row-trunks patch. Exact board SHA-256 before: `2aa585acdd533d19387f8abcba747338f1d7bc461e3641ddaba7cec118bb00e3`. After: `1526356657bc54869555638e1573392a0d5dfebbda86da3b2af34c0e9c43dc66`.

- Reviewed all four copper-layer renders. Rerouted 35 stretches of matrix rows/columns and switched LED supply copper with existing widths and clearance rules; 2,572 → 2,550 straight segments. Endpoint pairs with included angle under 65°: 102 → 93 (geometric screen, not a manufacturing rule, and not all acute junctions were removed).
- A test-only fill retaining disconnected polygons confirmed the largest missing B.Cu ground island was about 214 mm². Added five GND through stitches (Ø0.30 mm hole, Ø0.55 mm land) in the largest eligible pockets, tying them to the continuous In1.Cu ground. Restored five pockets; net bottom ground fill area increased from 13,618.65 to 13,977.54 mm². Island removal remains enabled.
- The large In2.Cu controller-area cavity involves the priority 3.3 V zone. It excludes the lower-priority ground fill even where separated 3.3 V islands are removed. Its zone outline and priority were not changed. Leave required drill, pad and signal keepouts clear.
- KiCad DRC: zero rules errors, zero unconnected, zero schematic parity differences; the same 207 warnings remain. Independent Gerber/drill + IPC readback: 178 named nets, no opens or shorts. Existing vias, all 332 footprint and pad geometries, board outline, and 0.80 mm four-layer stack unchanged. USB pair trace shapes and all 3,387 reference-plane witness samples unchanged.
- These are source/geometry checks only. No thermal, EMI, electrical or assembly test on hardware.
