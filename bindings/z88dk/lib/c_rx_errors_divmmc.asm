; UartZX z88dk library module: C wrapper, uartzx_rx_errors (this UART reports none).
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_rx_errors:
    ld hl, 0
    ret
