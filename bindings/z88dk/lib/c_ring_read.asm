; UartZX z88dk library module: C wrapper, uartzx_ring_read.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_ring_read:
    pop hl                      ; return address
    pop bc                      ; BC = room
    ex (sp), hl                 ; HL = buf, return address on SP
    xor a
    cp b
    sbc a, a                    ; 255 when room >= 256: the ring capacity
    or c
    ld b, a
    call uart_ring_read
    ld l, a
    ld h, 0
    ret
