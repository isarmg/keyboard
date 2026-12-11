# Atelier65 4×4 G0B1 engineering checkpoint

Separate prototype, not a fabrication package. The retained legacy KiCad project basename is for sheet/project compatibility only; the fitted controller is **STM32G0B1CEU6**, not F446. Use the dedicated 4×4 firmware source, not the full-board or F446 image.

- 16 switch centers, four Ø2.2 mm M2 clearance holes, connector location and exact prototype outline unchanged. Nominal outline 70.94 × 70.20 mm; four-layer 0.80 mm ordinary FR-4, Ø0.30 mm through vias. The CAD housing was not changed or requalified as an assembled fit in this checkpoint.
- Reused the full board J1 and USB signal copper. USB pair and 3,387 sampled reference-plane points match the full board. This is a geometry check, not an impedance or electrical qualification.
- 4×4 COL2ROW: PA0–PA3, PB9/PB0/PB1/PB2. The complete matrix netlist, individual diode polarity and the separate firmware agree.
- KiCad: 0 DRC errors, 0 missing connections, 0 schematic parity differences, 105 warnings; ERC 0. Gerber/drill plus IPC readback: 58 named nets, 483 mapped sites, 0 opens or shorts.
- This archive has source only. Still requires revised BOM and fab package, physical assembly/fit, soldering and USB, power and key tests. Do not use the old F446 or full-board fabrication package. 

Board SHA-256: `58c4b78f30333aab41fc0adfafeffe1ec9591d79c72df3050c569b75741d1c98`.
