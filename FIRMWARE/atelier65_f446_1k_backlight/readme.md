# Atelier 65 F446 1K Backlight

68-key wired prototype with individual switch inputs and single-color backlighting under all keys. Fn + L toggles the entire backlight. The backlight starts off at power-up, is off while USB is suspended, and restores its previous setting on resume. The PC2 Caps Lock indicator is independent.

```sh
qmk compile -kb atelier65_f446_1k_backlight -km default
```

Enter the factory DFU bootloader by holding BOOT0 high during reset. SWD is also available.
