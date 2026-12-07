; UartZX z88dk library module: C wrapper, uartzx_write_string.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_write_string:
    call uart_write_string
    sbc a, a
    and 1
    ld l, a
    ld h, 0
    ret
