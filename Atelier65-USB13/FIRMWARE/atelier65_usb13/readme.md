# Atelier65 USB13

STM32F446 test keyboard: 13 direct inputs, one left 3u spacebar and four configurable Vial layers. Fn + V toggles the white backlight. PC2 independently displays the host Caps Lock state. Use physical Esc + Backspace when Vial requests an unlock. SWD is the first-programming and recovery interface.

    qmk compile -kb atelier65_usb13 -km default
