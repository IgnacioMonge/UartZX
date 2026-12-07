; UartZX z88dk library module: C wrapper, uartzx_write (uart_write_fast).
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_write:
    call uart_write_fast        ; fastcall byte is already in L
    ld hl, 0
    ret nc
    inc l
    ret
