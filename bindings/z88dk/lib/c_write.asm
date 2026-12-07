; UartZX z88dk library module: C wrapper, uartzx_write (A-input uart_write).
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_write:
    ld a, l                     ; fastcall byte is in L
    call uart_write
    ld hl, 0
    ret nc
    inc l
    ret
