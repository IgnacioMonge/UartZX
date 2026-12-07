; UartZX z88dk library module: C wrapper, uartzx_ready.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_ready:
    call uart_ready
    sbc a, a
    and 1
    ld l, a
    ld h, 0
    ret
