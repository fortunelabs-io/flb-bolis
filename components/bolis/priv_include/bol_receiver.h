/*
 * SPDX-FileCopyrightText: 2026 Fortunelabs
 *
 * SPDX-License-Identifier: Apache-2.0
 */

/**
 * @file bol_receiver.h
 * @brief The receive callback, its queue, and the task that drains it
 *        (decision record 2026-11-13-the-receiving-loop-of-a-pass.md).
 *
 * The receive callback runs in the WiFi task. It checks the fill of a packet,
 * places the header, the length, the strength, and the result of that check
 * in a queue, and returns (decision record
 * 2026-12-24-the-fill-and-the-length-of-a-received-packet.md). A
 * lower-priority task checks the header and the length and updates the
 * counters.
 *
 * A packet that arrives when the queue is full raises `dropped_packets`.
 * That counter states that the node did not keep up, and the host reads it
 * apart from a frame that the link lost.
 */

#ifndef BOL_RECEIVER_H
#define BOL_RECEIVER_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "esp_err.h"

#include "bol_rxcheck.h"
#include "bol_rxstats.h"

#ifdef __cplusplus
extern "C" {
#endif

/** @brief The entries that the queue behind the callback holds. */
#define BOL_RECEIVER_QUEUE_ENTRIES 32U

/**
 * @brief Starts the receive callback and the task that drains its queue.
 *
 * @pre ESP-NOW is initialized.
 * @note Call once, from a task.
 *
 * @retval ESP_OK                 The callback and the task run.
 * @retval ESP_ERR_INVALID_STATE  The task already runs.
 * @retval ESP_ERR_NO_MEM         The task did not start.
 * @retval Other                  The code that the failing ESP-IDF call returned.
 */
esp_err_t bol_receiver_start(void);

/**
 * @brief Arms the receiver for one pass and clears its counters.
 *
 * A packet of another run, another cell, or another pass counts as a
 * foreign packet, so the receiver takes all three before the first frame
 * arrives. The frame budget and the payload state the messages and the frame
 * sizes that an intact packet of the pass can hold.
 *
 * @param[in] pass  The pass that follows. The receiver keeps a copy.
 *
 * @retval ESP_OK               The receiver counts the frames of that pass.
 * @retval ESP_ERR_INVALID_ARG  The pointer is NULL, or the payload or its
 *                              limit is 0. The pass that was armed stays armed.
 */
esp_err_t bol_receiver_arm(const bol_rx_pass_t *pass);

/**
 * @brief Closes the pass and counts the run that its end left open.
 *
 * @param[in] positions  The positions that the sender put on the air.
 *
 * @retval ESP_OK                 The counters state the whole pass.
 * @retval ESP_ERR_INVALID_STATE  No pass is armed.
 */
esp_err_t bol_receiver_finish(uint32_t positions);

/**
 * @brief Copies the counters of the pass that the receiver last armed.
 *
 * @param[out] out_counters  The counters of that pass.
 *
 * @retval ESP_OK               The copy holds the counters.
 * @retval ESP_ERR_INVALID_ARG  The pointer is NULL.
 */
esp_err_t bol_receiver_counters(bol_receiver_counters_t *out_counters);

#ifdef __cplusplus
}
#endif

#endif /* BOL_RECEIVER_H */
