/*
 * SPDX-FileCopyrightText: 2026 Fortunelabs
 *
 * SPDX-License-Identifier: Apache-2.0
 */

/**
 * @file bol_country.h
 * @brief The text of a country code on the control line (decision record
 *        2026-11-16-the-country-code-in-the-hello-reply.md).
 *
 * The WiFi driver reports a country string of three octets, where the first
 * two hold the country and the third holds the operating environment of
 * 802.11d. The hello reply states the country alone, so this module turns the
 * string of the driver into the text that a JSON string carries.
 *
 * The module touches no driver, so the host cases of
 * components/bolis/test/test_bol_country.c cover it.
 */

#ifndef BOL_COUNTRY_H
#define BOL_COUNTRY_H

#include <stddef.h>

#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

/** @brief The bytes of a country code as text, with its null terminator. */
#define BOL_COUNTRY_TEXT_BYTES 4U

/**
 * @brief Turns the country string of the driver into the text of a reply.
 *
 * Reads at most raw_bytes bytes, and stops at a null terminator inside that
 * span, so a string that the driver left unterminated stays inside its object.
 * Removes every trailing space, because 802.11d puts the operating environment
 * in the octet after the country and the driver reports a space for any
 * environment. Accepts a letter or a digit in every remaining position,
 * because the text reaches a reply inside a JSON string.
 *
 * An environment octet of O, I, or X is a letter, so it stays in the text. No
 * run has produced such an octet, and a change of that behavior needs a case
 * that states what the driver reported.
 *
 * @param[in]  raw                 The bytes that the driver wrote. The function
 *                                 writes none of them.
 * @param[in]  raw_bytes           The readable bytes of raw, 1 or more.
 * @param[out] out_text            The buffer that receives the text and its
 *                                 null terminator.
 * @param[in]  out_capacity_bytes  The size of out_text, in bytes.
 *
 * @retval ESP_OK                 out_text holds the text of the country code.
 * @retval ESP_ERR_INVALID_ARG    A pointer is NULL, or raw_bytes is 0.
 * @retval ESP_ERR_INVALID_SIZE   out_text is too short for the text and its
 *                                null terminator.
 * @retval ESP_ERR_INVALID_STATE  Every byte is a space, the span is empty, or a
 *                                remaining byte is neither a letter nor a digit.
 */
esp_err_t bol_country_code_text(const char *raw, size_t raw_bytes,
                                char *out_text, size_t out_capacity_bytes);

#ifdef __cplusplus
}
#endif

#endif /* BOL_COUNTRY_H */
