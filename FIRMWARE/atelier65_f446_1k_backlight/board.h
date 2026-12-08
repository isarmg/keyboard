// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include_next <board.h>

#undef STM32_HSECLK
#define STM32_HSECLK 12000000U
#undef STM32_HSE_BYPASS

// PA9 is connected to the board's USB VBUS sense divider.
#undef BOARD_OTG_NOVBUSSENS
