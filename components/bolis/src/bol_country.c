/*
 * SPDX-FileCopyrightText: 2026 Fortunelabs
 *
 * SPDX-License-Identifier: Apache-2.0
 */

/**
 * @file bol_country.c
 * @brief The text of a country code on the control line (decision record
 *        2026-11-16-the-country-code-in-the-hello-reply.md).
 */

#include <stdbool.h>
#include <string.h>

#include "bol_country.h"

/**
 * @brief States whether one byte may stand in the text of a country code.
 *
 * @param[in] value  The byte to test.
 *
 * @return true when the byte is a letter or a digit.
 */
static bool bol_country_byte_allowed(char value)
{
    const bool is_digit = (value >= '0') && (value <= '9');
    const bool is_lower = (value >= 'a') && (value <= 'z');
    const bool is_upper = (value >= 'A') && (value <= 'Z');

    return is_digit || is_lower || is_upper;
}

esp_err_t bol_country_code_text(const char *raw, size_t raw_bytes,
                                char *out_text, size_t out_capacity_bytes)
{
    esp_err_t ret = ESP_OK;
    size_t length_bytes = 0U;

    if ((raw == NULL) || (out_text == NULL) || (raw_bytes == 0U)) {
        ret = ESP_ERR_INVALID_ARG;
    }

    if (ret == ESP_OK) {
        // The scan stops at the end of the readable span, so a string that the
        // driver left unterminated causes no read outside its object.
        while ((length_bytes < raw_bytes) && (raw[length_bytes] != '\0')) {
            length_bytes++;
        }

        // 802.11d puts the operating environment in the octet after the country,
        // and the driver reports a space for any environment.
        while ((length_bytes > 0U) && (raw[length_bytes - 1U] == ' ')) {
            length_bytes--;
        }

        if (length_bytes == 0U) {
            ret = ESP_ERR_INVALID_STATE;
        }
    }

    if (ret == ESP_OK) {
        size_t index = 0U;

        while ((ret == ESP_OK) && (index < length_bytes)) {
            if (bol_country_byte_allowed(raw[index])) {
                index++;
            } else {
                ret = ESP_ERR_INVALID_STATE;
            }
        }
    }

    if (ret == ESP_OK) {
        if (out_capacity_bytes < (length_bytes + 1U)) {
            ret = ESP_ERR_INVALID_SIZE;
        }
    }

    if (ret == ESP_OK) {
        // The check above holds the length and the terminator inside out_text,
        // so rules 21.17 and 21.18 hold.
        (void)memcpy(out_text, raw, length_bytes);
        out_text[length_bytes] = '\0';
    }

    return ret;
}
