; UartZX z88dk library module: C wrapper, uartzx_read_raw.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_read_raw:
    call uart_read_raw
    ld l, a
    ld h, 0                     ; preserves CF
    ret c
    ld hl, 0xFFFF
    ret
