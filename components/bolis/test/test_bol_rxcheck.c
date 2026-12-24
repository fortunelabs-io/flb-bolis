/*
 * SPDX-FileCopyrightText: 2026 Fortunelabs
 *
 * SPDX-License-Identifier: Apache-2.0
 */

/*
 * The TEST_CASE macro of unity builds the name of each generated function
 * from __LINE__, so a case at one line number collides with a case at the
 * same line number in another test file. The collision comes from the
 * expansion of an adopted macro, which deviation D-002 covers. It belongs to
 * the set of test files rather than to one of them, so each one carries this
 * suppression.
 */
/* cppcheck-suppress-file misra-c2012-5.9 */

/**
 * @file test_bol_rxcheck.c
 * @brief Tests of the checks of a received packet (decision record
 *        2026-12-24-the-fill-and-the-length-of-a-received-packet.md).
 *
 * No bench pass injects a damaged frame, so these cases alone show that each
 * check rejects one. Each frame comes from the encoder and the frame sizes of
 * the sender, so a case changes one property of a frame that is intact.
 */

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include "esp_err.h"
#include "unity.h"

#include "bol_frame.h"
#include "bol_rxcheck.h"
#include "bol_rxstats.h"
#include "bol_sender.h"
#include "bol_stats.h"

/** @brief A strength that the cases report, in dBm. */
#define BOL_TEST_RSSI (-63)

/** @brief The packet payload limit of ESP-NOW v2.0, in bytes. */
#define BOL_TEST_LIMIT_BYTES 1470U

/** @brief The payload of the baseline, which maps to one packet. */
#define BOL_TEST_PAYLOAD_BYTES 128U

/** @brief A payload that maps to one packet of 736 bytes and one of 735 bytes. */
#define BOL_TEST_TWO_PACKET_PAYLOAD_BYTES 1471U

/** @brief The frame budget of a pass, in packets. */
#define BOL_TEST_FRAMES 2000U

/** @brief The capacity of the frame buffer, one byte above the payload limit. */
#define BOL_TEST_CAPACITY_BYTES (BOL_TEST_LIMIT_BYTES + 1U)

/** @brief The values that the 16-bit length of a packet holds. */
#define BOL_TEST_LENGTH_VALUES 65536U

/** @brief The frame that a case builds and damages. */
static uint8_t s_frame[BOL_TEST_CAPACITY_BYTES];

/**
 * @brief Returns the pass that the cases arm.
 */
static bol_rx_pass_t test_pass(uint32_t payload_bytes)
{
    const bol_rx_pass_t pass = {
        .run_id = 0x01020304U,
        .cell_id = 7U,
        .pass = BOL_PASS_BROADCAST,
        .frames = BOL_TEST_FRAMES,
        .payload_bytes = payload_bytes,
        .payload_limit_bytes = BOL_TEST_LIMIT_BYTES
    };

    return pass;
}

/**
 * @brief Returns the header that the sender writes for one packet of a pass.
 */
static bol_frame_header_t test_header(const bol_rx_pass_t *pass, uint32_t message_id,
                                      uint32_t fragment_index)
{
    const bol_frame_header_t header = {
        .run_id = pass->run_id,
        .cell_id = pass->cell_id,
        .pass = pass->pass,
        .message_id = message_id,
        .fragment_index = (uint8_t)fragment_index,
        .fragment_count = (uint8_t)bol_stats_packets_per_message(pass->payload_bytes,
                                                                 pass->payload_limit_bytes)
    };

    return header;
}

/**
 * @brief Clears the counters for one pass.
 */
static void test_arm(const bol_rx_pass_t *pass, bol_receiver_counters_t *counters)
{
    bol_rxstats_reset(counters, bol_stats_packets_per_message(pass->payload_bytes,
                                                              pass->payload_limit_bytes));
}

/**
 * @brief Captures and counts the bytes of s_frame.
 */
static void test_receive(const bol_rx_pass_t *pass, uint32_t frame_bytes,
                         bol_receiver_counters_t *counters)
{
    bol_rx_packet_t packet;

    bol_rxcheck_capture(s_frame, (int)frame_bytes, BOL_TEST_RSSI, &packet);
    bol_rxcheck_count(&packet, pass, counters);
}

/**
 * @brief Builds a frame of a stated length and counts it on a new pass.
 */
static bol_receiver_counters_t test_count_one(const bol_rx_pass_t *pass,
                                              const bol_frame_header_t *header,
                                              uint32_t frame_bytes)
{
    bol_receiver_counters_t counters;

    test_arm(pass, &counters);
    TEST_ASSERT_EQUAL_INT(ESP_OK, bol_frame_encode(header, s_frame, (size_t)frame_bytes));
    test_receive(pass, frame_bytes, &counters);

    return counters;
}

/**
 * @brief Checks that one packet raised corrupt_packets and nothing else.
 */
static void test_assert_corrupt(const bol_receiver_counters_t *counters)
{
    TEST_ASSERT_EQUAL_UINT32(1U, counters->corrupt_packets);
    TEST_ASSERT_EQUAL_UINT32(0U, counters->foreign_packets);
    TEST_ASSERT_EQUAL_UINT32(0U, counters->packets_received);
    TEST_ASSERT_EQUAL_UINT32(0U, counters->rssi_count);
    TEST_ASSERT_FALSE(counters->has_position);
    TEST_ASSERT_FALSE(counters->has_open_message);
}

/**
 * @brief Checks that one packet raised foreign_packets and nothing else.
 */
static void test_assert_foreign(const bol_receiver_counters_t *counters)
{
    TEST_ASSERT_EQUAL_UINT32(1U, counters->foreign_packets);
    TEST_ASSERT_EQUAL_UINT32(0U, counters->corrupt_packets);
    TEST_ASSERT_EQUAL_UINT32(0U, counters->packets_received);
    TEST_ASSERT_EQUAL_UINT32(0U, counters->rssi_count);
    TEST_ASSERT_FALSE(counters->has_position);
}

/**
 * @brief Checks that one packet reached a position.
 */
static void test_assert_accepted(const bol_receiver_counters_t *counters)
{
    TEST_ASSERT_EQUAL_UINT32(1U, counters->packets_received);
    TEST_ASSERT_EQUAL_UINT32(0U, counters->corrupt_packets);
    TEST_ASSERT_EQUAL_UINT32(0U, counters->foreign_packets);
}

TEST_CASE("every intact packet of every swept payload reaches a position", "[bol_rxcheck]")
{
    // The baseline payload, then the payload list of the v2.0 limit
    // (thinkbook section 8).
    const uint32_t payloads[] = {128U, 14U, 250U, 251U, 1469U, 1470U, 1471U, 2940U, 2941U};
    size_t index = 0U;

    while (index < (sizeof(payloads) / sizeof(payloads[0]))) {
        const bol_rx_pass_t pass = test_pass(payloads[index]);
        const uint32_t packets = bol_stats_packets_per_message(pass.payload_bytes,
                                                               pass.payload_limit_bytes);
        const uint32_t messages = bol_stats_messages_that_fit(pass.frames, packets);
        bol_receiver_counters_t counters;
        uint32_t message_id = 0U;

        test_arm(&pass, &counters);
        while (message_id < messages) {
            uint32_t fragment = 0U;

            while (fragment < packets) {
                const bol_frame_header_t header = test_header(&pass, message_id, fragment);
                uint32_t frame_bytes = 0U;

                TEST_ASSERT_EQUAL_INT(ESP_OK,
                                      bol_sender_frame_bytes(pass.payload_bytes,
                                                             pass.payload_limit_bytes,
                                                             fragment, &frame_bytes));
                TEST_ASSERT_EQUAL_INT(ESP_OK,
                                      bol_frame_encode(&header, s_frame, (size_t)frame_bytes));
                test_receive(&pass, frame_bytes, &counters);
                fragment++;
            }
            message_id++;
        }
        bol_rxstats_finish(&counters, messages * packets);

        TEST_ASSERT_EQUAL_UINT32(messages * packets, counters.packets_received);
        TEST_ASSERT_EQUAL_UINT32(messages, counters.messages_complete);
        TEST_ASSERT_EQUAL_UINT32(0U, counters.messages_incomplete);
        TEST_ASSERT_EQUAL_UINT32(0U, counters.corrupt_packets);
        TEST_ASSERT_EQUAL_UINT32(0U, counters.foreign_packets);
        TEST_ASSERT_EQUAL_INT32(BOL_TEST_RSSI, counters.rssi_min_dbm);
        index++;
    }
}

TEST_CASE("a packet with a wrong fill byte is corrupt", "[bol_rxcheck]")
{
    const bol_rx_pass_t pass = test_pass(BOL_TEST_PAYLOAD_BYTES);
    const bol_frame_header_t header = test_header(&pass, 5U, 0U);
    size_t offset = BOL_FRAME_HEADER_BYTES;

    while (offset < BOL_TEST_PAYLOAD_BYTES) {
        bol_receiver_counters_t counters;

        test_arm(&pass, &counters);
        TEST_ASSERT_EQUAL_INT(ESP_OK,
                              bol_frame_encode(&header, s_frame, BOL_TEST_PAYLOAD_BYTES));
        s_frame[offset] = (uint8_t)(s_frame[offset] ^ 0x01U);
        test_receive(&pass, BOL_TEST_PAYLOAD_BYTES, &counters);

        test_assert_corrupt(&counters);
        offset++;
    }
}

TEST_CASE("a packet with a wrong length and an intact fill is corrupt", "[bol_rxcheck]")
{
    const bol_rx_pass_t pass = test_pass(BOL_TEST_PAYLOAD_BYTES);
    const bol_frame_header_t header = test_header(&pass, 5U, 0U);
    bol_receiver_counters_t counters;

    counters = test_count_one(&pass, &header, BOL_TEST_PAYLOAD_BYTES);
    test_assert_accepted(&counters);
    counters = test_count_one(&pass, &header, BOL_TEST_PAYLOAD_BYTES - 1U);
    test_assert_corrupt(&counters);
    counters = test_count_one(&pass, &header, BOL_TEST_PAYLOAD_BYTES + 1U);
    test_assert_corrupt(&counters);
    counters = test_count_one(&pass, &header, BOL_FRAME_HEADER_BYTES);
    test_assert_corrupt(&counters);
}

TEST_CASE("the length of a packet follows its fragment", "[bol_rxcheck]")
{
    const bol_rx_pass_t pass = test_pass(BOL_TEST_TWO_PACKET_PAYLOAD_BYTES);
    const bol_frame_header_t first = test_header(&pass, 5U, 0U);
    const bol_frame_header_t second = test_header(&pass, 5U, 1U);
    bol_receiver_counters_t counters;

    counters = test_count_one(&pass, &first, 736U);
    test_assert_accepted(&counters);
    counters = test_count_one(&pass, &second, 735U);
    test_assert_accepted(&counters);
    counters = test_count_one(&pass, &first, 735U);
    test_assert_corrupt(&counters);
    counters = test_count_one(&pass, &second, 736U);
    test_assert_corrupt(&counters);
}

TEST_CASE("a length above 16 bits does not wrap to an intact one", "[bol_rxcheck]")
{
    // The length of this frame wraps to the baseline payload in 16 bits. The
    // buffer is static because it is larger than the stack of a task.
    static uint8_t long_frame[BOL_TEST_LENGTH_VALUES + BOL_TEST_PAYLOAD_BYTES];
    const bol_rx_pass_t pass = test_pass(BOL_TEST_PAYLOAD_BYTES);
    const bol_frame_header_t header = test_header(&pass, 5U, 0U);
    bol_receiver_counters_t counters;
    bol_rx_packet_t packet;

    test_arm(&pass, &counters);
    TEST_ASSERT_EQUAL_INT(ESP_OK, bol_frame_encode(&header, long_frame, sizeof(long_frame)));
    bol_rxcheck_capture(long_frame, (int)sizeof(long_frame), BOL_TEST_RSSI, &packet);
    bol_rxcheck_count(&packet, &pass, &counters);

    test_assert_corrupt(&counters);
}

TEST_CASE("a message ID that the pass never sends is corrupt", "[bol_rxcheck]")
{
    const bol_rx_pass_t pass = test_pass(BOL_TEST_PAYLOAD_BYTES);
    const bol_frame_header_t last = test_header(&pass, BOL_TEST_FRAMES - 1U, 0U);
    const bol_frame_header_t after_last = test_header(&pass, BOL_TEST_FRAMES, 0U);
    bol_frame_header_t damaged = test_header(&pass, 5U, 0U);
    bol_receiver_counters_t counters;

    counters = test_count_one(&pass, &last, BOL_TEST_PAYLOAD_BYTES);
    test_assert_accepted(&counters);
    counters = test_count_one(&pass, &after_last, BOL_TEST_PAYLOAD_BYTES);
    test_assert_corrupt(&counters);

    // The change keeps the lowest byte, so every fill byte stays intact.
    damaged.message_id = 0x00010005U;
    counters = test_count_one(&pass, &damaged, BOL_TEST_PAYLOAD_BYTES);
    test_assert_corrupt(&counters);
}

TEST_CASE("the message bound counts whole messages of a fragmented pass", "[bol_rxcheck]")
{
    const bol_rx_pass_t pass = test_pass(BOL_TEST_TWO_PACKET_PAYLOAD_BYTES);
    const bol_frame_header_t last = test_header(&pass, 999U, 0U);
    const bol_frame_header_t after_last = test_header(&pass, 1000U, 0U);
    bol_receiver_counters_t counters;

    counters = test_count_one(&pass, &last, 736U);
    test_assert_accepted(&counters);
    counters = test_count_one(&pass, &after_last, 736U);
    test_assert_corrupt(&counters);
}

TEST_CASE("a packet whose fragment does not fit is corrupt", "[bol_rxcheck]")
{
    const bol_rx_pass_t pass = test_pass(BOL_TEST_TWO_PACKET_PAYLOAD_BYTES);
    bol_frame_header_t header = test_header(&pass, 5U, 0U);
    bol_receiver_counters_t counters;

    header.fragment_index = 2U;
    counters = test_count_one(&pass, &header, 736U);
    test_assert_corrupt(&counters);

    header.fragment_index = 0U;
    header.fragment_count = 3U;
    counters = test_count_one(&pass, &header, 736U);
    test_assert_corrupt(&counters);
}

TEST_CASE("a packet of another sender, run, cell, or pass is foreign", "[bol_rxcheck]")
{
    const bol_rx_pass_t pass = test_pass(BOL_TEST_PAYLOAD_BYTES);
    const bol_frame_header_t intact = test_header(&pass, 5U, 0U);
    bol_frame_header_t header = intact;
    bol_receiver_counters_t counters;

    header.run_id = intact.run_id + 1U;
    counters = test_count_one(&pass, &header, BOL_TEST_PAYLOAD_BYTES);
    test_assert_foreign(&counters);

    header = intact;
    header.cell_id = 8U;
    counters = test_count_one(&pass, &header, BOL_TEST_PAYLOAD_BYTES);
    test_assert_foreign(&counters);

    header = intact;
    header.pass = BOL_PASS_UNICAST;
    counters = test_count_one(&pass, &header, BOL_TEST_PAYLOAD_BYTES);
    test_assert_foreign(&counters);

    test_arm(&pass, &counters);
    TEST_ASSERT_EQUAL_INT(ESP_OK, bol_frame_encode(&intact, s_frame, BOL_TEST_PAYLOAD_BYTES));
    s_frame[0] = 0U;
    test_receive(&pass, BOL_TEST_PAYLOAD_BYTES, &counters);
    test_assert_foreign(&counters);
}

TEST_CASE("a foreign packet with a wrong length and fill stays foreign", "[bol_rxcheck]")
{
    const bol_rx_pass_t pass = test_pass(BOL_TEST_PAYLOAD_BYTES);
    bol_frame_header_t header = test_header(&pass, 5U, 0U);
    bol_receiver_counters_t counters;

    header.run_id = pass.run_id + 1U;
    test_arm(&pass, &counters);
    TEST_ASSERT_EQUAL_INT(ESP_OK, bol_frame_encode(&header, s_frame, BOL_TEST_PAYLOAD_BYTES));
    s_frame[BOL_FRAME_HEADER_BYTES] = (uint8_t)(s_frame[BOL_FRAME_HEADER_BYTES] ^ 0xFFU);
    test_receive(&pass, BOL_TEST_PAYLOAD_BYTES - 1U, &counters);

    test_assert_foreign(&counters);
}

TEST_CASE("a packet shorter than a header is foreign", "[bol_rxcheck]")
{
    const bol_rx_pass_t pass = test_pass(BOL_FRAME_HEADER_BYTES);
    const bol_frame_header_t header = test_header(&pass, 5U, 0U);
    uint32_t frame_bytes = 0U;

    TEST_ASSERT_EQUAL_INT(ESP_OK, bol_frame_encode(&header, s_frame, BOL_FRAME_HEADER_BYTES));

    while (frame_bytes < BOL_FRAME_HEADER_BYTES) {
        bol_receiver_counters_t counters;

        test_arm(&pass, &counters);
        test_receive(&pass, frame_bytes, &counters);
        test_assert_foreign(&counters);
        frame_bytes++;
    }
}

TEST_CASE("a corrupt packet leaves a loss run and an incomplete message", "[bol_rxcheck]")
{
    const bol_rx_pass_t pass = test_pass(BOL_TEST_PAYLOAD_BYTES);
    bol_receiver_counters_t counters;
    uint32_t message_id = 0U;

    test_arm(&pass, &counters);
    while (message_id < 3U) {
        const bol_frame_header_t header = test_header(&pass, message_id, 0U);

        TEST_ASSERT_EQUAL_INT(ESP_OK,
                              bol_frame_encode(&header, s_frame, BOL_TEST_PAYLOAD_BYTES));
        if (message_id == 1U) {
            s_frame[BOL_TEST_PAYLOAD_BYTES - 1U] = 0U;
        }
        test_receive(&pass, BOL_TEST_PAYLOAD_BYTES, &counters);
        message_id++;
    }
    bol_rxstats_finish(&counters, 3U);

    TEST_ASSERT_EQUAL_UINT32(1U, counters.corrupt_packets);
    TEST_ASSERT_EQUAL_UINT32(2U, counters.packets_received);
    TEST_ASSERT_EQUAL_UINT32(1U, counters.loss_run_length_histogram[0]);
    TEST_ASSERT_EQUAL_UINT32(2U, counters.messages_complete);
    TEST_ASSERT_EQUAL_UINT32(1U, counters.messages_incomplete);
}

TEST_CASE("a NULL pointer captures no byte and counts no packet", "[bol_rxcheck]")
{
    const bol_rx_pass_t pass = test_pass(BOL_TEST_PAYLOAD_BYTES);
    bol_receiver_counters_t counters;
    bol_rx_packet_t packet;

    test_arm(&pass, &counters);
    bol_rxcheck_capture(NULL, (int)BOL_TEST_PAYLOAD_BYTES, BOL_TEST_RSSI, &packet);
    TEST_ASSERT_EQUAL_UINT16(0U, packet.length_bytes);
    TEST_ASSERT_FALSE(packet.is_fill_intact);

    bol_rxcheck_capture(s_frame, (int)BOL_TEST_PAYLOAD_BYTES, BOL_TEST_RSSI, NULL);
    bol_rxcheck_count(NULL, &pass, &counters);
    bol_rxcheck_count(&packet, NULL, &counters);
    bol_rxcheck_count(&packet, &pass, NULL);

    TEST_ASSERT_EQUAL_UINT32(0U, counters.foreign_packets);
    TEST_ASSERT_EQUAL_UINT32(0U, counters.corrupt_packets);
    TEST_ASSERT_EQUAL_UINT32(0U, counters.packets_received);
}
