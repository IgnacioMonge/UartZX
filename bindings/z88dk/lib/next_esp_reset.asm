; UartZX z88dk library module: uart_esp_reset, uart_esp_reset_assert, uart_esp_reset_release.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
    INCLUDE "next_esp_reset.inc"
_uartzx_esp_reset EQU uart_esp_reset
_uartzx_esp_reset_assert EQU uart_esp_reset_assert
_uartzx_esp_reset_release EQU uart_esp_reset_release
