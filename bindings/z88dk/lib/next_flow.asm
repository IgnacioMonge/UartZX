; UartZX z88dk library module: uart_flow_enable, uart_flow_disable.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
    INCLUDE "next_flow.inc"
_uartzx_flow_enable EQU uart_flow_enable
_uartzx_flow_disable EQU uart_flow_disable
