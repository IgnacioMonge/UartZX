; UartZX z88dk library module: C wrapper, uartzx_tx_idle.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_tx_idle:
    call uart_tx_idle
    sbc a, a
    and 1
    ld l, a
    ld h, 0
    ret
