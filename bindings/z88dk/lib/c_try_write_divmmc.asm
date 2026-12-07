; UartZX z88dk library module: C wrapper, uartzx_try_write (divMMC).
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_try_write:
    call uart_try_write_fast    ; fastcall byte is already in L
    ld hl, 0                    ; preserves CF, Z and S
    ret nc                      ; 0: accepted
    jr z, uartzx_divmmc_tw_fail
    ld l, 1                     ; preserves Z and S
    ret p                       ; 1: TX busy, RX empty
    ld l, 0x81                  ; 0x81: TX busy, RX byte waiting
    ret
uartzx_divmmc_tw_fail:
    ld l, 2                     ; 2: previous failure latched
    ret
