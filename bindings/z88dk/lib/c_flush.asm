; UartZX z88dk library module: C wrapper, uartzx_flush.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_flush:
    call uart_flush
    ld hl, 0
    ret nc
    inc l
    ret
