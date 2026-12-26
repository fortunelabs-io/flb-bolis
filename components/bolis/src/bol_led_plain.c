/*
 * SPDX-FileCopyrightText: 2026 Fortunelabs
 *
 * SPDX-License-Identifier: Apache-2.0
 */

/**
 * @file bol_led_plain.c
 * @brief The driver of a plain LED (decision record
 *        2026-12-26-the-state-of-a-node-on-its-led.md).
 */

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "driver/gpio.h"
#include "esp_err.h"

#include "bol_led.h"

/** @brief The pin of the LED. Only the start function and the LED task touch it. */
static gpio_num_t s_pin = GPIO_NUM_NC;

/** @brief Whether a low level turns the LED on. */
static bool s_is_active_low = false;

// cppcheck-suppress misra-c2012-8.7 ; another file calls this, and the addon reads one translation unit at a time
esp_err_t bol_led_plain_write(const bol_led_color_t *color)
{
    esp_err_t ret = ESP_OK;

    if (color == NULL) {
        ret = ESP_ERR_INVALID_ARG;
    } else {
        const bool is_lit = (color->red > 0U) || (color->green > 0U) || (color->blue > 0U);

        ret = gpio_set_level(s_pin, (is_lit != s_is_active_low) ? 1U : 0U);
    }

    return ret;
}

// cppcheck-suppress misra-c2012-8.7 ; another file calls this, and the addon reads one translation unit at a time
esp_err_t bol_led_plain_start(int32_t gpio, bool is_active_low)
{
    static const bol_led_color_t dark = {.red = 0U, .green = 0U, .blue = 0U};
    esp_err_t ret;

    // cppcheck-suppress misra-c2012-10.5 ; the GPIO driver takes an enumeration, and Kconfig states a number
    s_pin = (gpio_num_t)gpio;
    s_is_active_low = is_active_low;

    // The level comes before the direction, so the LED does not flash. This call
    // also rejects a pin that takes an input alone, which gpio_reset_pin accepts.
    ret = bol_led_plain_write(&dark);

    if (ret == ESP_OK) {
        ret = gpio_reset_pin(s_pin);
    }
    if (ret == ESP_OK) {
        ret = gpio_set_direction(s_pin, GPIO_MODE_OUTPUT);
    }

    return ret;
}
