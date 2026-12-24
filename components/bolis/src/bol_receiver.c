/*
 * SPDX-FileCopyrightText: 2026 Fortunelabs
 *
 * SPDX-License-Identifier: Apache-2.0
 */

/**
 * @file bol_receiver.c
 * @brief The receive callback, its queue, and the task that drains it
 *        (decision record 2026-11-13-the-receiving-loop-of-a-pass.md).
 *
 * The callback runs in the WiFi task. It checks the fill of a packet, places
 * the header, the length, the strength, and the result of that check in a
 * queue, and returns. The payload stays out of the queue (decision record
 * 2026-12-24-the-fill-and-the-length-of-a-received-packet.md).
 *
 * The task separates a frame of another run from a frame of this pass, runs
 * the checks that remain, and updates the counters. It runs below the WiFi
 * task, so a burst fills the queue rather than delaying the driver.
 */

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"

#include "esp_err.h"
#include "esp_log.h"
#include "esp_now.h"

#include "bol_receiver.h"
#include "bol_rxcheck.h"
#include "bol_rxstats.h"
#include "bol_stats.h"

/**
 * @brief The stack of the receive task, in bytes.
 *
 * The task keeps its counters in static storage, so the stack carries one
 * queue entry and the decode of one header. High-water mark from
 * uxTaskGetStackHighWaterMark: <pending, no run has measured it yet>.
 */
#define BOL_RECEIVER_STACK_BYTES 3072

/**
 * @brief The priority of the receive task.
 *
 * The task runs below the WiFi task, which thinkbook section 7 requires, so
 * a burst of frames fills the queue rather than delaying the driver.
 */
#define BOL_RECEIVER_TASK_PRIORITY 4

/** @brief The queue between the callback and the task. */
static QueueHandle_t s_queue = NULL;

/** @brief The counters of the pass. Only the receive task writes them. */
static bol_receiver_counters_t s_counters;

/**
 * @brief The packets that the callback could not place on the queue.
 *
 * The callback runs in the WiFi task and the drain runs in the receive task,
 * so the two reach this counter inside a critical section. The coding
 * standard allows a queue or a critical section and nothing else.
 */
static uint32_t s_dropped_packets = 0U;

/** @brief The lock that guards the dropped counter. */
// cppcheck-suppress misra-c2012-7.2 ; D-002, the initializer is an adopted macro
static portMUX_TYPE s_dropped_lock = portMUX_INITIALIZER_UNLOCKED;

/** @brief The pass that the receiver counts frames of. */
static bol_rx_pass_t s_pass;

/** @brief Whether a pass is armed. */
static bool s_is_armed = false;

/**
 * @brief Captures one received packet and places it in the queue, from the WiFi task.
 *
 * The capture checks the fill, because this callback alone sees the bytes that
 * arrived. A packet shorter than a header reaches the queue too, and the task
 * counts it as a foreign packet. A queue that is full raises the dropped
 * counter, which states that the node did not keep up.
 */
static void bol_receiver_on_receive(const esp_now_recv_info_t *info,
                                    const uint8_t *data, int data_len)
{
    if ((info != NULL) && (data != NULL) && (s_queue != NULL)) {
        const int8_t rssi_dbm = (info->rx_ctrl != NULL) ? info->rx_ctrl->rssi : 0;
        bol_rx_packet_t packet;

        bol_rxcheck_capture(data, data_len, rssi_dbm, &packet);

        // The callback runs in the WiFi task, so it never blocks that task on
        // a queue that a burst filled. It waits for no tick and counts instead.
        if (xQueueSend(s_queue, &packet, 0) != pdTRUE) {
            portENTER_CRITICAL(&s_dropped_lock);
            s_dropped_packets++;
            portEXIT_CRITICAL(&s_dropped_lock);
        }
    }
}

/**
 * @brief Drains the queue for the life of the node.
 */
static void bol_receiver_task(void *argument)
{
    (void)argument;

    for (;;) {
        bol_rx_packet_t packet;

        if (xQueueReceive(s_queue, &packet, portMAX_DELAY) == pdTRUE) {
            if (s_is_armed) {
                bol_rxcheck_count(&packet, &s_pass, &s_counters);
            }
        }
    }
}

// cppcheck-suppress misra-c2012-8.7 ; another file calls this, and the addon reads one translation unit at a time
esp_err_t bol_receiver_start(void)
{
    esp_err_t ret = ESP_OK;

    if (s_queue != NULL) {
        ret = ESP_ERR_INVALID_STATE;
    } else {
        // The storage and the control block hold static storage duration, so they
        // outlive this function and stay available for the life of the node.
        static uint8_t queue_storage[BOL_RECEIVER_QUEUE_ENTRIES * sizeof(bol_rx_packet_t)];
        static StaticQueue_t queue_block;

        s_queue = xQueueCreateStatic(BOL_RECEIVER_QUEUE_ENTRIES,
                                     sizeof(bol_rx_packet_t),
                                     queue_storage, &queue_block);
        if (s_queue == NULL) {
            ret = ESP_ERR_NO_MEM;
        }
    }

    if (ret == ESP_OK) {
        bol_rxstats_reset(&s_counters, 1U);
        portENTER_CRITICAL(&s_dropped_lock);
        s_dropped_packets = 0U;
        portEXIT_CRITICAL(&s_dropped_lock);
        ret = esp_now_register_recv_cb(bol_receiver_on_receive);
    }

    if (ret == ESP_OK) {
        // The stack and the control block hold static storage duration, so they
        // outlive this function and stay available for the life of the node.
        static StackType_t receiver_stack[BOL_RECEIVER_STACK_BYTES];
        static StaticTask_t receiver_task_block;
        const TaskHandle_t handle = xTaskCreateStatic(bol_receiver_task, "bol_receiver",
                                                      BOL_RECEIVER_STACK_BYTES, NULL,
                                                      BOL_RECEIVER_TASK_PRIORITY,
                                                      receiver_stack,
                                                      &receiver_task_block);

        if (handle == NULL) {
            ret = ESP_ERR_NO_MEM;
        }
    }

    if (ret == ESP_OK) {
        static const char *const receiver_tag = "bolis";

        ESP_LOGI(receiver_tag, "The receive task drains a queue of %u entries.",
                 (unsigned int)BOL_RECEIVER_QUEUE_ENTRIES);
    }

    return ret;
}

// cppcheck-suppress misra-c2012-8.7 ; another file calls this, and the addon reads one translation unit at a time
esp_err_t bol_receiver_arm(const bol_rx_pass_t *pass)
{
    esp_err_t ret = ESP_OK;
    uint32_t packets_per_message = 0U;

    if (pass != NULL) {
        packets_per_message = bol_stats_packets_per_message(pass->payload_bytes,
                                                            pass->payload_limit_bytes);
    }

    if (packets_per_message == 0U) {
        ret = ESP_ERR_INVALID_ARG;
    } else {
        s_is_armed = false;
        bol_rxstats_reset(&s_counters, packets_per_message);
        portENTER_CRITICAL(&s_dropped_lock);
        s_dropped_packets = 0U;
        portEXIT_CRITICAL(&s_dropped_lock);
        s_pass = *pass;
        s_is_armed = true;
    }

    return ret;
}

// cppcheck-suppress misra-c2012-8.7 ; another file calls this, and the addon reads one translation unit at a time
esp_err_t bol_receiver_finish(uint32_t positions)
{
    esp_err_t ret = ESP_OK;

    if (!s_is_armed) {
        ret = ESP_ERR_INVALID_STATE;
    } else {
        s_is_armed = false;
        bol_rxstats_finish(&s_counters, positions);
    }

    return ret;
}

// cppcheck-suppress misra-c2012-8.7 ; another file calls this, and the addon reads one translation unit at a time
esp_err_t bol_receiver_counters(bol_receiver_counters_t *out_counters)
{
    esp_err_t ret = ESP_OK;

    if (out_counters == NULL) {
        ret = ESP_ERR_INVALID_ARG;
    } else {
        uint32_t dropped;

        portENTER_CRITICAL(&s_dropped_lock);
        dropped = s_dropped_packets;
        portEXIT_CRITICAL(&s_dropped_lock);

        *out_counters = s_counters;
        out_counters->dropped_packets = dropped;
    }

    return ret;
}
