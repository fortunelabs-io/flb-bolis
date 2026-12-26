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
 * @file test_bol_ledstate.c
 * @brief Tests of the state and the patterns of the LED (decision record
 *        2026-12-26-the-state-of-a-node-on-its-led.md).
 */

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "unity.h"

#include "bol_ledstate.h"

/** @brief The time of the first event of a case, in milliseconds. */
#define BOL_TEST_START_MS 5000U

/**
 * @brief Returns the memory of a node whose start succeeded.
 */
static bol_ledstate_t bol_test_started(void)
{
    bol_ledstate_t tracker;

    bol_ledstate_reset(&tracker);
    bol_ledstate_apply(&tracker, BOL_LED_EVENT_STARTED, 0U);

    return tracker;
}

/**
 * @brief Checks the output of a pattern at one moment.
 */
static void bol_test_expect(bol_led_state_t state, uint32_t elapsed_ms, bool is_lit,
                            uint32_t remaining_ms)
{
    bol_led_step_t step = {.is_lit = false, .remaining_ms = 0U, .color = {0U, 0U, 0U}};

    TEST_ASSERT_EQUAL(ESP_OK, bol_ledstate_step(state, elapsed_ms, &step));
    TEST_ASSERT_TRUE(is_lit == step.is_lit);
    TEST_ASSERT_EQUAL_UINT32(remaining_ms, step.remaining_ms);
}

TEST_CASE("the LED is dark until the start of the node ends", "[bol_ledstate]")
{
    bol_ledstate_t tracker;

    bol_ledstate_reset(&tracker);
    TEST_ASSERT_EQUAL(BOL_LED_STATE_DARK, bol_ledstate_update(&tracker, BOL_TEST_START_MS));
    bol_ledstate_apply(&tracker, BOL_LED_EVENT_STARTED, BOL_TEST_START_MS);
    TEST_ASSERT_EQUAL(BOL_LED_STATE_READY, bol_ledstate_update(&tracker, BOL_TEST_START_MS));
}

TEST_CASE("a failed start shows an error that time does not end", "[bol_ledstate]")
{
    bol_ledstate_t tracker;

    bol_ledstate_reset(&tracker);
    bol_ledstate_apply(&tracker, BOL_LED_EVENT_START_FAILED, 0U);
    TEST_ASSERT_EQUAL(BOL_LED_STATE_ERROR, bol_ledstate_update(&tracker, 0U));
    TEST_ASSERT_EQUAL(BOL_LED_STATE_ERROR, bol_ledstate_update(&tracker, 3600000U));
}

TEST_CASE("a second start that fails leaves a node that runs as it was", "[bol_ledstate]")
{
    bol_ledstate_t tracker = bol_test_started();

    bol_ledstate_apply(&tracker, BOL_LED_EVENT_START_FAILED, BOL_TEST_START_MS);
    TEST_ASSERT_EQUAL(BOL_LED_STATE_READY, bol_ledstate_update(&tracker, BOL_TEST_START_MS));
}

TEST_CASE("the pattern of a pass stays for its hold and then returns to ready", "[bol_ledstate]")
{
    bol_ledstate_t tracker = bol_test_started();
    const uint32_t end_ms = BOL_TEST_START_MS + 27000U;

    bol_ledstate_apply(&tracker, BOL_LED_EVENT_SENDER_BEGAN, BOL_TEST_START_MS);
    TEST_ASSERT_EQUAL(BOL_LED_STATE_SENDER, bol_ledstate_update(&tracker, end_ms));
    bol_ledstate_apply(&tracker, BOL_LED_EVENT_PASS_ENDED, end_ms);
    TEST_ASSERT_EQUAL(BOL_LED_STATE_SENDER,
                      bol_ledstate_update(&tracker, end_ms + BOL_LEDSTATE_HOLD_MS - 1U));
    TEST_ASSERT_EQUAL(BOL_LED_STATE_READY,
                      bol_ledstate_update(&tracker, end_ms + BOL_LEDSTATE_HOLD_MS));
}

TEST_CASE("a sender pass has no time limit", "[bol_ledstate]")
{
    bol_ledstate_t tracker = bol_test_started();

    bol_ledstate_apply(&tracker, BOL_LED_EVENT_SENDER_BEGAN, 0U);
    TEST_ASSERT_EQUAL(BOL_LED_STATE_SENDER,
                      bol_ledstate_update(&tracker, BOL_LEDSTATE_RECEIVER_LIMIT_MS * 2U));
}

TEST_CASE("an armed receiver leaves the LED at its limit, and a late end changes nothing",
          "[bol_ledstate]")
{
    bol_ledstate_t tracker = bol_test_started();
    const uint32_t limit_ms = BOL_TEST_START_MS + BOL_LEDSTATE_RECEIVER_LIMIT_MS;

    bol_ledstate_apply(&tracker, BOL_LED_EVENT_RECEIVER_BEGAN, BOL_TEST_START_MS);
    TEST_ASSERT_EQUAL(BOL_LED_STATE_RECEIVER, bol_ledstate_update(&tracker, limit_ms - 1U));
    TEST_ASSERT_EQUAL(BOL_LED_STATE_READY, bol_ledstate_update(&tracker, limit_ms));
    bol_ledstate_apply(&tracker, BOL_LED_EVENT_PASS_ENDED, limit_ms + 1U);
    TEST_ASSERT_EQUAL(BOL_LED_STATE_READY, bol_ledstate_update(&tracker, limit_ms + 1U));
}

TEST_CASE("a failed pass shows an error until the next cell", "[bol_ledstate]")
{
    bol_ledstate_t tracker = bol_test_started();

    bol_ledstate_apply(&tracker, BOL_LED_EVENT_SENDER_BEGAN, BOL_TEST_START_MS);
    bol_ledstate_apply(&tracker, BOL_LED_EVENT_PASS_FAILED, BOL_TEST_START_MS + 10U);
    TEST_ASSERT_EQUAL(BOL_LED_STATE_ERROR, bol_ledstate_update(&tracker, BOL_TEST_START_MS + 9000U));
    bol_ledstate_apply(&tracker, BOL_LED_EVENT_CELL_APPLIED, BOL_TEST_START_MS + 9000U);
    TEST_ASSERT_EQUAL(BOL_LED_STATE_READY, bol_ledstate_update(&tracker, BOL_TEST_START_MS + 9000U));
}

TEST_CASE("a counter that wraps neither ends a pass early nor shows an old one", "[bol_ledstate]")
{
    bol_ledstate_t tracker = bol_test_started();
    const uint32_t before_wrap_ms = UINT32_MAX - 499U;

    bol_ledstate_apply(&tracker, BOL_LED_EVENT_RECEIVER_BEGAN, before_wrap_ms);
    TEST_ASSERT_EQUAL(BOL_LED_STATE_RECEIVER, bol_ledstate_update(&tracker, 500U));
    bol_ledstate_apply(&tracker, BOL_LED_EVENT_PASS_ENDED, 500U);
    TEST_ASSERT_EQUAL(BOL_LED_STATE_READY, bol_ledstate_update(&tracker, 2500U));
    // The counter reached the time of the end again, about 49 days later.
    TEST_ASSERT_EQUAL(BOL_LED_STATE_READY, bol_ledstate_update(&tracker, 501U));
}

TEST_CASE("each state has its own pattern, so no state needs its color", "[bol_ledstate]")
{
    // Ready: one short blink.
    bol_test_expect(BOL_LED_STATE_READY, 0U, true, 100U);
    bol_test_expect(BOL_LED_STATE_READY, 99U, true, 1U);
    bol_test_expect(BOL_LED_STATE_READY, 100U, false, 1900U);
    bol_test_expect(BOL_LED_STATE_READY, 2000U, true, 100U);

    // Sender: one long blink.
    bol_test_expect(BOL_LED_STATE_SENDER, 0U, true, 600U);
    bol_test_expect(BOL_LED_STATE_SENDER, 600U, false, 600U);
    bol_test_expect(BOL_LED_STATE_SENDER, 1200U, true, 600U);

    // Receiver: one long blink and one short blink.
    bol_test_expect(BOL_LED_STATE_RECEIVER, 0U, true, 600U);
    bol_test_expect(BOL_LED_STATE_RECEIVER, 600U, false, 200U);
    bol_test_expect(BOL_LED_STATE_RECEIVER, 800U, true, 100U);
    bol_test_expect(BOL_LED_STATE_RECEIVER, 900U, false, 600U);
    bol_test_expect(BOL_LED_STATE_RECEIVER, 1500U, true, 600U);

    // Error: fast blinks.
    bol_test_expect(BOL_LED_STATE_ERROR, 0U, true, 100U);
    bol_test_expect(BOL_LED_STATE_ERROR, 100U, false, 100U);
    bol_test_expect(BOL_LED_STATE_ERROR, 200U, true, 100U);
}

TEST_CASE("a step states the color of a lit LED and no color of a dark one", "[bol_ledstate]")
{
    bol_led_step_t step = {.is_lit = false, .remaining_ms = 0U, .color = {0U, 0U, 0U}};

    TEST_ASSERT_EQUAL(ESP_OK, bol_ledstate_step(BOL_LED_STATE_SENDER, 0U, &step));
    TEST_ASSERT_EQUAL_UINT8(0U, step.color.red);
    TEST_ASSERT_EQUAL_UINT8(0U, step.color.green);
    TEST_ASSERT_GREATER_THAN_UINT8(0U, step.color.blue);
    TEST_ASSERT_EQUAL(ESP_OK, bol_ledstate_step(BOL_LED_STATE_SENDER, 600U, &step));
    TEST_ASSERT_EQUAL_UINT8(0U, step.color.blue);
    TEST_ASSERT_EQUAL(ESP_OK, bol_ledstate_step(BOL_LED_STATE_DARK, 0U, &step));
    TEST_ASSERT_FALSE(step.is_lit);
    TEST_ASSERT_GREATER_THAN_UINT32(0U, step.remaining_ms);
}

TEST_CASE("the LED state module rejects a missing pointer", "[bol_ledstate]")
{
    bol_ledstate_reset(NULL);
    bol_ledstate_apply(NULL, BOL_LED_EVENT_STARTED, 0U);
    TEST_ASSERT_EQUAL(BOL_LED_STATE_DARK, bol_ledstate_update(NULL, 0U));
    TEST_ASSERT_EQUAL(ESP_ERR_INVALID_ARG, bol_ledstate_step(BOL_LED_STATE_READY, 0U, NULL));
}
