; UartZX z88dk library module: divMMC / ZX-Uno core (init, read, uart_write_fast, default uart_tx_fail).
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
    INCLUDE "divmmc_fast_open.inc"
    INCLUDE "divmmc_tx_fail.inc"        ; must follow at once: the open core runs into it
_uartzx_init EQU uart_init
