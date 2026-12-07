; UartZX z88dk library module: C wrapper, uartzx_flush.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_flush:
    call uart_flush
    sbc a, a
    and 1
    ld l, a
    ld h, 0
    ret
