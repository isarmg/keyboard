// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#define VIAL_KEYBOARD_UID {0x6E, 0x7D, 0x5C, 0x23, 0xA1, 0x12, 0x9B, 0x42}
#define VIAL_UNLOCK_COMBO_ROWS {1, 2}
#define VIAL_UNLOCK_COMBO_COLS {0, 3}
#define DYNAMIC_KEYMAP_LAYER_COUNT 4
#define TAPPING_TERM 200
#define HOLD_ON_OTHER_KEY_PRESS
#define QUICK_TAP_TERM 0

// Vial uses three BUILD_ID bytes as the EEPROM schema marker. Pin the marker
// across reproducible builds and change it when the stored format changes.
#include "version.h"
#undef BUILD_ID
#define BUILD_ID 0x553402U
