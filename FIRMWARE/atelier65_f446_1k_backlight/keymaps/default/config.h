// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#define VIAL_KEYBOARD_UID {0x6A, 0x7C, 0x4B, 0x8C, 0x98, 0xFD, 0xA1, 0xFD}
#define VIAL_UNLOCK_COMBO_ROWS {0, 4}
#define VIAL_UNLOCK_COMBO_COLS {0, 14}
#define DYNAMIC_KEYMAP_LAYER_COUNT 4
#define TAPPING_TERM 200
#define HOLD_ON_OTHER_KEY_PRESS
#define QUICK_TAP_TERM 0

// Vial uses three BUILD_ID bytes as the EEPROM schema marker. Pin the marker
// across reproducible builds and change it when the stored format changes.
#include "version.h"
#undef BUILD_ID
#define BUILD_ID 0x415402U
