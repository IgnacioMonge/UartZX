; z88dk C binding object for divMMC / ZX-Uno (divTIESUS, ZX-Uno).

    SECTION code_user

    INCLUDE "divmmc.inc"
    INCLUDE "divmmc_try_write_fast.inc"
    INCLUDE "send.inc"
    INCLUDE "ring256.inc"
    INCLUDE "uartzx_common.inc"

    PUBLIC _uartzx_write, _uartzx_try_write, _uartzx_write_block, _uartzx_ring_drain

_uartzx_write:
    call uart_write_fast        ; fastcall byte is already in L
    ld hl, 0
    ret nc
    inc l
    ret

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

_uartzx_write_block:
    pop hl                      ; return address
    pop bc                      ; BC = len
    ex (sp), hl                 ; HL = buf, return address on SP
    push bc
    call uart_write_block       ; BC = bytes remaining
    pop hl
    or a
    sbc hl, bc
    ret

_uartzx_ring_drain:
    ld b, l
    call uart_ring_drain
    ld l, a
    ld h, 0
    ret

    SECTION bss_user

    INCLUDE "divmmc_vars.inc"
    INCLUDE "ring256_vars.inc"
