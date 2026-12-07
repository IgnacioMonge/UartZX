; UartZX z88dk library module: C wrapper, uartzx_im2_enable.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_im2_enable:
    ld a, l
    jp uart_im2_enable
