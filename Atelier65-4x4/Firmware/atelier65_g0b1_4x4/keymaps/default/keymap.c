// SPDX-License-Identifier: GPL-2.0-or-later

#include QMK_KEYBOARD_H
#include "usb_device_state.h"

_Static_assert(STM32_USBSEL == STM32_USBSEL_HSI48 && STM32_HSI48_ENABLED, "USB full speed requires HSI48");

enum layers {
    BASE_LAYER,
    FN_LAYER,
};

enum custom_keycodes {
    BACKLIGHT_TOGGLE = QK_KB_0,
};

static bool backlight_enabled;

const uint16_t PROGMEM keymaps[][MATRIX_ROWS][MATRIX_COLS] = {
    [BASE_LAYER] = LAYOUT_ortho_4x4(
        KC_1, KC_2, KC_3, KC_4,
        KC_Q, KC_W, KC_E, KC_R,
        KC_A, KC_S, KC_D, KC_F,
        KC_Z, KC_X, KC_C, LT(FN_LAYER, KC_V)
    ),
    [FN_LAYER] = LAYOUT_ortho_4x4(
        BACKLIGHT_TOGGLE, _______, _______, _______,
        _______, _______, _______, _______,
        _______, _______, _______, _______,
        _______, _______, _______, _______
    ),
};

static void update_backlight(usb_configure_state_t state) {
    gpio_write_pin(BACKLIGHT_ENABLE_PIN, backlight_enabled && state == USB_DEVICE_STATE_CONFIGURED);
}

void keyboard_pre_init_user(void) {
    // RM0444 §6: discipline the crystal-less 48 MHz clock from 1 kHz USB SOF.
    RCC->APBENR1 |= RCC_APBENR1_CRSEN;
    (void)RCC->APBENR1;
    CRS->CFGR = CRS_CFGR_SYNCSRC_1 | (34U << CRS_CFGR_FELIM_Pos) | (48000U - 1U);
    CRS->CR |= CRS_CR_AUTOTRIMEN | CRS_CR_CEN;

    gpio_write_pin_low(BACKLIGHT_ENABLE_PIN);
    gpio_set_pin_output(BACKLIGHT_ENABLE_PIN);
}

void suspend_power_down_user(void) {
    // ChibiOS may enter its suspend loop before dispatching the USB notification.
    gpio_write_pin_low(BACKLIGHT_ENABLE_PIN);
}

bool process_record_user(uint16_t keycode, keyrecord_t *record) {
    if (keycode != BACKLIGHT_TOGGLE) {
        return true;
    }
    if (record->event.pressed && usb_device_state_get_configure_state() == USB_DEVICE_STATE_CONFIGURED) {
        backlight_enabled = !backlight_enabled;
        update_backlight(USB_DEVICE_STATE_CONFIGURED);
    }
    return false;
}

void notify_usb_device_state_change_user(struct usb_device_state state) {
    update_backlight(state.configure_state);
}
