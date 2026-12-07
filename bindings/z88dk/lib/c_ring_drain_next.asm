; UartZX z88dk library module: C wrapper, uartzx_ring_drain (uart_ring_drain_fast).
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_ring_drain:
    ld b, l
    call uart_ring_drain_fast
    ld l, a
    ld h, 0
    ret
