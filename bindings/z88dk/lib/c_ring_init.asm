; UartZX z88dk library module: C wrapper, uartzx_ring_init.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_ring_init:
    ld a, h
    jp uart_ring_init
