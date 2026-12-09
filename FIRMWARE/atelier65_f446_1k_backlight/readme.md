# Atelier 65 F446 1K Backlight

70-key Vial-compatible wired prototype with individual switch inputs and single-color backlighting under all keys. Fn + L toggles the entire backlight. The backlight starts off at power-up, is off while USB is suspended, and restores its previous setting on resume. The PC2 Caps Lock indicator is independent. Four programmable layers are stored in internal flash. Hold Fn then press 1 for F1. A normal key can tap its original keycode and hold a layer. Hold physical Esc and Right when Vial requests an unlock.

```sh
qmk compile -kb atelier65_f446_1k_backlight -km default
```

Enter the factory DFU bootloader by holding BOOT0 high during reset. SWD is also available.
