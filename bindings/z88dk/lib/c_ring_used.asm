; UartZX z88dk library module: C wrapper, uartzx_ring_used.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_ring_used:
    call uart_ring_used
    ld l, a
    ld h, 0
    ret
