# Atelier65 70-key: rebuild the eastern top-layer backlight rail
Engineering source checkpoint. Apply after the same-layer backlight junction patch.
 
- Before board SHA-256: `c5598af02ff8ccb4b33adfc842d07fe7a2afd45753cbb658a5524f54f4ebf2d8`; after: `d49ed2936b40b7b7a603b0d0fc7ed5f2efb70877426a56d130062c280072aec0`.
- Replaced the eastern F.Cu switched backlight zigzag between X155.7165 and X249.65 with a straight 93.93 mm × 0.65 mm rail and perpendicular taps; 56 → 34 segments in this region. Existing terminal/continuation contacts retained and branch widths at those anchors unchanged. No new vias or new layer transitions. Left-side trials had no equally clean uninterrupted corridor under the same geometry constraints and were not merged.
- KiCad: zero errors, zero unconnected, no parity differences; 207 unchanged warnings. Four-layer Gerber/Excellon + IPC readback: 178 named nets, no opens or shorts. All 332 footprints, the four-layer 0.80 mm stack and all 382 vias unchanged. USB copper and 3,387 reference-plane samples unchanged.
- Comparative trace-resistance model (constant copper, assumed via resistance, spread 144 mA evenly over 71 switched loads) predicted worst point 29.32 → 27.51 mV drop on the copper; this is a design comparison only, not thermal performance, current qualification or measured voltage.
