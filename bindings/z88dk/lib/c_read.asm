; UartZX z88dk library module: C wrapper, uartzx_read.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_read:
    call uart_read
    ld l, a
    ld h, 0                     ; preserves CF
    ret c
    ld hl, 0xFFFF
    ret
