; UartZX z88dk library module: uart_ring_init, uart_ring_clear.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
    INCLUDE "ring256_init.inc"
_uartzx_ring_clear EQU uart_ring_clear
