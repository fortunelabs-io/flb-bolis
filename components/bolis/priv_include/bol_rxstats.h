/*
 * SPDX-FileCopyrightText: 2026 Fortunelabs
 *
 * SPDX-License-Identifier: Apache-2.0
 */

/**
 * @file bol_rxstats.h
 * @brief The counters of a receiver and the bins of its run-length
 *        histogram (decision record
 *        2026-11-13-the-receiving-loop-of-a-pass.md).
 *
 * The receiver derives the position of a packet inside its pass from the
 * message ID and the fragment index of its header. A position above the
 * highest one seen opens a gap, and the packets of that gap are one loss
 * run. A position that the window already marks is a duplicate.
 *
 * The module assembles one message at a time, because a pass sends whole
 * messages in order. The position of a packet states its message, so the
 * assembly needs the packets of one message and no table of messages.
 *
 * This module touches no radio and no task. It holds the state machine of a
 * pass, so the reader tests drive it on the host.
 */

#ifndef BOL_RXSTATS_H
#define BOL_RXSTATS_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "bol_stats.h"

#ifdef __cplusplus
extern "C" {
#endif

/** @brief The positions that the duplicate window remembers. */
#define BOL_RX_WINDOW_POSITIONS 64U

/** @brief The longest run that its own bin holds. A longer run overflows. */
#define BOL_RX_RUN_LENGTH_MAX 15U

/**
 * @brief The counters that a receiver reports for one pass.
 *
 * The names match the keys of the stats reply. The window fields hold the
 * state of the pass and reach no reply.
 */
typedef struct {
    uint32_t packets_received;     /*!< Packets that passed the header check. */
    uint32_t duplicates;           /*!< Packets of a position already seen. */
    uint32_t foreign_packets;      /*!< Packets of another sender or another run. */
    uint32_t messages_complete;    /*!< Messages whose every fragment arrived. */
    uint32_t messages_incomplete;  /*!< Messages that ended with a fragment missing. */
    uint32_t corrupt_packets;      /*!< Packets that failed the fill, the length, or a header bound. */
    uint32_t dropped_packets;      /*!< Packets that the node did not process. */
    /*! The lost runs, in the bins that the record fixes. */
    uint32_t loss_run_length_histogram[BOL_HISTOGRAM_BINS];
    int32_t rssi_min_dbm;          /*!< The weakest packet, in dBm. */
    int32_t rssi_max_dbm;          /*!< The strongest packet, in dBm. */
    int64_t rssi_sum_dbm;          /*!< The sum that the mean divides. */
    uint32_t rssi_count;           /*!< The packets that the sum holds. */
    uint64_t window;               /*!< The positions that the window marks. */
    uint32_t highest_position;     /*!< The highest position that arrived. */
    bool has_position;             /*!< Whether any packet arrived. */
    uint32_t packets_per_message;  /*!< The packets of one message of the pass. */
    uint32_t open_message;         /*!< The message that the assembly holds. */
    uint32_t open_fragments;       /*!< The fragments of that message that arrived. */
    bool has_open_message;         /*!< Whether the assembly holds a message. */
} bol_receiver_counters_t;

/**
 * @brief Returns the bin that one loss run falls in.
 *
 * Bin k holds a run of exactly k plus one packets, for k from 0 to 14. Bin
 * 15 holds every run of BOL_RX_RUN_LENGTH_MAX plus one packets or more.
 *
 * @param[in] run_length  The consecutive packets that the pass lost, 1 or more.
 *
 * @return The bin index, 0 to BOL_HISTOGRAM_BINS minus 1. A run of 0 returns 0.
 */
uint32_t bol_rxstats_run_length_bin(uint32_t run_length);

/**
 * @brief Clears every counter and the window of one pass, and arms its geometry.
 *
 * The packets of one message state where each message of the pass starts, so
 * the assembly takes that value here and holds it for the pass.
 *
 * @param[out] counters            The counters to clear.
 * @param[in]  packets_per_message The packets of one message, 1 or more. A
 *                                 value of 0 arms 1, because a message holds
 *                                 at least one fragment.
 */
void bol_rxstats_reset(bol_receiver_counters_t *counters, uint32_t packets_per_message);

/**
 * @brief Reports whether the fragment of a packet fits the armed geometry.
 *
 * The position of a packet holds its fragment index, so an index at or above
 * the packets of one message maps to a position inside a later message. A
 * packet that reaches this check already matched the run, the cell, and the
 * pass, and the sender of that pass took its geometry from the same cell
 * command as the receiver. A packet that does not fit therefore reached the
 * node with a damaged header
 * (2026-12-04-the-fragment-index-of-a-received-packet.md).
 *
 * @param[in] fragment_index     The fragment that the header states.
 * @param[in] fragment_count     The fragments that the header states.
 * @param[in] packets_per_message The packets of one message that the pass armed.
 *
 * @return True when the count equals the armed packets of one message and the
 *         index is below the count.
 */
bool bol_rxstats_fragment_fits(uint8_t fragment_index, uint8_t fragment_count,
                               uint32_t packets_per_message);

/**
 * @brief Returns the position of one packet inside its pass.
 *
 * @pre bol_rxstats_fragment_fits returned true for the header of this packet.
 *
 * @param[in] message_id         The message that the header states.
 * @param[in] fragment_index     The fragment that the header states.
 * @param[in] packets_per_message The packets of one message, 1 or more.
 *
 * @return The position, counting from 0.
 */
uint32_t bol_rxstats_position(uint32_t message_id, uint8_t fragment_index,
                              uint32_t packets_per_message);

/**
 * @brief Counts one packet that passed the header check.
 *
 * A position above the highest one seen opens a gap, and this function adds
 * that gap to the histogram as one loss run. A position that the window
 * marks, or one below the floor of the window, counts as a duplicate.
 *
 * A packet that is new reaches the assembly. A packet of the message that the
 * assembly holds raises its fragments. A packet of a later message closes
 * that message, counts every message between the two in messages_incomplete,
 * and opens the later one. A packet of a message that already closed reaches
 * no message, because the assembly holds one message at a time.
 *
 * @note Call only from the task that drains the queue. The counters carry no
 *       lock.
 *
 * @param[in,out] counters  The counters of the pass.
 * @param[in]     position  The position of the packet inside its pass.
 * @param[in]     rssi_dbm  The strength that the driver reported, in dBm.
 *
 * @return True when the packet is new, and false when it repeats a position.
 */
bool bol_rxstats_accept(bol_receiver_counters_t *counters, uint32_t position,
                        int32_t rssi_dbm);

/**
 * @brief Closes a pass and counts the run and the messages that its end left open.
 *
 * A pass that stops before its last position lost every packet after the
 * highest one that arrived, and that gap is one further loss run.
 *
 * The message that the assembly holds closes here. It counts in
 * messages_complete when every fragment of it arrived, and in
 * messages_incomplete otherwise. Every message that the pass sent and that
 * the assembly never opened counts in messages_incomplete, so the two message
 * counters together state the messages of the pass.
 *
 * @param[in,out] counters   The counters of the pass.
 * @param[in]     positions  The positions that the pass sent. A pass sends
 *                           whole messages, so this is a whole multiple of
 *                           the packets of one message.
 */
void bol_rxstats_finish(bol_receiver_counters_t *counters, uint32_t positions);

/**
 * @brief Returns the mean strength of the packets that arrived.
 *
 * @param[in]  counters      The counters of the pass.
 * @param[out] out_mean_dbm  The arithmetic mean, in dBm.
 *
 * @return True when at least one packet arrived, and false otherwise. A pass
 *         that received none states no mean.
 */
bool bol_rxstats_mean_rssi_dbm(const bol_receiver_counters_t *counters,
                               double *out_mean_dbm);

#ifdef __cplusplus
}
#endif

#endif /* BOL_RXSTATS_H */
