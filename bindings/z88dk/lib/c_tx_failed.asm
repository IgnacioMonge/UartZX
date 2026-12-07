; UartZX z88dk library module: C wrapper, uartzx_tx_failed.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_tx_failed:
    ld a, (uart_tx_failed)
    ld l, a
    ld h, 0
    ret
