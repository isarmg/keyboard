# 4×4 G0B1 engineering checkpoint: assembly and manufacturing review

Apply the corresponding native PCB patch to the sample (not the 70-key board) from 22f836b. Source only, not an orderable fabrication revision.

- Exact parent PCB SHA-256: `58c4b78f30333aab41fc0adfafeffe1ec9591d79c72df3050c569b75741d1c98`. Result: `d39b58ae8f1873566cb085101fb080c26fceb12ad2e018933bbf98cc8d18b258`.
- Recentered Caps LED1 on the fixed upper-shell bore; moved D209, LED120 and R120 to clear the upper shell. Board outline, four M2 holes, all switch centers, board thickness, J1/USB copper and 3,387 USB ground witness points remain unchanged. Moved one inherited LED via out of paste. No changes to the firmware pin map.
- KiCad ERC 0; DRC 0 errors, 0 opens, 0 schematic parity differences, 111 warnings before any shop review. Gerber/drill vs IPC-D-356 has 58 named networks and no opens or shorts. New production-review BOM/CPL match this board; R5 is 6.8 kΩ, not the stale 4.7 kΩ purchase row.
- Assembly holds: two inherited vias still intersect exposed paste; J1 guide rings are 0.12 mm and require manufacturer/process confirmation; standard 0.80 mm FR-4 tolerance is not the fit acceptance window. The 14.2 mm backplate is unchanged; a Ø3.40 mm solder envelope at the closer pin protrudes 0.50 mm past the sidewall in the nominal CAD. Physical fit, USB, current and production approval remain unverified.
