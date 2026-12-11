# Atelier65 70-key: same-layer backlight junctions
Engineering source checkpoint; not a fabrication package. Apply this native PCB delta after the controller fan-out patch.
 
- Before board SHA-256: `994189dc6b67356601b07cb809d3d434d012067e1afa27728c22e167ab8a5502`; after: `c5598af02ff8ccb4b33adfc842d07fe7a2afd45753cbb658a5524f54f4ebf2d8`.
- Rebuilt seven acute switched backlight power junctions (six F.Cu, one In2.Cu) into perpendicular branches or smooth bends. Other-layer traces were not treated as obstacles; holes and pad clearances remained in effect. The modified legs retain their widths, existing vias and layers. Removed 58 copper segments under same-net copper overlap; 51 fewer trace objects net.
- KiCad: no rule errors, no unconnected, no schematic parity differences, same 207 warnings. Gerber and Excellon readback compared to IPC-D-356: 178 named nets, zero opens and shorts. All 332 footprints, pads, outline, four-layer 0.8 mm stack and 382 standard through vias unchanged. USB differential geometry and 3,387 return-plane samples unchanged. This does not certify real-world current or thermal behavior.
