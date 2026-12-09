// SPDX-License-Identifier: GPL-2.0-or-later
#include QMK_KEYBOARD_H
#include "usb_device_state.h"

_Static_assert(STM32_HCLK == 90000000U, "USB13 power budget assumes 90 MHz HCLK");
_Static_assert(STM32_PLL48CLK == 48000000U, "USB full-speed timebase must be 48 MHz");

enum custom_keycodes { BACKLIGHT_TOGGLE = QK_KB_0 };
enum layers { BASE, FN };
static bool backlight_enabled;

const uint16_t PROGMEM keymaps[][MATRIX_ROWS][MATRIX_COLS] = {
    [BASE] = LAYOUT(
        KC_TAB, KC_LGUI, KC_LSFT, MO(FN), KC_CAPS,
        KC_V,   KC_ESC,  KC_ENT,  KC_1,   KC_C,
        KC_SPC,                  KC_DEL, KC_BSPC
    ),
    [FN] = LAYOUT(
        _______,          _______, _______, _______, _______,
        BACKLIGHT_TOGGLE, _______, _______, _______, _______,
        _______,                            _______, _______
    ),
};

static void update_backlight(usb_configure_state_t state) {
    gpio_write_pin(BACKLIGHT_ENABLE_PIN, backlight_enabled && state == USB_DEVICE_STATE_CONFIGURED);
}

void keyboard_pre_init_user(void) {
    gpio_write_pin_low(BACKLIGHT_ENABLE_PIN);
    gpio_set_pin_output(BACKLIGHT_ENABLE_PIN);
}

void suspend_power_down_user(void) {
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
