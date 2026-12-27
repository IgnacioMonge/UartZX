; UartZX z88dk library module: C wrapper, uartzx_try_write (divMMC).
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_try_write:
    call uart_try_write_fast    ; fastcall byte is already in L
    ld hl, 0                    ; preserves CF, Z and S
    ret nc                      ; 0: accepted
    ld l, 2                     ; LD preserves Z and S
    ret z                       ; 2: previous failure latched
    ld l, 1
    ret p                       ; 1: TX busy, RX empty
    ld l, 0x81                  ; 0x81: TX busy, RX byte waiting
    ret
