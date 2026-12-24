/*
 * SPDX-FileCopyrightText: 2026 Fortunelabs
 *
 * SPDX-License-Identifier: Apache-2.0
 */

/**
 * @file bol_rxcheck.c
 * @brief The checks that a received packet passes before it reaches a
 *        position (decision record
 *        2026-12-24-the-fill-and-the-length-of-a-received-packet.md).
 *
 * The expected length of a frame comes from the function that sizes the
 * frames of the sender, so the two nodes cannot disagree about it.
 */

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include "esp_err.h"

#include "bol_frame.h"
#include "bol_rxcheck.h"
#include "bol_rxstats.h"
#include "bol_sender.h"
#include "bol_stats.h"

// cppcheck-suppress misra-c2012-8.7 ; another file calls this, and the addon reads one translation unit at a time
void bol_rxcheck_capture(const uint8_t *data, int data_len, int8_t rssi_dbm,
                         bol_rx_packet_t *out_packet)
{
    if (out_packet != NULL) {
        size_t length_bytes = 0U;

        if ((data != NULL) && (data_len > 0)) {
            length_bytes = (size_t)data_len;
        }
        if (length_bytes > (size_t)UINT16_MAX) {
            // The bound runs before the narrowing, so a longer packet cannot
            // wrap to the length of an intact one (CERT INT31-C).
            length_bytes = (size_t)UINT16_MAX;
        }

        (void)memset(out_packet, 0, sizeof(*out_packet));
        out_packet->length_bytes = (uint16_t)length_bytes;
        out_packet->rssi_dbm = rssi_dbm;

        if (length_bytes >= BOL_FRAME_HEADER_BYTES) {
            bol_frame_header_t header;

            (void)memcpy(out_packet->header, data, BOL_FRAME_HEADER_BYTES);

            if (bol_frame_decode(data, length_bytes, &header) == ESP_OK) {
                out_packet->is_fill_intact = bol_frame_fill_is_intact(&header, data,
                                                                      length_bytes);
            }
        }
    }
}

/**
 * @brief Reads the header of a packet and reports whether it names the armed pass.
 *
 * A packet shorter than a header states no run, no cell, and no pass in full,
 * so it does not name the pass.
 */
static bool bol_rxcheck_is_of_pass(const bol_rx_packet_t *packet, const bol_rx_pass_t *pass,
                                   bol_frame_header_t *out_header)
{
    bool is_of_pass = false;

    if (packet->length_bytes < BOL_FRAME_HEADER_BYTES) {
        is_of_pass = false;
    } else if (bol_frame_decode(packet->header, sizeof(packet->header), out_header) != ESP_OK) {
        is_of_pass = false;
    } else {
        is_of_pass = (out_header->run_id == pass->run_id) &&
                     (out_header->cell_id == pass->cell_id) &&
                     (out_header->pass == pass->pass);
    }

    return is_of_pass;
}

/**
 * @brief Reports whether a packet is the frame that the sender builds for its header.
 *
 * The run, the cell, and the pass already matched, and both nodes take the
 * geometry from one cell command, so a packet that differs is damaged.
 */
static bool bol_rxcheck_is_whole(const bol_rx_packet_t *packet, const bol_rx_pass_t *pass,
                                 const bol_frame_header_t *header, uint32_t packets_per_message)
{
    bool is_whole = false;

    if (!bol_rxstats_fragment_fits(header->fragment_index, header->fragment_count,
                                   packets_per_message)) {
        is_whole = false;
    } else if (header->message_id >= bol_stats_messages_that_fit(pass->frames,
                                                                 packets_per_message)) {
        // The fill follows the lowest byte of the message ID alone, so this
        // bound is the one check of the three bytes above it.
        is_whole = false;
    } else {
        uint32_t frame_bytes = 0U;
        const esp_err_t ret = bol_sender_frame_bytes(pass->payload_bytes,
                                                     pass->payload_limit_bytes,
                                                     (uint32_t)header->fragment_index,
                                                     &frame_bytes);

        is_whole = (ret == ESP_OK) && ((uint32_t)packet->length_bytes == frame_bytes) &&
                   packet->is_fill_intact;
    }

    return is_whole;
}

// cppcheck-suppress misra-c2012-8.7 ; another file calls this, and the addon reads one translation unit at a time
void bol_rxcheck_count(const bol_rx_packet_t *packet, const bol_rx_pass_t *pass,
                       bol_receiver_counters_t *counters)
{
    if ((packet != NULL) && (pass != NULL) && (counters != NULL)) {
        const uint32_t packets_per_message = bol_stats_packets_per_message(
                                                 pass->payload_bytes,
                                                 pass->payload_limit_bytes);
        bol_frame_header_t header;

        if (!bol_rxcheck_is_of_pass(packet, pass, &header)) {
            counters->foreign_packets++;
        } else if (!bol_rxcheck_is_whole(packet, pass, &header, packets_per_message)) {
            counters->corrupt_packets++;
        } else {
            const uint32_t position = bol_rxstats_position(header.message_id,
                                                           header.fragment_index,
                                                           packets_per_message);

            (void)bol_rxstats_accept(counters, position, (int32_t)packet->rssi_dbm);
        }
    }
}
