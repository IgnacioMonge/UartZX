; UartZX z88dk library module: C wrapper, uartzx_dma_read_block.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_dma_read_block:
    pop hl                      ; return address
    pop bc                      ; BC = room
    ex (sp), hl                 ; HL = buf, return address on SP
    call uart_dma_read_block    ; BC = transferred (0..384)
    ld h, b
    ld l, c
    ret
