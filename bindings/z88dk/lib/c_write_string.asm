; UartZX z88dk library module: C wrapper, uartzx_write_string.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_write_string:
    call uart_write_string
    ld hl, 0
    ret nc
    inc l
    ret
