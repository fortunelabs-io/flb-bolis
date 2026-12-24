/*
 * SPDX-FileCopyrightText: 2026 Fortunelabs
 *
 * SPDX-License-Identifier: Apache-2.0
 */

/**
 * @file bol_rxcheck.h
 * @brief The checks that a received packet passes before it reaches a
 *        position (decision record
 *        2026-12-24-the-fill-and-the-length-of-a-received-packet.md).
 *
 * Two steps judge a packet. The receive callback captures it, which checks
 * the fill, because the callback alone sees the bytes that arrived. The
 * receive task then counts it by the first check that it fails.
 *
 * This module touches no radio and no task, so the reader tests drive both
 * steps on the host.
 */

#ifndef BOL_RXCHECK_H
#define BOL_RXCHECK_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "bol_frame.h"
#include "bol_rxstats.h"

#ifdef __cplusplus
extern "C" {
#endif

/**
 * @brief One received packet, as the callback hands it to the task.
 *
 * The packet holds the result of the fill check and not the payload.
 */
typedef struct {
    uint8_t header[BOL_FRAME_HEADER_BYTES]; /*!< The header bytes, or 0 in a packet without a whole header. */
    uint16_t length_bytes;                  /*!< The bytes that arrived. */
    int8_t rssi_dbm;                        /*!< The strength, in dBm. */
    bool is_fill_intact;                    /*!< Whether every fill byte holds its expected value. */
} bol_rx_packet_t;

/** @brief The pass that a receiver counts, as the role and the cell command state it. */
typedef struct {
    uint32_t run_id;               /*!< The run that each header states. */
    uint16_t cell_id;              /*!< The cell that each header states. */
    bol_pass_t pass;               /*!< The pass that each header states. */
    uint32_t frames;               /*!< The frame budget, in packets. */
    uint32_t payload_bytes;        /*!< The payload of one message, in bytes. */
    uint32_t payload_limit_bytes;  /*!< The packet payload limit L, in bytes. */
} bol_rx_pass_t;

/**
 * @brief Captures one packet and checks its fill.
 *
 * The check stops at the first fill byte that does not match. It reads the
 * bytes of this packet and no state of the pass, so it needs no lock.
 *
 * @note Call from the ESP-NOW receive callback. The function does not block.
 *
 * @param[in]  data        The bytes that arrived. NULL captures a packet of 0 bytes.
 * @param[in]  data_len    The count of those bytes, as the driver reported it.
 * @param[in]  rssi_dbm    The strength that the driver reported, in dBm.
 * @param[out] out_packet  The packet to place in the queue.
 */
void bol_rxcheck_capture(const uint8_t *data, int data_len, int8_t rssi_dbm,
                         bol_rx_packet_t *out_packet);

/**
 * @brief Counts one captured packet by the first check that it fails.
 *
 * A packet without a whole header, and a packet of another sender, another
 * run, another cell, or another pass, raises foreign_packets. A packet whose
 * fragment, message ID, length, or fill contradicts the frame that the sender
 * builds from the same cell command raises corrupt_packets. Neither one
 * reaches a position, a histogram bin, a message, or an RSSI value. Every
 * other packet reaches bol_rxstats_accept.
 *
 * @note Call only from the task that drains the queue. The counters carry no
 *       lock.
 *
 * @param[in]     packet    The packet that bol_rxcheck_capture wrote.
 * @param[in]     pass      The pass that the receiver armed.
 * @param[in,out] counters  The counters of that pass.
 */
void bol_rxcheck_count(const bol_rx_packet_t *packet, const bol_rx_pass_t *pass,
                       bol_receiver_counters_t *counters);

#ifdef __cplusplus
}
#endif

#endif /* BOL_RXCHECK_H */
