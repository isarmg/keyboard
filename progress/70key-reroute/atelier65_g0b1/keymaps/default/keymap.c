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
    [BASE_LAYER] = LAYOUT_ortho_70_ansi(
        KC_ESC,  KC_1,    KC_2,    KC_3,    KC_4,    KC_5,    KC_6,    KC_7,    KC_8,    KC_9,    KC_0,    KC_MINS, KC_EQL,  KC_BSPC,
        KC_TAB,  KC_Q,    KC_W,    KC_E,    KC_R,    KC_T,    KC_Y,    KC_U,    KC_I,    KC_O,    KC_P,    KC_LBRC, KC_RBRC, KC_BSLS,
        KC_CAPS, KC_A,    KC_S,    KC_D,    KC_F,    KC_G,    KC_H,    KC_J,    KC_K,    KC_L,    KC_SCLN, KC_QUOT, KC_GRV,  KC_ENT,
        KC_LSFT, KC_Z,    KC_X,    KC_C,    KC_V,    KC_B,    KC_N,    KC_M,    KC_COMM, KC_DOT,  KC_SLSH, KC_RSFT, KC_UP,   KC_DEL,
        KC_LCTL, MO(FN_LAYER), KC_LGUI, KC_LALT, KC_SPC,  KC_PGUP, KC_PGDN, KC_HOME, KC_END, KC_RALT, KC_RCTL, KC_LEFT, KC_DOWN, KC_RGHT
    ),
    [FN_LAYER] = LAYOUT_ortho_70_ansi(
        _______, KC_F1,   KC_F2,   KC_F3,   KC_F4,   KC_F5,   KC_F6,   KC_F7,   KC_F8,   KC_F9,   KC_F10,  KC_F11,  KC_F12,  _______,
        _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______,
        _______, _______, _______, _______, _______, _______, _______, _______, _______, BACKLIGHT_TOGGLE, _______, _______, _______, _______,
        _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______,
        _______, _______, _______, _______, _______, _______, _______, KC_PSCR, KC_INS, _______, _______, _______, _______, _______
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
