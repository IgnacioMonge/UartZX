; UartZX z88dk library module: C wrapper, uartzx_write_block (uart_write_block_fast).
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_write_block:
    pop hl                      ; return address
    pop bc                      ; BC = len
    ex (sp), hl                 ; HL = buf, return address on SP
    push bc
    call uart_write_block_fast  ; BC = bytes remaining
    pop hl
    or a
    sbc hl, bc
    ret
