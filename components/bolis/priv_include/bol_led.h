/*
 * SPDX-FileCopyrightText: 2026 Fortunelabs
 *
 * SPDX-License-Identifier: Apache-2.0
 */

/**
 * @file bol_led.h
 * @brief The task that drives the LED of a node (decision record
 *        2026-12-26-the-state-of-a-node-on-its-led.md).
 */

#ifndef BOL_LED_H
#define BOL_LED_H

#include <stdbool.h>
#include <stdint.h>

#include "esp_err.h"

#include "bol_ledstate.h"

#ifdef __cplusplus
extern "C" {
#endif

/** @brief The LED that a build configures, and the driver of its type. */
typedef struct {
    /*! Prepares the pin and leaves the LED dark. Returns the code of the driver. */
    esp_err_t (*start)(int32_t gpio, bool is_active_low);
    /*! Shows a color. A color whose members all hold 0 turns the LED off. */
    esp_err_t (*write)(const bol_led_color_t *color);
    /*! The GPIO number of the LED. */
    int32_t gpio;
    /*! Whether a low level turns a plain LED on. An addressable LED ignores it. */
    bool is_active_low;
} bol_led_port_t;

/**
 * @brief Returns the LED that Kconfig states.
 *
 * @return The LED, or NULL when the build configures none.
 */
const bol_led_port_t *bol_led_port(void);

/**
 * @brief Starts the LED and its task.
 *
 * A NULL port starts nothing, so a build without an LED changes no pin. If the
 * driver does not start, the function logs a warning, and the node runs
 * without the LED. A second call changes nothing.
 *
 * @note Call only from a task, and before the radio starts.
 *
 * @param[in] port  The LED to drive, or NULL. The object outlives the call.
 */
void bol_led_start(const bol_led_port_t *port);

/**
 * @brief Tells the LED task about one event of the node.
 *
 * The function stores the event and wakes the LED task. It never writes to the
 * LED, and it changes nothing when no LED task runs.
 *
 * @note Call only from a task. Do not call between a send and its callback.
 *
 * @param[in] event  The event.
 */
void bol_led_event(bol_led_event_t event);

/**
 * @brief Prepares a plain LED on a GPIO and leaves it dark.
 *
 * @param[in] gpio           The GPIO number.
 * @param[in] is_active_low  Whether a low level turns the LED on.
 *
 * @retval ESP_OK               The pin drives the LED.
 * @retval ESP_ERR_INVALID_ARG  The GPIO cannot drive an output.
 * @retval Other                The code that the GPIO driver returned.
 */
esp_err_t bol_led_plain_start(int32_t gpio, bool is_active_low);

/**
 * @brief Turns a plain LED on for a color above 0, and off for no color.
 *
 * @param[in] color  The color to show.
 *
 * @retval ESP_OK               The pin holds the level.
 * @retval ESP_ERR_INVALID_ARG  The pointer is NULL.
 * @retval Other                The code that the GPIO driver returned.
 */
esp_err_t bol_led_plain_write(const bol_led_color_t *color);

/**
 * @brief Prepares an addressable LED on a GPIO and leaves it dark.
 *
 * @param[in] gpio           The GPIO number.
 * @param[in] is_active_low  Not used. An addressable LED takes a bit pattern.
 *
 * @retval ESP_OK               The driver holds the pin.
 * @retval ESP_ERR_INVALID_ARG  The GPIO cannot drive an output.
 * @retval Other                The code that the failing driver call returned.
 */
esp_err_t bol_led_addressable_start(int32_t gpio, bool is_active_low);

/**
 * @brief Sends a color to an addressable LED.
 *
 * The bytes leave in the order green, red, and blue.
 *
 * @param[in] color  The color to show.
 *
 * @retval ESP_OK                 The LED received the color.
 * @retval ESP_ERR_INVALID_ARG    The pointer is NULL.
 * @retval ESP_ERR_INVALID_STATE  The LED did not start.
 * @retval Other                  The code that the RMT driver returned.
 */
esp_err_t bol_led_addressable_write(const bol_led_color_t *color);

#ifdef __cplusplus
}
#endif

#endif /* BOL_LED_H */
