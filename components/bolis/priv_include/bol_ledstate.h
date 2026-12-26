/*
 * SPDX-FileCopyrightText: 2026 Fortunelabs
 *
 * SPDX-License-Identifier: Apache-2.0
 */

/**
 * @file bol_ledstate.h
 * @brief The state that the LED of a node shows, and the blink pattern of each
 *        state (decision record 2026-12-26-the-state-of-a-node-on-its-led.md).
 *
 * This module holds no driver and reads no clock. The caller passes the time,
 * so the tests run on the host.
 */

#ifndef BOL_LEDSTATE_H
#define BOL_LEDSTATE_H

#include <stdbool.h>
#include <stdint.h>

#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

/** @brief The milliseconds that the pattern of a pass stays after the pass ends. [proposal] */
#define BOL_LEDSTATE_HOLD_MS 2000U

/**
 * @brief The milliseconds after which the LED no longer shows an armed receiver. [proposal]
 *
 * The timeout changes the LED alone. The receiver stays armed.
 */
#define BOL_LEDSTATE_RECEIVER_LIMIT_MS 60000U

/** @brief The state that the LED shows. */
typedef enum {
    BOL_LED_STATE_DARK = 0,  /*!< The node has not finished its start. */
    BOL_LED_STATE_READY,     /*!< The node waits for the host. */
    BOL_LED_STATE_SENDER,    /*!< The node sends the frames of a pass. */
    BOL_LED_STATE_RECEIVER,  /*!< The node counts the frames of a pass. */
    BOL_LED_STATE_ERROR      /*!< The start of the node failed, or a pass failed. */
} bol_led_state_t;

/** @brief An event of the node that can change the state. */
typedef enum {
    BOL_LED_EVENT_STARTED = 0,     /*!< bol_start succeeded. */
    BOL_LED_EVENT_START_FAILED,    /*!< bol_start failed. */
    BOL_LED_EVENT_CELL_APPLIED,    /*!< A cell command succeeded. */
    BOL_LED_EVENT_SENDER_BEGAN,    /*!< A sender is about to send the first frame of a pass. */
    BOL_LED_EVENT_RECEIVER_BEGAN,  /*!< A receiver armed for a pass. */
    BOL_LED_EVENT_PASS_ENDED,      /*!< A pass reached its end. */
    BOL_LED_EVENT_PASS_FAILED      /*!< A pass failed after the node accepted it. */
} bol_led_event_t;

/** @brief The color of an addressable LED. Each member holds 0 to 255. */
typedef struct {
    uint8_t red;    /*!< The red level. */
    uint8_t green;  /*!< The green level. */
    uint8_t blue;   /*!< The blue level. */
} bol_led_color_t;

/** @brief The output of a pattern at one moment. */
typedef struct {
    bool is_lit;            /*!< Whether the LED is on. */
    uint32_t remaining_ms;  /*!< The milliseconds until the output changes, 1 or more. */
    bol_led_color_t color;  /*!< The color of the state. All members hold 0 when the LED is off. */
} bol_led_step_t;

/** @brief What the module remembers between two events. */
typedef struct {
    bool has_started;      /*!< Whether bol_start succeeded. */
    bool has_error;        /*!< Whether an error holds. */
    bool is_in_pass;       /*!< Whether the pass still runs. */
    bol_led_state_t pass;  /*!< The state of the pass, or dark when no pass holds. */
    uint32_t pass_ms;      /*!< The time at which the pass began or ended, in milliseconds. */
} bol_ledstate_t;

/**
 * @brief Clears the memory, so the LED is dark until the start of the node ends.
 *
 * @param[out] tracker  The memory to clear. A NULL pointer changes nothing.
 */
void bol_ledstate_reset(bol_ledstate_t *tracker);

/**
 * @brief Applies one event.
 *
 * A failed start after a successful one changes nothing, because the first
 * start still holds. The end of a pass that already left the LED changes
 * nothing.
 *
 * @param[in,out] tracker  The memory. A NULL pointer changes nothing.
 * @param[in]     event    The event.
 * @param[in]     now_ms   The time of the event, in milliseconds.
 */
void bol_ledstate_apply(bol_ledstate_t *tracker, bol_led_event_t event, uint32_t now_ms);

/**
 * @brief Returns the state to show, and forgets a pass whose time has passed.
 *
 * The function forgets the pass rather than comparing it again later, so a
 * millisecond counter that wraps does not show an old pass.
 *
 * @param[in,out] tracker  The memory. A NULL pointer returns the dark state.
 * @param[in]     now_ms   The present time, in milliseconds. It is not before
 *                         the time of the last event.
 *
 * @return The state to show.
 */
bol_led_state_t bol_ledstate_update(bol_ledstate_t *tracker, uint32_t now_ms);

/**
 * @brief States the output of the pattern of one state.
 *
 * @param[in]  state       The state to show.
 * @param[in]  elapsed_ms  The milliseconds since the pattern began.
 * @param[out] out_step    The output at that moment.
 *
 * @retval ESP_OK               out_step holds the output.
 * @retval ESP_ERR_INVALID_ARG  The pointer is NULL, or the state is unknown.
 */
esp_err_t bol_ledstate_step(bol_led_state_t state, uint32_t elapsed_ms, bol_led_step_t *out_step);

#ifdef __cplusplus
}
#endif

#endif /* BOL_LEDSTATE_H */
