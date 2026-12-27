; UartZX z88dk library module: C wrapper, uartzx_read_block.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_read_block:
    pop hl                      ; return address
    pop bc                      ; BC = room
    ex (sp), hl                 ; HL = buf, return address on SP
    push hl
    xor a
    cp b                        ; CF=1: room >= 256
    ld b, a                     ; B = 0 = 256 bytes
    jr c, uartzx_rb_call
    or c
    ld b, a
    jr z, uartzx_rb_end         ; room 0: nothing stored
uartzx_rb_call:
    call uart_read_block
uartzx_rb_end:
    pop de
    or a
    sbc hl, de
    ret
