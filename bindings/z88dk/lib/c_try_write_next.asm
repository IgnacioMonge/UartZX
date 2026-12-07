; UartZX z88dk library module: C wrapper, uartzx_try_write (Next).
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_try_write:
    ld a, l                     ; fastcall byte is in L
    call uart_try_write
    ld hl, 0                    ; preserves CF
    ret nc                      ; 0: accepted
    inc l
    ld a, (uart_tx_failed)
    or a
    ret z                       ; 1: TX FIFO full (retryable)
    inc l                       ; 2: previous failure latched
    ret
