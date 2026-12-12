; UartZX z88dk library module: C wrapper, uartzx_ready.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_ready:
    call uart_ready
    ld hl, 0
    ret nc
    inc l
    ret
