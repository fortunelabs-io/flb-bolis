/*
 * SPDX-FileCopyrightText: 2026 Fortunelabs
 *
 * SPDX-License-Identifier: Apache-2.0
 */

/**
 * @file bol_led_addressable.c
 * @brief The driver of an addressable LED (decision record
 *        2026-12-26-the-state-of-a-node-on-its-led.md).
 *
 * The RMT peripheral produces the bit pattern, so the processor does not time
 * the bits.
 */

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include "driver/gpio.h"
#include "driver/rmt_encoder.h"
#include "driver/rmt_tx.h"
#include "esp_err.h"
#include "soc/soc_caps.h"

#include "bol_led.h"

/** @brief The resolution of the bit pattern in hertz. One tick takes 0.1 microseconds. */
#define BOL_LED_RESOLUTION_HZ 10000000U

/** @brief The short part of a bit, in ticks of 0.1 microseconds. */
#define BOL_LED_SHORT_TICKS 3U

/** @brief The long part of a bit, in ticks of 0.1 microseconds. */
#define BOL_LED_LONG_TICKS 9U

/** @brief The bytes that one LED takes. */
#define BOL_LED_BYTES 3U

/** @brief The milliseconds that one color may take. It takes about 0.03 milliseconds on the line. */
#define BOL_LED_WRITE_LIMIT_MS 100

/** @brief The RMT channel. Only the start function and the LED task touch it. */
static rmt_channel_handle_t s_channel = NULL;

/** @brief The encoder that turns a byte into the pattern of its bits. */
static rmt_encoder_handle_t s_encoder = NULL;

/**
 * @brief Holds the line low, so the LED takes the first bit as a first bit.
 *
 * A line that a pull-up held high gives the LED one extra bit at its first
 * fall, and the first color then arrives shifted by one bit. A bench trial
 * showed that color.
 */
static esp_err_t bol_led_hold_low(gpio_num_t pin)
{
    // This call also rejects a pin that takes an input alone, which
    // gpio_reset_pin accepts.
    esp_err_t ret = gpio_set_level(pin, 0U);

    if (ret == ESP_OK) {
        ret = gpio_reset_pin(pin);
    }
    if (ret == ESP_OK) {
        ret = gpio_set_pull_mode(pin, GPIO_FLOATING);
    }
    if (ret == ESP_OK) {
        ret = gpio_set_direction(pin, GPIO_MODE_OUTPUT);
    }

    return ret;
}

// cppcheck-suppress misra-c2012-8.7 ; another file calls this, and the addon reads one translation unit at a time
esp_err_t bol_led_addressable_write(const bol_led_color_t *color)
{
    static const rmt_transmit_config_t transmit_config = {.loop_count = 0};
    esp_err_t ret = ESP_OK;

    if (color == NULL) {
        ret = ESP_ERR_INVALID_ARG;
    } else if ((s_channel == NULL) || (s_encoder == NULL)) {
        ret = ESP_ERR_INVALID_STATE;
    } else {
        // The driver reads the bytes while it sends them, so they outlive this block.
        static uint8_t bytes[BOL_LED_BYTES];

        bytes[0] = color->green;
        bytes[1] = color->red;
        bytes[2] = color->blue;
        ret = rmt_transmit(s_channel, s_encoder, bytes, sizeof(bytes), &transmit_config);
    }

    if (ret == ESP_OK) {
        ret = rmt_tx_wait_all_done(s_channel, BOL_LED_WRITE_LIMIT_MS);
    }

    return ret;
}

// cppcheck-suppress misra-c2012-8.7 ; another file calls this, and the addon reads one translation unit at a time
esp_err_t bol_led_addressable_start(int32_t gpio, bool is_active_low)
{
    static const bol_led_color_t dark = {.red = 0U, .green = 0U, .blue = 0U};
    // cppcheck-suppress misra-c2012-10.5 ; the GPIO driver takes an enumeration, and Kconfig states a number
    const gpio_num_t pin = (gpio_num_t)gpio;
    esp_err_t ret = bol_led_hold_low(pin);

    (void)is_active_low;

    if (ret == ESP_OK) {
        const rmt_tx_channel_config_t channel_config = {
            .gpio_num = pin,
            .clk_src = RMT_CLK_SRC_DEFAULT,
            .resolution_hz = BOL_LED_RESOLUTION_HZ,
            .mem_block_symbols = SOC_RMT_MEM_WORDS_PER_CHANNEL,
            .trans_queue_depth = 1U
        };

        ret = rmt_new_tx_channel(&channel_config, &s_channel);
    }
    if (ret == ESP_OK) {
        const rmt_bytes_encoder_config_t encoder_config = {
            .bit0 = {
                .level0 = 1U, .duration0 = BOL_LED_SHORT_TICKS,
                .level1 = 0U, .duration1 = BOL_LED_LONG_TICKS
            },
            .bit1 = {
                .level0 = 1U, .duration0 = BOL_LED_LONG_TICKS,
                .level1 = 0U, .duration1 = BOL_LED_SHORT_TICKS
            },
            .flags.msb_first = 1U
        };

        ret = rmt_new_bytes_encoder(&encoder_config, &s_encoder);
    }
    if (ret == ESP_OK) {
        ret = rmt_enable(s_channel);
    }
    if (ret == ESP_OK) {
        // One tick of the scheduler is longer than the reset time of the LED.
        vTaskDelay(1U);
        ret = bol_led_addressable_write(&dark);
    }

    return ret;
}
