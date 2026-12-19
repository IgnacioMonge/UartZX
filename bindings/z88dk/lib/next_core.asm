; UartZX z88dk library module: Next core (init, set_baud, read, write, error latch).
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
    INCLUDE "next_core.inc"
_uartzx_init EQU uart_init
_uartzx_set_baud EQU uart_set_baud
_uartzx_set_divisor EQU uart_set_divisor
_uartzx_baud_115200 EQU uart_baud_115200
