; UartZX z88dk library module: C wrapper, uartzx_ring_read.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_ring_read:
    pop hl                      ; return address
    pop bc                      ; BC = room
    ex (sp), hl                 ; HL = buf, return address on SP
    ld a, b
    or a
    jr z, uartzx_rr_call
    ld c, 255                   ; clamp room >= 256 to the ring capacity
uartzx_rr_call:
    ld b, c
    call uart_ring_read
    ld l, a
    ld h, 0
    ret
