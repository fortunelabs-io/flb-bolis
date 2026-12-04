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
 * @file test_bol_country.c
 * @brief Tests of the country code text of the hello reply (decision record
 *        2026-11-16-the-country-code-in-the-hello-reply.md).
 *
 * The first case states the three bytes that esp_wifi_get_country_code wrote
 * on an ESP32-S3 on ESP-IDF v5.5.4, which are the digit 0, the digit 1, and a
 * space. That string failed the reader before this module existed, and every
 * hello reply failed with it.
 */

#include <stddef.h>
#include <string.h>

#include "unity.h"

#include "bol_country.h"

/** @brief The buffer that a caller of the reader supplies. */
#define BOL_TEST_COUNTRY_CAPACITY BOL_COUNTRY_TEXT_BYTES

TEST_CASE("the country string of the driver loses its environment octet", "[bol_country]")
{
    // The driver wrote these bytes on an ESP32-S3. The space is the operating
    // environment of 802.11d, which stands for any environment.
    const char raw[3] = {'0', '1', ' '};
    char text[BOL_TEST_COUNTRY_CAPACITY];

    (void)memset(text, 0, sizeof(text));
    TEST_ASSERT_EQUAL(ESP_OK, bol_country_code_text(raw, sizeof(raw), text, sizeof(text)));
    TEST_ASSERT_EQUAL_STRING("01", text);
}

TEST_CASE("a country string with no environment octet passes unchanged", "[bol_country]")
{
    const char raw[3] = {'0', '1', '\0'};
    char text[BOL_TEST_COUNTRY_CAPACITY];

    (void)memset(text, 0, sizeof(text));
    TEST_ASSERT_EQUAL(ESP_OK, bol_country_code_text(raw, sizeof(raw), text, sizeof(text)));
    TEST_ASSERT_EQUAL_STRING("01", text);
}

TEST_CASE("a country of letters keeps its letters", "[bol_country]")
{
    const char raw[3] = {'U', 'S', ' '};
    char text[BOL_TEST_COUNTRY_CAPACITY];

    (void)memset(text, 0, sizeof(text));
    TEST_ASSERT_EQUAL(ESP_OK, bol_country_code_text(raw, sizeof(raw), text, sizeof(text)));
    TEST_ASSERT_EQUAL_STRING("US", text);
}

TEST_CASE("a string of spaces holds no country", "[bol_country]")
{
    const char raw[3] = {' ', ' ', ' '};
    char text[BOL_TEST_COUNTRY_CAPACITY];

    (void)memset(text, 0, sizeof(text));
    TEST_ASSERT_EQUAL(ESP_ERR_INVALID_STATE,
                      bol_country_code_text(raw, sizeof(raw), text, sizeof(text)));
}

TEST_CASE("an empty string holds no country", "[bol_country]")
{
    const char raw[3] = {'\0', '\0', '\0'};
    char text[BOL_TEST_COUNTRY_CAPACITY];

    (void)memset(text, 0, sizeof(text));
    TEST_ASSERT_EQUAL(ESP_ERR_INVALID_STATE,
                      bol_country_code_text(raw, sizeof(raw), text, sizeof(text)));
}

TEST_CASE("a byte that no JSON string carries fails the reader", "[bol_country]")
{
    const char raw[3] = {'0', '\x01', ' '};
    char text[BOL_TEST_COUNTRY_CAPACITY];

    (void)memset(text, 0, sizeof(text));
    TEST_ASSERT_EQUAL(ESP_ERR_INVALID_STATE,
                      bol_country_code_text(raw, sizeof(raw), text, sizeof(text)));
}

TEST_CASE("a space inside the country fails the reader", "[bol_country]")
{
    const char raw[3] = {'0', ' ', '1'};
    char text[BOL_TEST_COUNTRY_CAPACITY];

    (void)memset(text, 0, sizeof(text));
    TEST_ASSERT_EQUAL(ESP_ERR_INVALID_STATE,
                      bol_country_code_text(raw, sizeof(raw), text, sizeof(text)));
}

TEST_CASE("an unterminated span stays inside its object", "[bol_country]")
{
    const char raw[2] = {'U', 'S'};
    char text[BOL_TEST_COUNTRY_CAPACITY];

    (void)memset(text, 0, sizeof(text));
    TEST_ASSERT_EQUAL(ESP_OK, bol_country_code_text(raw, sizeof(raw), text, sizeof(text)));
    TEST_ASSERT_EQUAL_STRING("US", text);
}

TEST_CASE("a buffer that holds no terminator fails the reader", "[bol_country]")
{
    const char raw[3] = {'U', 'S', ' '};
    char text[3];

    (void)memset(text, 0, sizeof(text));
    TEST_ASSERT_EQUAL(ESP_OK, bol_country_code_text(raw, sizeof(raw), text, sizeof(text)));
    TEST_ASSERT_EQUAL_STRING("US", text);
    TEST_ASSERT_EQUAL(ESP_ERR_INVALID_SIZE, bol_country_code_text(raw, sizeof(raw), text, 2U));
}

TEST_CASE("the reader rejects a null pointer and an empty span", "[bol_country]")
{
    const char raw[3] = {'0', '1', ' '};
    char text[BOL_TEST_COUNTRY_CAPACITY];

    (void)memset(text, 0, sizeof(text));
    TEST_ASSERT_EQUAL(ESP_ERR_INVALID_ARG,
                      bol_country_code_text(NULL, sizeof(raw), text, sizeof(text)));
    TEST_ASSERT_EQUAL(ESP_ERR_INVALID_ARG,
                      bol_country_code_text(raw, sizeof(raw), NULL, sizeof(text)));
    TEST_ASSERT_EQUAL(ESP_ERR_INVALID_ARG,
                      bol_country_code_text(raw, 0U, text, sizeof(text)));
}
