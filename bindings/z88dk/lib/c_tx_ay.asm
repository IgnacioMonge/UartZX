; UartZX z88dk library module: C wrapper, uartzx_try_write and uartzx_tx_failed (AY: a write always succeeds).
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_try_write EQU _uartzx_write
_uartzx_tx_failed:
    ld hl, 0
    ret
