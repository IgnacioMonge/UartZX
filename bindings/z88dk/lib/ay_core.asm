; UartZX z88dk library module: AY core (init, read, write).
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
    INCLUDE "ay_core.inc"
_uartzx_init EQU uart_init
