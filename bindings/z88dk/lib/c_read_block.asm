; UartZX z88dk library module: C wrapper, uartzx_read_block.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_read_block:
    pop hl                      ; return address
    pop bc                      ; BC = room
    ex (sp), hl                 ; HL = buf, return address on SP
    ld a, b
    or c
    jr z, uartzx_rb_zero
    ld a, b
    or a
    jr z, uartzx_rb_call
    ld c, 0                     ; clamp room >= 256 to 256 (B = 0)
uartzx_rb_call:
    ld b, c
    push hl
    call uart_read_block
    pop de
    or a
    sbc hl, de
    ret
uartzx_rb_zero:
    ld h, b
    ld l, c
    ret
