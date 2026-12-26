/*
 * SPDX-FileCopyrightText: 2026 Fortunelabs
 *
 * SPDX-License-Identifier: Apache-2.0
 */

/**
 * @file bol_led_port.c
 * @brief The LED that Kconfig states (decision record
 *        2026-12-26-the-state-of-a-node-on-its-led.md).
 *
 * This file is the only one that names a driver. The linker therefore takes the
 * driver of the configured type alone, and a build without an LED holds neither.
 * That matters for the RMT driver, because ESP-IDF stops an application that
 * links it beside the legacy RMT driver.
 */

#include <stdbool.h>
#include <stddef.h>

#include "sdkconfig.h"

#include "bol_led.h"

// cppcheck-suppress misra-c2012-8.7 ; another file calls this, and the addon reads one translation unit at a time
const bol_led_port_t *bol_led_port(void)
{
#if defined(CONFIG_BOL_LED_ADDRESSABLE)
    static const bol_led_port_t port = {
        .start = bol_led_addressable_start,
        .write = bol_led_addressable_write,
        .gpio = CONFIG_BOL_LED_GPIO,
        .is_active_low = false
    };
    const bol_led_port_t *const configured = &port;
#elif defined(CONFIG_BOL_LED_PLAIN)
    static const bol_led_port_t port = {
        .start = bol_led_plain_start,
        .write = bol_led_plain_write,
        .gpio = CONFIG_BOL_LED_GPIO,
#ifdef CONFIG_BOL_LED_ACTIVE_LOW
        .is_active_low = true
#else
        .is_active_low = false
#endif
    };
    const bol_led_port_t *const configured = &port;
#else
    const bol_led_port_t *const configured = NULL;
#endif

    return configured;
}
