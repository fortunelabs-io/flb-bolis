# Test component for the Bolis control line reader.
#
# The component compiles the modules under test into the test binary instead of
# linking the whole bolis component. Each one needs only esp_err.h, so the tests build
# and run on the linux target, where the radio components of the firmware do not exist.
#
# WHOLE_ARCHIVE keeps the test case registrations, which no symbol references.
idf_component_register(
    SRCS "test_bol_json.c" "../src/bol_json.c" "test_bol_frame.c" "../src/bol_frame.c" "test_bol_stats.c" "../src/bol_stats.c" "test_bol_rxstats.c" "../src/bol_rxstats.c" "test_bol_rxcheck.c" "../src/bol_rxcheck.c" "test_bol_node.c" "../src/bol_node.c" "test_bol_sender.c" "../src/bol_sender.c" "test_bol_country.c" "../src/bol_country.c" "test_bol_ledstate.c" "../src/bol_ledstate.c"
    PRIV_INCLUDE_DIRS "../priv_include"
    PRIV_REQUIRES unity
    WHOLE_ARCHIVE
)

# Decision record 2026-10-01-misra-c-2012-coding-baseline.md fixes the language at C17.
target_compile_options(${COMPONENT_LIB} PRIVATE -std=gnu17)
