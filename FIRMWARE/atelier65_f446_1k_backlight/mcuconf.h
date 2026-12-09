// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include_next <mcuconf.h>

// 12 MHz / 6 repeats the generic board's 2 MHz PLL reference.
#undef STM32_PLLM_VALUE
#define STM32_PLLM_VALUE 6
#undef STM32_PLLSAIM_VALUE
#define STM32_PLLSAIM_VALUE 6

// The main PLL runs the core at 90 MHz. USB uses the independent PLLSAI.
#undef STM32_PLLN_VALUE
#define STM32_PLLN_VALUE 90
