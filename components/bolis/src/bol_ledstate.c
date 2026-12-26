/*
 * SPDX-FileCopyrightText: 2026 Fortunelabs
 *
 * SPDX-License-Identifier: Apache-2.0
 */

/**
 * @file bol_ledstate.c
 * @brief The state that the LED of a node shows, and the blink pattern of each
 *        state (decision record 2026-12-26-the-state-of-a-node-on-its-led.md).
 */

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "esp_err.h"

#include "bol_ledstate.h"

/** @brief The steps that the longest pattern holds. */
#define BOL_LEDSTATE_STEPS_MAX 4U

/** @brief The pattern of one state. The LED is on in step 0 and changes at each step. */
typedef struct {
    uint32_t step_ms[BOL_LEDSTATE_STEPS_MAX];  /*!< The length of each step. 0 marks an unused step. */
    bol_led_color_t color;                     /*!< The color of each lit step. */
} bol_ledstate_pattern_t;

/** @brief The milliseconds between two looks at a dark LED. */
#define BOL_LEDSTATE_DARK_MS 1000U

/**
 * @brief Returns the pattern of one state, or NULL for a state without one.
 */
static const bol_ledstate_pattern_t *bol_ledstate_pattern(bol_led_state_t state)
{
    static const bol_ledstate_pattern_t patterns[] = {
        // Ready: one short blink every 2 seconds.
        {.step_ms = {100U, 1900U, 0U, 0U}, .color = {.red = 0U, .green = 24U, .blue = 0U}},
        // Sender in a pass: one long blink, repeated.
        {.step_ms = {600U, 600U, 0U, 0U}, .color = {.red = 0U, .green = 0U, .blue = 24U}},
        // Receiver in a pass: one long blink and one short blink, repeated.
        {.step_ms = {600U, 200U, 100U, 600U}, .color = {.red = 20U, .green = 14U, .blue = 0U}},
        // Error: fast blinks without a pause.
        {.step_ms = {100U, 100U, 0U, 0U}, .color = {.red = 24U, .green = 0U, .blue = 0U}}
    };
    const bol_ledstate_pattern_t *pattern = NULL;

    switch (state) {
    case BOL_LED_STATE_READY:
        pattern = &patterns[0];
        break;
    case BOL_LED_STATE_SENDER:
        pattern = &patterns[1];
        break;
    case BOL_LED_STATE_RECEIVER:
        pattern = &patterns[2];
        break;
    case BOL_LED_STATE_ERROR:
        pattern = &patterns[3];
        break;
    case BOL_LED_STATE_DARK:
    default:
        // The dark state has no pattern, and neither has a value outside the type.
        pattern = NULL;
        break;
    }

    return pattern;
}

/**
 * @brief Forgets the pass, so the LED no longer shows it.
 */
static void bol_ledstate_forget_pass(bol_ledstate_t *tracker)
{
    tracker->is_in_pass = false;
    tracker->pass = BOL_LED_STATE_DARK;
}

/**
 * @brief Remembers a pass that began.
 */
static void bol_ledstate_begin_pass(bol_ledstate_t *tracker, bol_led_state_t pass, uint32_t now_ms)
{
    tracker->is_in_pass = true;
    tracker->pass = pass;
    tracker->pass_ms = now_ms;
}

void bol_ledstate_reset(bol_ledstate_t *tracker)
{
    if (tracker != NULL) {
        tracker->has_started = false;
        tracker->has_error = false;
        tracker->pass_ms = 0U;
        bol_ledstate_forget_pass(tracker);
    }
}

void bol_ledstate_apply(bol_ledstate_t *tracker, bol_led_event_t event, uint32_t now_ms)
{
    if (tracker != NULL) {
        switch (event) {
        case BOL_LED_EVENT_STARTED:
            tracker->has_started = true;
            tracker->has_error = false;
            break;
        case BOL_LED_EVENT_START_FAILED:
            // A second call of bol_start fails on a node that already runs, and
            // that failure leaves the node as it was.
            if (!tracker->has_started) {
                tracker->has_error = true;
            }
            break;
        case BOL_LED_EVENT_CELL_APPLIED:
            tracker->has_error = false;
            break;
        case BOL_LED_EVENT_SENDER_BEGAN:
            bol_ledstate_begin_pass(tracker, BOL_LED_STATE_SENDER, now_ms);
            break;
        case BOL_LED_EVENT_RECEIVER_BEGAN:
            bol_ledstate_begin_pass(tracker, BOL_LED_STATE_RECEIVER, now_ms);
            break;
        case BOL_LED_EVENT_PASS_ENDED:
            if (tracker->is_in_pass) {
                tracker->is_in_pass = false;
                tracker->pass_ms = now_ms;
            }
            break;
        case BOL_LED_EVENT_PASS_FAILED:
            bol_ledstate_forget_pass(tracker);
            tracker->has_error = true;
            break;
        default:
            // A value outside the type names no event.
            break;
        }
    }
}

bol_led_state_t bol_ledstate_update(bol_ledstate_t *tracker, uint32_t now_ms)
{
    bol_led_state_t state = BOL_LED_STATE_DARK;

    if (tracker != NULL) {
        // Both values are unsigned, so the difference states the elapsed time
        // even when the counter of the node wraps.
        const uint32_t elapsed_ms = now_ms - tracker->pass_ms;

        if (tracker->is_in_pass) {
            if ((tracker->pass == BOL_LED_STATE_RECEIVER)
                    && (elapsed_ms >= BOL_LEDSTATE_RECEIVER_LIMIT_MS)) {
                bol_ledstate_forget_pass(tracker);
            }
        } else if (elapsed_ms >= BOL_LEDSTATE_HOLD_MS) {
            bol_ledstate_forget_pass(tracker);
        } else {
            // The pattern of the pass stays until its hold ends.
        }

        if (tracker->has_error) {
            state = BOL_LED_STATE_ERROR;
        } else if (tracker->pass != BOL_LED_STATE_DARK) {
            state = tracker->pass;
        } else if (tracker->has_started) {
            state = BOL_LED_STATE_READY;
        } else {
            state = BOL_LED_STATE_DARK;
        }
    }

    return state;
}

esp_err_t bol_ledstate_step(bol_led_state_t state, uint32_t elapsed_ms, bol_led_step_t *out_step)
{
    esp_err_t ret = ESP_OK;
    const bol_ledstate_pattern_t *const pattern = bol_ledstate_pattern(state);

    if (out_step == NULL) {
        ret = ESP_ERR_INVALID_ARG;
    } else {
        out_step->is_lit = false;
        out_step->remaining_ms = BOL_LEDSTATE_DARK_MS;
        out_step->color.red = 0U;
        out_step->color.green = 0U;
        out_step->color.blue = 0U;

        if (pattern != NULL) {
            uint32_t cycle_ms = 0U;
            uint32_t position_ms;
            uint32_t index = 0U;

            for (uint32_t step = 0U; step < BOL_LEDSTATE_STEPS_MAX; step++) {
                cycle_ms += pattern->step_ms[step];
            }

            // Every pattern holds a lit step, so the cycle is above 0. The
            // position stays below the cycle, so the search ends inside the steps.
            position_ms = elapsed_ms % cycle_ms;

            while ((index < (BOL_LEDSTATE_STEPS_MAX - 1U)) && (position_ms >= pattern->step_ms[index])) {
                position_ms -= pattern->step_ms[index];
                index++;
            }

            out_step->is_lit = ((index % 2U) == 0U);
            out_step->remaining_ms = pattern->step_ms[index] - position_ms;

            if (out_step->is_lit) {
                out_step->color = pattern->color;
            }
        } else if (state != BOL_LED_STATE_DARK) {
            ret = ESP_ERR_INVALID_ARG;
        } else {
            // The dark state keeps the output that the lines above wrote.
        }
    }

    return ret;
}
