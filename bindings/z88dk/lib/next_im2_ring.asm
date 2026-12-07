; UartZX z88dk library module: uart_im2_enable, uart_im2_disable, uart_im2_rx_isr.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
    INCLUDE "next_im2_ring.inc"
_uartzx_im2_disable EQU uart_im2_disable
_uartzx_im2_rx_isr EQU uart_im2_rx_isr
