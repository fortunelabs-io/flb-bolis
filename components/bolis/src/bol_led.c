/*
 * SPDX-FileCopyrightText: 2026 Fortunelabs
 *
 * SPDX-License-Identifier: Apache-2.0
 */

/**
 * @file bol_led.c
 * @brief The task that drives the LED of a node (decision record
 *        2026-12-26-the-state-of-a-node-on-its-led.md).
 *
 * The control task states an event, and this task alone writes to the LED. It
 * runs below the control task and the receive task, so a blink never delays a
 * frame of a pass.
 */

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include "esp_err.h"
#include "esp_log.h"
#include "esp_timer.h"

#include "bol_led.h"
#include "bol_ledstate.h"

/**
 * @brief The stack of the LED task in bytes.
 *
 * High-water mark from uxTaskGetStackHighWaterMark: 788 bytes unused
 * [measured], in a bench trial on 2026-12-26 on two ESP32-S3 nodes, chip
 * revision 2, on ESP-IDF v5.5.4. The task logged warnings during the trial.
 */
#define BOL_LED_STACK_BYTES 3072

/** @brief The priority of the LED task, above the idle task alone. */
#define BOL_LED_TASK_PRIORITY 1

static const char *const s_led_tag = "bolis";

/** @brief The LED that this node drives, or NULL. */
static const bol_led_port_t *s_port = NULL;

/** @brief The LED task, or NULL when no LED runs. */
static TaskHandle_t s_task = NULL;

/** @brief What the node told the LED. The control task and the LED task reach it. */
static bol_ledstate_t s_tracker;

/** @brief The lock that guards the tracker. */
// cppcheck-suppress misra-c2012-7.2 ; D-002, the initializer is an adopted macro
static portMUX_TYPE s_tracker_lock = portMUX_INITIALIZER_UNLOCKED;

/**
 * @brief Returns the millisecond counter of this node.
 */
static uint32_t bol_led_now_ms(void)
{
    // The quotient sits in its own object, so no composite expression takes a
    // cast to another type (MISRA Rule 10.8).
    const int64_t now_ms = esp_timer_get_time() / 1000;

    return (uint32_t)now_ms;
}

/**
 * @brief Shows the state of the node for the life of the node.
 */
static void bol_led_task(void *argument)
{
    bol_led_state_t shown = BOL_LED_STATE_DARK;
    uint32_t began_ms = 0U;
    bool is_lit = false;
    bool has_warned = false;

    (void)argument;

    for (;;) {
        bol_led_step_t step = {
            .is_lit = false, .remaining_ms = 0U, .color = {.red = 0U, .green = 0U, .blue = 0U}
        };
        bol_led_state_t state;
        TickType_t wait_ticks;
        uint32_t now_ms;
        esp_err_t ret = ESP_OK;
        bool has_changed;

        // The clock is read inside the lock, so no event carries a later time
        // than the one that this update uses.
        portENTER_CRITICAL(&s_tracker_lock);
        now_ms = bol_led_now_ms();
        state = bol_ledstate_update(&s_tracker, now_ms);
        portEXIT_CRITICAL(&s_tracker_lock);

        has_changed = (state != shown);
        if (has_changed) {
            shown = state;
            began_ms = now_ms;
        }

        ret = bol_ledstate_step(shown, now_ms - began_ms, &step);

        if ((ret == ESP_OK) && (has_changed || (step.is_lit != is_lit))) {
            ret = s_port->write(&step.color);
            is_lit = step.is_lit;
        }
        if ((ret != ESP_OK) && !has_warned) {
            // One warning is enough. A line for each blink would fill the serial
            // line that carries the control lines.
            ESP_LOGW(s_led_tag, "The LED did not take a color: %s", esp_err_to_name(ret));
            has_warned = true;
        }

        // A wait of 0 ticks would keep this task running, so it waits for 1 at least.
        wait_ticks = pdMS_TO_TICKS(step.remaining_ms);
        if (wait_ticks == 0U) {
            wait_ticks = 1U;
        }
        // The count of events does not matter, because the tracker holds them all.
        (void)ulTaskNotifyTake(pdTRUE, wait_ticks);
    }
}

// cppcheck-suppress misra-c2012-8.7 ; another file calls this, and the addon reads one translation unit at a time
void bol_led_start(const bol_led_port_t *port)
{
    if ((port != NULL) && (s_task == NULL)) {
        esp_err_t ret = port->start(port->gpio, port->is_active_low);

        if (ret == ESP_OK) {
            // The stack and the control block hold static storage duration, so
            // they outlive this function and stay available to the task.
            static StackType_t led_stack[BOL_LED_STACK_BYTES];
            static StaticTask_t led_task_block;

            s_port = port;
            bol_ledstate_reset(&s_tracker);
            s_task = xTaskCreateStatic(bol_led_task, "bol_led", BOL_LED_STACK_BYTES, NULL,
                                       BOL_LED_TASK_PRIORITY, led_stack, &led_task_block);

            if (s_task == NULL) {
                ret = ESP_ERR_NO_MEM;
            }
        }
        if (ret != ESP_OK) {
            ESP_LOGW(s_led_tag, "The LED did not start: %s. The node runs without it.",
                     esp_err_to_name(ret));
        }
    }
}

// cppcheck-suppress misra-c2012-8.7 ; another file calls this, and the addon reads one translation unit at a time
void bol_led_event(bol_led_event_t event)
{
    if (s_task != NULL) {
        portENTER_CRITICAL(&s_tracker_lock);
        bol_ledstate_apply(&s_tracker, event, bol_led_now_ms());
        portEXIT_CRITICAL(&s_tracker_lock);

        // The call returns pdPASS in every case.
        (void)xTaskNotifyGive(s_task);
    }
}
