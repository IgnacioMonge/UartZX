; UartZX z88dk library module: C wrapper, uartzx_tx_idle.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_tx_idle:
    call uart_tx_idle
    ld hl, 0
    ret nc
    inc l
    ret
