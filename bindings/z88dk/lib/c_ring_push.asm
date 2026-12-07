; UartZX z88dk library module: C wrapper, uartzx_ring_push.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_ring_push:
    ld a, l
    call uart_ring_push
    sbc a, a
    and 1
    ld l, a
    ld h, 0
    ret
