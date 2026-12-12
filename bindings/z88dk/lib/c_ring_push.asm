; UartZX z88dk library module: C wrapper, uartzx_ring_push.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_ring_push:
    ld a, l
    call uart_ring_push
    ld hl, 0
    ret nc
    inc l
    ret
