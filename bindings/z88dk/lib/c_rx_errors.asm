; UartZX z88dk library module: C wrapper, uartzx_rx_errors.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_rx_errors:
    ld a, (uart_rx_errors)
    ld l, a
    ld h, 0
    ret
