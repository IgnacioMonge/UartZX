; UartZX z88dk library module: C wrapper, uartzx_ring_pop.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_ring_pop:
    call uart_ring_pop
    ld l, a
    ld h, 0                     ; preserves CF
    ret c
    ld hl, 0xFFFF
    ret
