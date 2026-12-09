VIA_ENABLE = yes
VIAL_ENABLE = yes
COMBO_ENABLE = no
QMK_SETTINGS = no
TAP_DANCE_ENABLE = no
KEY_OVERRIDE_ENABLE = no
LAYER_LOCK_ENABLE = no
CAPS_WORD_ENABLE = no
REPEAT_KEY_ENABLE = no
EEPROM_DRIVER = wear_leveling
WEAR_LEVELING_DRIVER = legacy

# Preserve the erased state of the EEPROM sector in the first-programming image.
override BIN = $(OBJCOPY) -O binary --gap-fill 0xff
